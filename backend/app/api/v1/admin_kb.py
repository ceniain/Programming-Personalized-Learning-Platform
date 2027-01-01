from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.upload_guard import check_extension, check_magic, save_upload_stream
from app.db.session import get_db
from app.models.course import Course
from app.models.kb import KbChunk, KbDocument
from app.models.user import User
from app.services.kb_service import delete_document, process_document
from app.services.rag import embedder, store

UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"

router = APIRouter(prefix="/admin/kb", tags=["知识库管理"])


@router.post("/documents")
def upload_document(
    course_id: int = Form(...),
    title: str = Form(...),
    chapter: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if db.get(Course, course_id) is None:
        raise HTTPException(400, "课程不存在")
    ext = check_extension(file.filename)

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    save_path = UPLOAD_DIR / f"{uuid4().hex}{ext}"
    save_upload_stream(file.file, save_path)
    try:
        check_magic(save_path, ext)
    except Exception:
        save_path.unlink(missing_ok=True)
        raise

    doc = KbDocument(
        title=title,
        course_id=course_id,
        chapter=chapter,
        uploader_id=admin.id,
        file_path=str(save_path),
        status="pending",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    process_document(db, doc)
    db.refresh(doc)
    return {"id": doc.id, "status": doc.status, "error_msg": doc.error_msg}


@router.get("/documents")
def list_documents(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    docs = db.query(KbDocument).order_by(KbDocument.id.desc()).all()
    return [
        {
            "id": d.id,
            "title": d.title,
            "course_id": d.course_id,
            "chapter": d.chapter,
            "status": d.status,
            "error_msg": d.error_msg,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in docs
    ]


@router.delete("/documents/{doc_id}")
def remove_document(doc_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    doc = db.get(KbDocument, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    delete_document(db, doc)
    return {"ok": True}


class BatchDeleteBody(BaseModel):
    ids: list[int] = []


@router.post("/documents/batch-delete")
def batch_remove_documents(body: BatchDeleteBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """批量删除知识库文档：逐篇清理 Chroma 向量、切片与文档记录，返回删除与跳过明细。"""
    if not body.ids:
        raise HTTPException(400, "请选择要删除的文档")
    deleted: list[dict] = []
    skipped: list[dict] = []
    for did in dict.fromkeys(body.ids):
        doc = db.get(KbDocument, did)
        if doc is None:
            skipped.append({"id": did, "title": None, "reason": "文档不存在"})
            continue
        title = doc.title
        delete_document(db, doc)
        deleted.append({"id": did, "title": title})
    return {"deleted": deleted, "skipped": skipped}


@router.get("/chunks")
def list_chunks(doc_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    chunks = db.query(KbChunk).filter(KbChunk.doc_id == doc_id).order_by(KbChunk.chunk_index).all()
    return [
        {"id": c.id, "index": c.chunk_index, "content": c.content, "source_loc": c.source_loc}
        for c in chunks
    ]


@router.post("/test-retrieval")
def test_retrieval(body: dict, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    query_text = body.get("query")
    course_id = body.get("course_id")
    top_k = body.get("top_k", 5)
    if not query_text:
        raise HTTPException(400, "query 不能为空")

    emb = embedder.embed_texts([query_text])[0]
    res = store.query(emb, top_k=int(top_k), course_id=int(course_id) if course_id else None)

    items = []
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]
    for d, m, dist in zip(docs, metas, dists):
        items.append({"content": d, "metadata": m, "distance": dist})
    return {"results": items}
