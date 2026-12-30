"""轻量过程性学习行为分析：错误类型、代码改动跨度、卡壳类型规则与建议。

全部为本地规则计算，不调用 LLM，保证低延迟与可解释性。
"""

from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from app.models.log import CodeRun

BEHAVIOR_LABELS = {
    "initial": "首次尝试",
    "normal": "状态正常",
    "syntax": "语法卡壳",
    "logic": "逻辑卡壳",
    "concept": "概念卡壳",
    "blind": "盲目试错",
}

BEHAVIOR_ADVICE = {
    "initial": "先通读题目与预置代码，写出你的思路后再运行验证。",
    "normal": "运行状态正常，可以继续尝试边界用例或进入下一题。",
    "syntax": "先定位报错行，检查括号、分号、缩进和类型声明，再重新编译运行。",
    "logic": "用最小样例手算预期结果，并打印关键中间变量，逐段核对逻辑。",
    "concept": "先回看知识点讲解或向 AI 助手询问概念，再动手修改代码。",
    "blind": "停止连续试跑：先用自己的话写下思路，再每次只改一处并观察结果。",
}


def classify_error(stderr: str | None, compile_error: bool, passed, mode: str = "free") -> str:
    """根据沙箱输出判定错误类型。"""
    text = stderr or ""
    if compile_error or any(k in text for k in ("SyntaxError", "IndentationError", "TabError", "编译错误")):
        return "syntax"
    if text.strip():
        return "runtime"
    if passed is True:
        return "passed"
    if passed is False:
        return "wrong_answer"
    return "free"


def code_diff_span(prev_code: str | None, code: str) -> float | None:
    """与上一次运行的代码差异比例（0 相同，1 完全不同）。"""
    if prev_code is None:
        return None
    a = (prev_code or "").strip()
    b = (code or "").strip()
    if not a and not b:
        return 0.0
    return round(1.0 - SequenceMatcher(None, a, b).ratio(), 4)


def classify_behavior(
    run_seq: int,
    diff_span: float | None,
    elapsed_sec: float | None,
    error_type: str,
    passed,
    prev_error_type: str | None = None,
) -> str:
    """按规则判定卡壳类型，优先级：通过/自由正常 > 语法 > 盲目试错 > 首次 > 逻辑 > 概念。"""
    if passed == 1 or (passed is None and error_type == "free"):
        return "normal"
    if error_type == "syntax":
        return "syntax"
    if run_seq >= 4 and (
        (diff_span is not None and diff_span > 0.5) or (elapsed_sec is not None and elapsed_sec < 20)
    ):
        return "blind"
    if run_seq <= 1:
        return "initial"
    if diff_span is not None and diff_span < 0.25:
        return "logic"
    if diff_span is not None and diff_span >= 0.25 and (prev_error_type is None or prev_error_type == error_type):
        return "concept"
    return "logic"


def advice_for(behavior_type: str | None) -> str:
    return BEHAVIOR_ADVICE.get(behavior_type or "", BEHAVIOR_ADVICE["initial"])


def label_for(behavior_type: str | None) -> str:
    return BEHAVIOR_LABELS.get(behavior_type or "", "首次尝试")


def behavior_payload(
    behavior_type: str | None,
    run_seq: int | None = None,
    diff_span: float | None = None,
    elapsed_sec: float | None = None,
) -> dict:
    return {
        "type": behavior_type or "initial",
        "label": label_for(behavior_type),
        "advice": advice_for(behavior_type),
        "run_seq": run_seq,
        "diff_span": diff_span,
        "elapsed_sec": round(elapsed_sec, 2) if elapsed_sec is not None else None,
    }


def _run_brief(r: CodeRun) -> dict:
    return {
        "id": r.id,
        "exercise_id": r.exercise_id,
        "language": r.language,
        "error_type": r.error_type,
        "behavior_type": r.behavior_type or "initial",
        "behavior_label": label_for(r.behavior_type),
        "advice": advice_for(r.behavior_type),
        "run_seq": r.run_seq,
        "diff_span": r.diff_span,
        "elapsed_sec": round(r.elapsed_sec, 2) if r.elapsed_sec is not None else None,
        "passed": r.passed,
        "created_at": str(r.created_at) if r.created_at else None,
    }


def summarize_behavior(db: Session, user_id: int, limit: int = 10) -> dict:
    """汇总最近运行记录：最新诊断、各类型次数、最近 N 条明细。"""
    rows = (
        db.query(CodeRun)
        .filter(CodeRun.user_id == user_id)
        .order_by(CodeRun.id.desc())
        .limit(100)
        .all()
    )
    stats: dict[str, int] = {}
    for r in rows:
        key = r.behavior_type or "initial"
        stats[key] = stats.get(key, 0) + 1
    latest = _run_brief(rows[0]) if rows else None
    if latest:
        latest["behavior"] = behavior_payload(
            latest["behavior_type"], latest["run_seq"], latest["diff_span"], latest["elapsed_sec"]
        )
    return {
        "latest": latest,
        "stats": [
            {"type": k, "label": label_for(k), "count": v}
            for k, v in sorted(stats.items(), key=lambda kv: -kv[1])
        ],
        "recent": [_run_brief(r) for r in rows[:limit]],
    }
