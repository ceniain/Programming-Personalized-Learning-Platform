"""知识库文档处理编排：解析 → 切片 → Embedding → 写 MySQL + Chroma。"""
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.kb import KbChunk, KbDocument
from app.services.rag import chunker, embedder, parser, store


def process_document(db: Session, doc: KbDocument) -> None:
    """同步处理一篇文档，结果写入 doc.status（success/failed）。"""
    doc.status = "processing"
    db.commit()
    try:
        text = parser.parse_document(doc.file_path)
        chunks = chunker.chunk_text(text)
        if not chunks:
            raise ValueError("文档解析后无有效文本，可能为扫描版 PDF")

        embeddings = embedder.embed_texts(chunks)

        course_id = int(doc.course_id)
        chroma_ids: list[str] = []
        metadatas: list[dict] = []
        for i, content in enumerate(chunks):
            chunk = KbChunk(doc_id=doc.id, chunk_index=i, content=content, source_loc=doc.chapter)
            db.add(chunk)
            db.flush()  # 取得 chunk.id
            cid = f"chunk_{chunk.id}"
            chunk.chroma_id = cid
            chroma_ids.append(cid)
            metadatas.append(
                {
                    "course_id": course_id,
                    "doc_id": int(doc.id),
                    "chunk_db_id": int(chunk.id),
                    "source_loc": doc.chapter or doc.title or "",
                }
            )
        db.commit()

        store.add_chunks(ids=chroma_ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)

        doc.status = "success"
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        doc.status = "failed"
        doc.error_msg = str(e)
        db.commit()
        # 处理失败且无重试入口，清理磁盘残留文件
        if doc.file_path:
            try:
                Path(doc.file_path).unlink(missing_ok=True)
            except Exception:
                pass


def delete_document(db: Session, doc: KbDocument) -> None:
    """删除文档及其切片：先清 Chroma 向量，再删 MySQL 切片与文档，并清理磁盘文件。"""
    file_path = doc.file_path
    chunks = db.query(KbChunk).filter(KbChunk.doc_id == doc.id).all()
    chroma_ids = [c.chroma_id for c in chunks if c.chroma_id]
    store.delete_by_ids(chroma_ids)
    for c in chunks:
        db.delete(c)
    db.delete(doc)
    db.commit()
    if file_path:
        try:
            Path(file_path).unlink(missing_ok=True)
        except Exception:
            pass
