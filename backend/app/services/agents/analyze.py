"""代码错误分析的多智能体链路：Router → Coach（结合 RAG 知识片段）→ Guardian 风控校验。

与 /chat/ask 共用 Router / Coach / Guardian 三个智能体，区别在于：
- 本链路面向「代码错误分析」场景，Router 识别为 code 意图后由 Coach 生成讲解；
- 即使课程知识库没有命中片段，Coach 仍基于通用编程常识给出错误分析（避免自由练习时无回复）；
- Guardian 仅在命中知识片段时做一致性校验，命中则触发一次重生成。
"""

from app.services import llm
from app.services.agents import guardian, router
from app.services.agents.context import build_context
from app.services.agents.prompts import COACH_SYSTEM
from app.services.rag.retrieve import retrieve_chunks

MAX_RETRY = 1


def _retrieve(question: str, course_id: int | None) -> list[dict]:
    """混合检索课程知识片段（Top-8 向量候选 + 关键词加权重排 + 阈值过滤）。"""
    if not question:
        return []
    try:
        chunks, _max_sim = retrieve_chunks(question, course_id, top_k=3)
        return chunks
    except Exception:
        return []


def _coach_draft(
    question: str, code: str, chunks: list[dict], guard_reason: str | None = None
) -> tuple[str, dict]:
    """用统一 ContextBuilder 组装上下文并生成错误分析草稿，返回 (草稿, context_meta)。"""
    sections, meta = build_context(
        question="",
        code=code,
        error_info=question,
        chunks=chunks,
        guard_reason=guard_reason,
    )
    kb_block = f"课程知识片段：\n{sections['kb']}\n\n" if sections["kb"] else ""
    extra = ("\n\n" + sections["guard"]) if sections["guard"] else ""
    messages = [
        {"role": "system", "content": COACH_SYSTEM},
        {"role": "user", "content": f"{kb_block}错误/运行信息：\n{sections['error_info']}\n\n学生代码：\n{code}{extra}"},
    ]
    try:
        return llm.chat(messages), meta
    except Exception:
        return f"（大模型暂时不可用）请先根据错误输出自行排查：\n{question[:300]}", meta


def analyze_code_error(code: str, question: str, course_id: int | None = None) -> dict:
    """执行 Router → Coach → Guardian 多智能体链路，返回分析结果与链路元信息。"""
    # 1) Router：意图识别（带代码必然为 code 意图，此处保留调用以体现路由环节）
    routed = router.route({"question": question, "code": code})
    intent = routed.get("intent", "code")

    # 2) Coach：检索课程知识片段并生成错误分析草稿
    chunks = _retrieve(question, course_id)
    draft, context_meta = _coach_draft(question, code, chunks)

    # 3) Guardian：有知识片段时做一致性校验，未通过则重生成一次
    guard_state: dict = {"draft_answer": draft, "retrieved_chunks": chunks}
    guard = guardian.guardian(guard_state)
    retries = 0
    while guard.get("guard_result") != "passed" and retries < MAX_RETRY:
        retries += 1
        draft, context_meta = _coach_draft(question, code, chunks, guard.get("guard_reason"))
        guard_state = {"draft_answer": draft, "retrieved_chunks": chunks}
        guard = guardian.guardian(guard_state)

    final = guard.get("final_answer") or draft
    return {
        "feedback": final,
        "agent_chain": ["Router", "Coach", "Guardian"],
        "intent": intent,
        "guard": guard.get("guard_result", "passed"),
        "sources": len(chunks),
        "context": context_meta,
    }
