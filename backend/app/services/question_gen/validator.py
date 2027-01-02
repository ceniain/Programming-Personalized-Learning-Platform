"""自动质量门禁：结构、知识点范围、查重、变式有效性、RAG 依据与出题 Guardian。"""

import json
from typing import Any

from sqlalchemy.orm import Session

from app.services.question_gen.dedupe import find_duplicate, is_numeric_only_variant
from app.services.question_gen.question_guardian import guard_candidate


def _ok(passed: bool, reason: str = "") -> dict:
    return {"passed": bool(passed), "reason": reason}


def _unique_options(options: object) -> bool:
    if not isinstance(options, list) or len(options) != 4:
        return False
    cleaned = []
    for o in options:
        if not isinstance(o, str) or not o.strip():
            return False
        cleaned.append(o.strip().lower())
    return len(set(cleaned)) == 4


def _validate_quiz(candidate: dict) -> tuple[bool, str]:
    stem = candidate.get("stem")
    if not isinstance(stem, str) or not (5 <= len(stem.strip()) <= 1000):
        return False, "题干长度需在 5~1000 字之间"
    if not _unique_options(candidate.get("options")):
        return False, "概念题必须提供 4 个互不重复的非空选项"
    answer = candidate.get("answer")
    if not isinstance(answer, str) or answer.strip().upper() not in ("A", "B", "C", "D"):
        return False, "概念题答案必须为 A/B/C/D 之一"
    explanation = candidate.get("explanation")
    if not isinstance(explanation, str) or len(explanation.strip()) < 3:
        return False, "概念题缺少答案解析"
    return True, ""


def _validate_code_shape(candidate: dict, language: str | None) -> tuple[bool, str]:
    if candidate.get("type") != "code":
        return False, "编程题题型必须为 code"
    if not language or candidate.get("language") != language:
        return False, f"编程题语言必须为 {language}，与课程方向一致"
    stem = candidate.get("stem")
    if not isinstance(stem, str) or not (5 <= len(stem.strip()) <= 2000):
        return False, "编程题题干长度需在 5~2000 字之间"
    if not isinstance(candidate.get("starter_code"), str) or not candidate.get("starter_code", "").strip():
        return False, "编程题缺少预置代码 starter_code"
    if not isinstance(candidate.get("reference_code"), str) or not candidate.get("reference_code", "").strip():
        return False, "编程题缺少参考解 reference_code"
    cases = candidate.get("test_cases")
    if not isinstance(cases, list) or len(cases) < 3:
        return False, "编程题测试用例不足 3 条"
    for i, case in enumerate(cases, 1):
        if not isinstance(case, dict):
            return False, f"第 {i} 条测试用例格式错误"
        if "expected" not in case:
            return False, f"第 {i} 条测试用例缺少 expected"
        if "args" in case:
            if not isinstance(case["args"], list):
                return False, f"第 {i} 条测试用例 args 必须是数组"
        elif "call" in case:
            if not str(case.get("call") or "").strip():
                return False, f"第 {i} 条测试用例 call 表达式为空"
        elif "input" in case:
            if not isinstance(case["input"], str):
                return False, f"第 {i} 条测试用例 input 必须是字符串"
        else:
            return False, f"第 {i} 条测试用例需使用 args/call/input 之一"
    if not _has_boundary_case(cases):
        return False, "测试用例缺少边界用例（如空输入、单元素、0/1/-1、极值）"
    return True, ""


def _is_boundary_value(value: Any, depth: int = 0) -> bool:
    if depth > 4:
        return False
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return value in (0, 1, -1)
    if isinstance(value, str):
        s = value.strip()
        if s in ("", "0", "1", "-1") or len(s) <= 2:
            return True
        return any(flag in s for flag in ("()", "[]", "''", '""'))
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return True
        if depth >= 1 and len(value) <= 1:
            return True
        return any(_is_boundary_value(v, depth + 1) for v in value)
    if isinstance(value, dict):
        if not value:
            return True
        return any(_is_boundary_value(v, depth + 1) for v in value.values())
    return False


def _has_boundary_case(cases: list[dict]) -> bool:
    for case in cases:
        if "args" in case and _is_boundary_value(case.get("args")):
            return True
        if "call" in case:
            expr = str(case.get("call") or "")
            if any(tok in expr for tok in ("()", "[]", "''", '""', "(0", ",0", "0,", "-1", "()")):
                return True
        if "input" in case:
            inp = str(case.get("input") or "").strip()
            if inp in ("", "0", "1", "-1") or any(tok in inp for tok in ("0 0", "1 ", " -1")):
                return True
    return False


