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


_BEHAVIOR_STRATEGY = {
    "syntax": "当前学生处于语法卡壳：先指出报错行与对应语法规则，不要直接贴完整答案。",
    "logic": "当前学生处于逻辑卡壳：少给完整答案，多给最小样例、打印验证步骤与边界检查建议。",
    "concept": "当前学生处于概念卡壳：先用通俗语言讲清概念，再给局部修改提示。",
    "blind": "当前学生处于盲目试错：要求先用自己的话写思路，每次只改一处并观察结果。",
}


def _coach_draft(
    question: str,
    code: str,
    chunks: list[dict],
    guard_reason: str | None = None,
    behavior_type: str | None = None,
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
    strategy = _BEHAVIOR_STRATEGY.get(behavior_type or "")
    system_prompt = COACH_SYSTEM + (("\n" + strategy) if strategy else "")
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"{kb_block}错误/运行信息：\n{sections['error_info']}\n\n学生代码：\n{code}{extra}"},
    ]
    try:
        return llm.chat(messages), meta
    except Exception:
        return f"（大模型暂时不可用）请先根据错误输出自行排查：\n{question[:300]}", meta


def analyze_code_error(
    code: str,
    question: str,
    course_id: int | None = None,
    language: str | None = None,
    behavior_type: str | None = None,
) -> dict:
    """执行 Router → Coach → Guardian（含同步严格沙箱验证）链路。"""
    # 1) Router：意图识别（带代码必然为 code 意图，此处保留调用以体现路由环节）
    routed = router.route({"question": question, "code": code})
    intent = routed.get("intent", "code")

    # 2) Coach：检索课程知识片段并生成错误分析草稿
    chunks = _retrieve(question, course_id)
    draft, context_meta = _coach_draft(question, code, chunks, behavior_type=behavior_type)

    # 3) Guardian：一致性校验 + 同步严格沙箱验证；失败则允许一次带原因重生成
    guard_state: dict = {
        "draft_answer": draft,
        "retrieved_chunks": chunks,
        "code_language_hint": language,
        "verify_mode": "strict",
    }
    guard = guardian.guardian(guard_state)
    retries = 0
    while guard.get("guard_result") != "passed" and retries < MAX_RETRY:
        retries += 1
        draft, context_meta = _coach_draft(
            question, code, chunks, guard.get("guard_reason"), behavior_type=behavior_type
        )
        guard_state = {
            "draft_answer": draft,
            "retrieved_chunks": chunks,
            "code_language_hint": language,
            "verify_mode": "strict",
        }
        guard = guardian.guardian(guard_state)

    final = guard.get("final_answer") or draft
    return {
        "feedback": final,
        "agent_chain": ["Router", "Coach", "Guardian"],
        "intent": intent,
        "guard": guard.get("guard_result", "passed"),
        "guard_reason": guard.get("guard_reason", ""),
        "sources": len(chunks),
        "context": context_meta,
        "code_checks": guard.get("code_checks") or [],
    }
