"""出题 RAG 检索：组装查询并记录可可视化的引用片段与命中信息。"""

from app.services.rag.retrieve import retrieve_chunks


def build_query(ctx: dict) -> str:
    kp = ctx.get("kp") or {}
    parts = [kp.get("name") or "", (kp.get("summary") or "")[:300]]
    if ctx.get("user_request"):
        parts.append(ctx["user_request"])
    if ctx.get("base_stem"):
        parts.append(ctx["base_stem"][:400])
    return " ".join(p for p in parts if p).strip()


def retrieve_for_generation(ctx: dict, top_k: int = 4) -> dict:
    query = build_query(ctx)
    if not query:
        return {"query": query, "chunks": [], "citations": [], "max_similarity": 0.0}
    try:
        chunks, max_sim = retrieve_chunks(query, ctx["course"]["id"], top_k=top_k)
    except Exception as exc:  # noqa: BLE001
        return {
            "query": query,
            "chunks": [],
            "citations": [],
            "max_similarity": 0.0,
            "error": str(exc)[:200],
        }
    citations = [
        {
            "chunk_id": c.get("chunk_db_id"),
            "source": c.get("source") or "",
            "content": (c.get("content") or "")[:500],
            "similarity": c.get("similarity"),
            "keyword_coverage": c.get("keyword_coverage"),
            "score": c.get("score"),
        }
        for c in chunks
    ]
    return {
        "query": query,
        "chunks": chunks,
        "citations": citations,
        "max_similarity": round(float(max_sim or 0.0), 4),
    }
