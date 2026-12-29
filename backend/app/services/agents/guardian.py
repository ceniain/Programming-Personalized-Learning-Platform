"""风控校验节点：LLM-as-Judge 判断回答与检索片段一致性。"""

from app.services import llm
from app.services.agents.prompts import GUARDIAN_SYSTEM
from app.services.agents.state import AgentState


def guardian(state: AgentState) -> dict:
    draft = state.get("draft_answer", "")
    chunks = state.get("retrieved_chunks", [])

    # 无检索片段：Tutor/Coach 已给出降级文本，直接放行
    if not chunks:
        return {"guard_result": "passed", "final_answer": draft}

    kb_text = "\n\n".join(f"[{c['source']}] {c['content']}" for c in chunks)
    messages = [
        {"role": "system", "content": GUARDIAN_SYSTEM},
        {"role": "user", "content": f"课程知识片段：\n{kb_text}\n\n待发布回答：\n{draft}"},
    ]
    try:
        result = llm.chat_json(messages)
        consistent = bool(result.get("consistent"))
        reason = str(result.get("reason", ""))
    except Exception as e:  # noqa: BLE001
        # 判定异常时保守放行，避免流程卡死
        return {"guard_result": "passed", "final_answer": draft, "guard_reason": f"guardian 异常：{e}"}

    if consistent:
        return {"guard_result": "passed", "final_answer": draft}
    return {"guard_result": "regenerated", "guard_reason": reason}
