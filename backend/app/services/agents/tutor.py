"""答疑讲解节点：RAG 检索 → 拼 Prompt → 调 LLM → 带引用来源。"""

from app.services import llm
from app.services.agents.prompts import TUTOR_SYSTEM
from app.services.agents.state import AgentState
from app.services.rag import embedder, store


def _retrieve(query: str, course_id: int | None, top_k: int = 5) -> tuple[list[dict], list[int]]:
    emb = embedder.embed_texts([query[:500]])[0]
    res = store.query(emb, top_k=top_k, course_id=course_id)
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    chunks: list[dict] = []
    ids: list[int] = []
    for d, m in zip(docs, metas):
        chunks.append({"content": d, "source": m.get("source_loc") or "", "chunk_db_id": m.get("chunk_db_id")})
        if m.get("chunk_db_id") is not None:
            ids.append(int(m.get("chunk_db_id")))
    return chunks, ids


def tutor(state: AgentState) -> dict:
    question = state.get("question", "")
    course_id = state.get("course_id")
    chunks, ids = _retrieve(question, course_id)

    if not chunks:
        return {
            "retrieved_chunks": [],
            "retrieved_ids": [],
            "draft_answer": "课程资料中未找到相关内容，请换个问法或联系管理员补充资料。",
        }

    kb_text = "\n\n".join(f"[来源:{c['source']}] {c['content']}" for c in chunks)
    reason = state.get("guard_reason")
    extra = f"\n\n（上一次回答被风控拒绝，原因：{reason}，请修正后重新回答。）" if reason else ""
    messages = [
        {"role": "system", "content": TUTOR_SYSTEM},
        {"role": "user", "content": f"课程知识片段：\n{kb_text}\n\n学生问题：{question}{extra}"},
    ]
    try:
        answer = llm.chat(messages)
    except Exception:
        answer = f"（大模型暂时不可用，以下为检索到的课程片段）\n\n{kb_text}"

    return {"retrieved_chunks": chunks, "retrieved_ids": ids, "draft_answer": answer}
