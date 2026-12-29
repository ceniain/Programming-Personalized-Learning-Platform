"""评测陪练节点：阶段三为代码讲解（沙箱执行在阶段四接入）。"""

from app.services import llm
from app.services.agents.prompts import COACH_SYSTEM
from app.services.agents.state import AgentState
from app.services.rag import embedder, store


def coach(state: AgentState) -> dict:
    code = state.get("code", "")
    question = state.get("question", "")
    course_id = state.get("course_id")

    query = (question or code)[:500]
    emb = embedder.embed_texts([query])[0]
    res = store.query(emb, top_k=3, course_id=course_id)
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    chunks: list[dict] = []
    ids: list[int] = []
    for d, m in zip(docs, metas):
        chunks.append({"content": d, "source": m.get("source_loc") or "", "chunk_db_id": m.get("chunk_db_id")})
        if m.get("chunk_db_id") is not None:
            ids.append(int(m.get("chunk_db_id")))

    kb_text = "\n\n".join(f"[来源:{c['source']}] {c['content']}" for c in chunks) if chunks else "（无相关片段）"
    reason = state.get("guard_reason")
    extra = f"\n\n（上一次回答被风控拒绝，原因：{reason}，请修正。）" if reason else ""
    messages = [
        {"role": "system", "content": COACH_SYSTEM},
        {"role": "user", "content": f"课程知识片段：\n{kb_text}\n\n学生代码：\n{code}\n\n学生问题：{question or '请分析这段代码'}{extra}"},
    ]
    try:
        answer = llm.chat(messages)
    except Exception:
        answer = f"（大模型暂时不可用）相关课程片段：\n\n{kb_text}"

    return {"retrieved_chunks": chunks, "retrieved_ids": ids, "draft_answer": answer}