def _candidate_summary(candidate: dict) -> str:
    return f"kp={candidate.get('kp_id')} type={candidate.get('type')}"


def validate_candidate(
    candidate: dict,
    ctx: dict,
    chunks: list[dict],
    db: Session,
    base_stem: str | None = None,
) -> dict:
    checks: dict[str, dict] = {}
    reasons: list[str] = []
    qtype = ctx.get("question_type")
    language = ctx.get("language")
    if base_stem is None and ctx.get("mode") == "example":
        base_stem = ctx.get("base_stem")

    # 1) 结构与范围
    if qtype == "code":
        schema_ok, schema_reason = _validate_code_shape(candidate, language)
    else:
        if candidate.get("type") == "code":
            schema_ok, schema_reason = False, "题型与请求不一致：当前为概念题请求"
        else:
            schema_ok, schema_reason = _validate_quiz(candidate)
    checks["schema"] = _ok(schema_ok, schema_reason)
    if not schema_ok:
        reasons.append(schema_reason)

    try:
        difficulty = int(candidate.get("difficulty"))
        diff_ok = 1 <= difficulty <= 5
    except Exception:
        diff_ok = False
    if not diff_ok:
        checks["difficulty"] = _ok(False, "难度必须为 1~5 的整数")
        reasons.append("难度必须为 1~5 的整数")
    else:
        checks["difficulty"] = _ok(True)

    # 2) 知识点范围
    kp_ok = candidate.get("kp_id") == ctx["kp"]["id"]
    kp_reason = "" if kp_ok else f"知识点必须为当前目标知识点（kp_id={ctx['kp']['id']}）"
    checks["kp"] = _ok(kp_ok, kp_reason)
    if not kp_ok:
        reasons.append(kp_reason)

    # 3) 变式有效性（仅例题变式模式）
    if ctx.get("mode") == "example" and base_stem:
        invalid_variant = is_numeric_only_variant(base_stem, candidate.get("stem") or "")
        variant_ok = (not invalid_variant) and bool((candidate.get("stem") or "").strip())
        variant_reason = "变式题仅修改数字/常量，未形成有效变式" if invalid_variant else ""
    else:
        variant_ok, variant_reason = True, ""
    checks["variant"] = _ok(variant_ok, variant_reason)
    if not variant_ok:
        reasons.append(variant_reason)

    # 4) 查重
    if schema_ok:
        try:
            is_dup, max_sim, dup_reason = find_duplicate(
                db, ctx["course"]["id"], candidate.get("stem") or ""
            )
        except Exception as exc:  # noqa: BLE001
            is_dup, max_sim, dup_reason = True, 0.0, f"查重校验异常：{str(exc)[:100]}"
        dedupe_ok = not is_dup
        dedupe_reason = dup_reason
        if not dedupe_ok:
            reasons.append(dedupe_reason)
        checks["dedupe"] = {**_ok(dedupe_ok, dedupe_reason), "max_similarity": round(float(max_sim or 0), 4)}
    else:
        checks["dedupe"] = _ok(False, "前置结构校验未通过，未执行查重")

    # 5) RAG 依据
    rag_ok = bool(chunks)
    rag_reason = f"命中 {len(chunks)} 条课程知识片段" if rag_ok else "课程知识库未命中相关片段"
    checks["rag"] = {**_ok(rag_ok, rag_reason), "chunk_count": len(chunks or [])}
    if not rag_ok:
        reasons.append(rag_reason)

    # 6) 出题专用 Guardian（前置通过才调用，避免无意义调用）
    if schema_ok and kp_ok and rag_ok:
        guard = guard_candidate(candidate, chunks)
        guardian_ok = bool(guard.get("passed"))
        guardian_reason = str(guard.get("reason") or "")
        if not guardian_ok:
            reasons.append(guardian_reason or "Guardian 一致性校验未通过")
        checks["guardian"] = _ok(guardian_ok, guardian_reason)
    else:
        checks["guardian"] = _ok(False, "前置校验未通过，未调用 Guardian")

    passed = all(bool(c.get("passed")) for c in checks.values())
    return {
        "candidate": candidate,
        "passed": passed,
        "checks": checks,
        "reasons": reasons,
    }


def validate_candidates(
    candidates: list[dict],
    ctx: dict,
    chunks: list[dict],
    db: Session,
) -> list[dict]:
    out = []
    for cand in candidates:
        out.append(
            validate_candidate(
                cand,
                ctx,
                chunks,
                db,
                base_stem=ctx.get("base_stem") if ctx.get("mode") == "example" else None,
            )
        )
    return out
