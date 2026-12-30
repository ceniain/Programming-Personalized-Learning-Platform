"""多智能体统一上下文管理（V1.10 轻量增强）。

按字符预算与优先级组装上下文，避免各智能体各自拼接导致 Prompt 膨胀：
优先级：当前问题/错误信息 > 学生画像（Top-3 薄弱知识点）> 课程知识片段 > 最近对话。
超预算时先丢弃最旧的历史轮次，再减少/截断知识片段；当前问题与画像始终保留。
"""

from app.db.session import SessionLocal
from app.models.course import KnowledgePoint

MAX_CONTEXT_CHARS = 5000
PROFILE_MAX_CHARS = 200
CHUNK_MAX_CHARS = 500
HISTORY_MAX_ROUNDS = 4
HISTORY_TURN_MAX_CHARS = 200
WEAK_TOP_N = 3


def build_profile_hint(mastery: dict | None, course_id: int | None) -> tuple[str, int]:
    """从 mastery 取当前课程 Top-3 薄弱知识点，返回 (画像提示文本, 注入知识点数)。"""
    if not mastery or not course_id:
        return "", 0
    db = SessionLocal()
    try:
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
        kp_map = {str(k.id): k.name for k in kps}
    finally:
        db.close()

    weak = sorted(
        ((k, v) for k, v in mastery.items() if k in kp_map),
        key=lambda x: x[1],
    )[:WEAK_TOP_N]
    if not weak:
        return "", 0

    items = "、".join(f"{kp_map[k]}（{v}%）" for k, v in weak)
    hint = (
        f"\n\n【学生画像】该学生在本课程的薄弱知识点：{items}。"
        f"请结合其当前水平作答：若薄弱项与问题相关，先用一两句话补前置概念，再展开回答；"
        f"避免使用其未掌握的术语。"
    )
    return hint, len(weak)


def build_context(
    *,
    question: str,
    code: str = "",
    mastery: dict | None = None,
    course_id: int | None = None,
    history: list[dict] | None = None,
    chunks: list[dict] | None = None,
    guard_reason: str | None = None,
    error_info: str | None = None,
) -> tuple[dict, dict]:
    """按预算与优先级组装上下文，返回 (sections, meta)。

    sections: question / error_info / profile / kb / history / guard / code
    meta: {history_rounds, weak_kps, chunks, chars_used, chars_budget, truncated}
    """
    truncated = False

    # 1) 当前问题 / 错误信息（最高优先级，始终保留；极端超长才截断到总预算）
    q_text = (question or "").strip()
    err_text = (error_info or "").strip()
    core = q_text + (("\n" + err_text) if err_text else "")
    if len(core) > MAX_CONTEXT_CHARS:
        if q_text:
            q_text = q_text[:MAX_CONTEXT_CHARS]
            err_text = err_text[: max(0, MAX_CONTEXT_CHARS - len(q_text))]
        else:
            err_text = err_text[:MAX_CONTEXT_CHARS]
        core = q_text + (("\n" + err_text) if err_text else "")
        truncated = True
    remaining = MAX_CONTEXT_CHARS - len(core)

    # 2) 学生画像（≤200 字）
    profile_hint, weak_count = build_profile_hint(mastery, course_id)
    if profile_hint:
        if len(profile_hint) > PROFILE_MAX_CHARS:
            profile_hint = profile_hint[:PROFILE_MAX_CHARS]
            truncated = True
        if len(profile_hint) > remaining:
            profile_hint = ""
            weak_count = 0
            truncated = True
        else:
            remaining -= len(profile_hint)

    # 3) 课程知识片段（每条 ≤500 字，按相关度顺序装填，装不下则减少片段数）
    kb_parts: list[str] = []
    for c in chunks or []:
        content = (c.get("content") or "").strip()
        if len(content) > CHUNK_MAX_CHARS:
            content = content[:CHUNK_MAX_CHARS] + "…"
            truncated = True
        block = f"[来源:{c.get('source', '')}] {content}"
        if len(block) > remaining:
            truncated = True
            break
        kb_parts.append(block)
        remaining -= len(block)
    kb_text = "\n\n".join(kb_parts)

    # 4) 最近对话（≤4 轮，每轮问答各 ≤200 字；从最新往前装填，装不下先丢最旧轮次）
    hist_entries: list[str] = []
    for h in reversed((history or [])[-HISTORY_MAX_ROUNDS:]):
        q_txt = str(h.get("q", ""))[:HISTORY_TURN_MAX_CHARS]
        a_txt = str(h.get("a", ""))[:HISTORY_TURN_MAX_CHARS]
        if not q_txt:
            continue
        entry = f"学生：{q_txt}\n助手：{a_txt}"
        if len(entry) > remaining:
            truncated = True
            break
        hist_entries.append(entry)
        remaining -= len(entry)
    hist_entries.reverse()
    history_text = "\n".join(hist_entries)

    guard_text = (
        f"（上一次回答被风控拒绝，原因：{guard_reason}，请修正后重新回答。）" if guard_reason else ""
    )

    chars_used = MAX_CONTEXT_CHARS - remaining
    meta = {
        "history_rounds": len(hist_entries),
        "weak_kps": weak_count,
        "chunks": len(kb_parts),
        "chars_used": chars_used,
        "chars_budget": MAX_CONTEXT_CHARS,
        "truncated": truncated,
    }
    sections = {
        "question": q_text,
        "error_info": err_text,
        "code": code or "",
        "profile": profile_hint,
        "kb": kb_text,
        "history": history_text,
        "guard": guard_text,
    }
    return sections, meta
