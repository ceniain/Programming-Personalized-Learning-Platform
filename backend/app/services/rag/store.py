"""Chroma 向量库封装：持久化到 backend/chroma_data，检索按 course_id 过滤。"""

from pathlib import Path

CHROMA_DIR = Path(__file__).resolve().parent.parent.parent / "chroma_data"

# RAG 相似度阈值：cosine 相似度低于该值视为未命中，直接拒答（0.68 为候选底线，另见 retrieve 的强相似/关键词覆盖规则）
RAG_SIM_THRESHOLD = 0.68

_client = None
_collection = None


def get_collection():
    global _client, _collection
    if _collection is None:
        import chromadb

        _client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        _collection = _client.get_or_create_collection("kb_chunks", metadata={"hnsw:space": "cosine"})
    return _collection


def add_chunks(ids: list[str], embeddings: list[list[float]], documents: list[str], metadatas: list[dict]) -> None:
    get_collection().add(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)


def query(embedding: list[float], top_k: int = 5, course_id: int | None = None) -> dict:
    where = {"course_id": int(course_id)} if course_id is not None else None
    return get_collection().query(
        query_embeddings=[embedding],
        n_results=top_k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )


def cosine_sim_from_distance(distance: float) -> float:
    """Chroma cosine space 返回的 distance = 1 - similarity。"""
    return 1.0 - float(distance)


def delete_by_ids(ids: list[str]) -> None:
    if not ids:
        return
    get_collection().delete(ids=ids)
