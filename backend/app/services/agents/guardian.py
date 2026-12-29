"""风控校验节点：规则预筛（关键词覆盖） → LLM-as-Judge 一致性判定。"""

import re

from app.services import llm
from app.services.agents.prompts import GUARDIAN_SYSTEM
from app.services.agents.state import AgentState

# 中英文停用词（轻量），避免这些虚词造成关键词交集假象
_STOP = set("的了是在我你他她它们和与及或对从到为之以也就都而又被把将很不有这那")


def _tokenize(text: str) -> set[str]:
    """轻量分词：中文按 2 字滑窗，英文按单词小写。"""
    text = text.lower()
    tokens: set[str] = set()
    # 英文单词
    for w in re.findall(r"[a-z][a-z0-9_]+", text):
        if len(w) >= 2:
            tokens.add(w)
    # 中文按 2 字滑窗
    zh = re.findall(r"[\u4e00-\u9fff]+", text)
    for seg in zh:
        for i in range(len(seg) - 1):
            gram = seg[i:i + 2]
            if not (gram[0] in _STOP or gram[1] in _STOP):
                tokens.add(gram)
    return tokens


def _keyword_overlap(draft: str, chunks: list[dict]) -> float:
    """草稿与切片集合的关键词交集比例（占草稿 token 的比例）。"""
    draft_tokens = _tokenize(draft)
    if not draft_tokens:
        return 1.0  # 空文本不拦截，交给 LLM
    kb_tokens: set[str] = set()
    for c in chunks:
        kb_tokens |= _tokenize(c.get("content", ""))
    inter = draft_tokens & kb_tokens
    return len(inter) / len(draft_tokens)


def guardian(state: AgentState) -> dict:
    draft = state.get("draft_answer", "")
    chunks = state.get("retrieved_chunks", [])

    # 无检索片段：Tutor/Coach 已给出降级文本，直接放行
    if not chunks:
        return {"guard_result": "passed", "final_answer": draft}

    # 规则预筛：关键词交集为 0 直接拒答，不调 LLM
    overlap = _keyword_overlap(draft, chunks)
    if overlap == 0.0:
        return {
            "guard_result": "regenerated",
            "guard_reason": f"规则预筛：回答与检索片段关键词交集为 0（overlap={overlap:.2f}），疑似编造",
        }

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
