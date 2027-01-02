"""出题专用 Guardian：独立于生成模型，判定候选题与课程知识片段的一致性、答案与解析自洽性。"""

from app.services import llm

QUESTION_GUARDIAN_SYSTEM = """你是出题质量审核员，负责独立校验候选题是否可信。
根据课程知识片段检查：1) 答案是否正确；2) 解析是否与答案自洽；3) 题干与选项是否超出知识点/与课程片段矛盾；4) 是否存在明显歧义。
只输出 JSON：{"consistent": true/false, "reason": "判断理由"}。"""


def _candidate_text(candidate: dict) -> str:
    lines = []
    if candidate.get("title"):
        lines.append(f"标题：{candidate['title']}")
    lines.append(f"题干：{candidate.get('stem') or ''}")
    if candidate.get("options"):
        lines.append("选项：" + "；".join(str(o) for o in candidate["options"]))
    if candidate.get("answer") is not None:
        lines.append(f"答案：{candidate.get('answer')}")
    if candidate.get("explanation"):
        lines.append(f"解析：{candidate.get('explanation')}")
    if candidate.get("reference_code"):
        lines.append(f"参考解：\n{str(candidate.get('reference_code'))[:1500]}")
    return "\n".join(lines)


def guard_candidate(candidate: dict, chunks: list[dict]) -> dict:
    if not chunks:
        return {"passed": False, "reason": "缺少课程知识片段，无法完成一致性校验"}
    kb_text = "\n\n".join(
        f"[{c.get('source') or '片段'}] {(c.get('content') or '')[:600]}" for c in chunks[:4]
    )
    messages = [
        {"role": "system", "content": QUESTION_GUARDIAN_SYSTEM},
        {
            "role": "user",
            "content": f"课程知识片段：\n{kb_text}\n\n候选题：\n{_candidate_text(candidate)}",
        },
    ]
    try:
        result = llm.chat_json(messages, temperature=0.0)
    except Exception as exc:  # noqa: BLE001
        return {"passed": False, "reason": f"Guardian 校验异常：{str(exc)[:120]}"}
    passed = bool(isinstance(result, dict) and result.get("consistent"))
    reason = str(result.get("reason") or "") if isinstance(result, dict) else ""
    if not passed and not reason:
        reason = "Guardian 判定与课程依据不一致"
    return {"passed": passed, "reason": reason or "Guardian 一致性校验通过"}
