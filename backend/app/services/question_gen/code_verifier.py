"""代码题沙箱验证：参考解必须通过全部生成测试用例（≥3 条且含边界用例）。"""

import time

from app.services.sandbox import executor
from app.services.question_gen.validator import _has_boundary_case

SUPPORTED_LANGUAGES = ("python", "c", "cpp")


def verify_code_candidate(candidate: dict, language: str | None) -> dict:
    cases = candidate.get("test_cases") or []
    total = len(cases) if isinstance(cases, list) else 0
    base = {"passed": False, "passed_count": 0, "total": total, "duration_ms": 0, "reason": ""}
    if language not in SUPPORTED_LANGUAGES:
        return {**base, "reason": f"不支持的编程语言：{language}"}
    if candidate.get("language") != language:
        return {**base, "reason": f"候选语言与课程方向不一致，应为 {language}"}
    if not isinstance(cases, list) or total < 3:
        return {**base, "reason": "测试用例不足 3 条，无法完成沙箱验证"}
    if not _has_boundary_case(cases):
        return {**base, "reason": "测试用例缺少边界用例，无法完成严格验证"}
    code = candidate.get("reference_code") or ""
    if not str(code).strip():
        return {**base, "reason": "缺少参考解，无法完成沙箱验证"}
    t0 = time.time()
    try:
        res = executor.run_code(
            language=language,
            code=code,
            test_cases=cases,
            starter_code=candidate.get("starter_code"),
        )
    except Exception as exc:  # noqa: BLE001
        return {
            **base,
            "duration_ms": int((time.time() - t0) * 1000),
            "reason": f"沙箱执行异常：{str(exc)[:120]}",
        }
    passed_count = int(res.get("passed_count") or 0)
    ok = bool(res.get("passed")) and passed_count == total and not res.get("compile_error")
    reason = ""
    if res.get("compile_error"):
        reason = "参考解编译失败"
    elif not ok:
        reason = f"参考解未通过全部测试用例（{passed_count}/{total}）"
    return {
        "passed": ok,
        "passed_count": passed_count,
        "total": total,
        "duration_ms": int((time.time() - t0) * 1000),
        "reason": reason,
    }
