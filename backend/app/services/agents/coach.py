"""评测陪练节点：RAG 检索（带阈值） → 拼 Prompt → 调 LLM 生成错误分析。"""

from app.services import llm
from app.services.agents.context import build_context
from app.services.agents.prompts import COACH_SYSTEM
from app.services.agents.state import AgentState
from app.services.rag.retrieve import retrieve_chunks


def coach(state: AgentState) -> dict:
    code = state.get("code", "")
    question = state.get("question", "")
    course_id = state.get("course_id")

    query = (question or code)[:500]
    chunks, _max_sim = retrieve_chunks(query, course_id, top_k=3)
    ids: list[int] = []
    for c in chunks:
        if c.get("chunk_db_id") is not None:
            ids.append(int(c["chunk_db_id"]))

    sections, meta = build_context(
        question=question or "请分析这段代码",
        code=code,
        mastery=state.get("mastery"),
        course_id=course_id,
        history=state.get("history"),
        chunks=chunks,
        guard_reason=state.get("guard_reason"),
    )
    if not chunks:
        return {
            "retrieved_chunks": [],
            "retrieved_ids": [],
            "context_meta": meta,
            "draft_answer": (
                "未检索到与你代码相关的课程资料片段。"
                "我将基于通用编程常识给你建议，具体课程细节请查阅教材。"
            ),
        }

    kb_text = sections["kb"]
    hist_block = ("\n\n【最近对话】\n" + sections["history"]) if sections["history"] else ""
    profile_hint = sections["profile"]
    extra = ("\n\n" + sections["guard"]) if sections["guard"] else ""
    messages = [
        {"role": "system", "content": COACH_SYSTEM},
        {"role": "user", "content": f"课程知识片段：\n{kb_text}{hist_block}\n\n学生代码：\n{code}\n\n学生问题：{sections['question']}{profile_hint}{extra}"},
    ]
    try:
        answer = llm.chat(messages)
    except Exception:
        answer = f"（大模型暂时不可用）相关课程片段：\n\n{kb_text}"

    return {"retrieved_chunks": chunks, "retrieved_ids": ids, "draft_answer": answer, "context_meta": meta}
