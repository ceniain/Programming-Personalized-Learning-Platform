"""评测陪练节点：RAG 检索（带阈值） → 拼 Prompt → 调 LLM 生成错误分析。"""

from app.services import llm
from app.services.agents.prompts import COACH_SYSTEM
from app.services.agents.state import AgentState
from app.services.rag import embedder, store
from app.services.rag.store import RAG_SIM_THRESHOLD, cosine_sim_from_distance


def coach(state: AgentState) -> dict:
    code = state.get("code", "")
    question = state.get("question", "")
    course_id = state.get("course_id")

    query = (question or code)[:500]
    emb = embedder.embed_texts([query])[0]
    res = store.query(emb, top_k=3, course_id=course_id)
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    distances = (res.get("distances") or [[]])[0]

    chunks: list[dict] = []
    ids: list[int] = []
    for d, m, dist in zip(docs, metas, distances):
        sim = cosine_sim_from_distance(dist)
        if sim < RAG_SIM_THRESHOLD:
            continue
        chunks.append({"content": d, "source": m.get("source_loc") or "", "chunk_db_id": m.get("chunk_db_id")})
        if m.get("chunk_db_id") is not None:
            ids.append(int(m.get("chunk_db_id")))

    if not chunks:
        return {
            "retrieved_chunks": [],
            "retrieved_ids": [],
            "draft_answer": (
                "未检索到与你代码相关的课程资料片段。"
                "我将基于通用编程常识给你建议，具体课程细节请查阅教材。"
            ),
        }

    kb_text = "\n\n".join(f"[来源:{c['source']}] {c['content']}" for c in chunks)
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
