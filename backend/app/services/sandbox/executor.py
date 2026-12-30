"""代码沙箱执行器：Python 解释执行 + C/C++ 编译执行（子进程隔离 + 超时）。

判分模式（mode）：
- free  ：无测试用例 → 只运行、不判对错（passed=None），标记为自由练习（可传自定义 stdin）
- judge ：LeetCode 正式判分（args / call 用例）→ 构造输入、调用函数、结构化比较
- stdin ：输入输出判分（input / expected 用例）→ stdin 运行、比较 stdout（调试 / C / C++ 题）
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.core.config import settings

RUNNER_PATH = Path(__file__).with_name("_judge_runner.py")


def classify_case(case: dict) -> str:
    """识别单个测试用例的判分方式：args（函数参数）/ call（表达式）/ stdin（输入输出）。"""
    if not isinstance(case, dict):
        return "stdin"
    if "args" in case:
        return "args"
    if "call" in case:
        return "call"
    inp = case.get("input")
    if isinstance(inp, str) and inp.strip().startswith("call:"):
        return "call"
    return "stdin"


def derive_entry(starter_code: str | None) -> str | None:
    """从预置代码推导入口函数/方法名（class Solution 的方法优先，其次顶层 def）。"""
    if not starter_code:
        return None
    m = re.search(r"class\s+Solution\b.*?def\s+(\w+)\s*\(", starter_code, re.S)
    if m:
        return m.group(1)
    m = re.search(r"^def\s+(\w+)\s*\(", starter_code, re.M)
    if m:
        return m.group(1)
    return None


def _base_result(mode: str, passed, total: int = 0) -> dict:
    return {
        "mode": mode,
        "passed": passed,
        "passed_count": 0,
        "total": total,
        "cases": [],
        "stdout": "",
        "stderr": "",
        "duration": 0.0,
        "compile_error": False,
    }


def run_code(
    language: str,
    code: str,
    test_cases: list[dict] | None = None,
    timeout: int | None = None,
    entry: str | None = None,
    stdin: str | None = None,
    starter_code: str | None = None,
) -> dict:
    """统一入口，按 language 分发。返回 {mode, passed, passed_count, total, cases, stdout, stderr, duration, compile_error}。

    stdin：自由运行（无测试用例）时喂给程序的自定义输入，供学生自行调试判断。
    starter_code：题目预置代码（用于 C++ 函数型判分推断签名）。
    """
    timeout = timeout or settings.SANDBOX_TIMEOUT
    if language in ("python", "python3"):
        return _run_python(code, test_cases, timeout, entry, stdin)
    if language in ("c", "cpp"):
        return _run_native(code, language, test_cases, timeout, stdin, entry, starter_code)
    if language in ("java", "javascript", "typescript", "csharp"):
        label = {"java": "Java", "javascript": "JavaScript", "typescript": "TypeScript", "csharp": "C#"}[language]
        msg = f"{label} 暂未接入代码沙箱（仅提供语言选项），请使用 Python / C / C++ 运行或判分"
        if test_cases:
            r = _base_result("judge", False, len(test_cases))
            r["cases"] = [{"passed": False, "got": None, "expected": str(c.get("expected"))[:200], "error": msg} for c in test_cases]
            r["stderr"] = msg
            return r
        r = _base_result("free", None)
        r["stderr"] = msg
        return r
    r = _base_result("free", None)
    r["stderr"] = f"不支持的语言：{language}"
    return r


# ---------- Python ----------

def _run_python(code: str, test_cases: list[dict] | None, timeout: int, entry: str | None, stdin: str | None = None) -> dict:
    if not test_cases:
        return _run_python_free(code, timeout, stdin)

    stdin_cases = [(i, c) for i, c in enumerate(test_cases) if classify_case(c) == "stdin"]
    func_cases = [(i, c) for i, c in enumerate(test_cases) if classify_case(c) != "stdin"]

    total = len(test_cases)
    passed_count = 0
    case_results: list[dict | None] = [None] * total
    stdout_parts, stderr_parts = [], []
    duration = 0.0

    if stdin_cases:
        for idx, c in stdin_cases:
            r = _run_python_stdin_case(code, c, timeout)
            duration += r["duration"]
            stdout_parts.append(r["stdout"])
            stderr_parts.append(r["stderr"])
            case_results[idx] = {
                "passed": bool(r["passed"]),
                "got": r["stdout"].strip()[:200],
                "expected": str(c.get("expected", ""))[:200],
                "error": None,
            }
            if r["passed"]:
                passed_count += 1

    if func_cases:
        r = _run_python_judge(code, [c for _, c in func_cases], timeout, entry)
        duration += r["duration"]
        stdout_parts.append(r["stdout"])
        stderr_parts.append(r["stderr"])
        for k, (idx, c) in enumerate(func_cases):
            cr = r["cases"][k] if k < len(r["cases"]) else {"passed": False, "got": None, "expected": c.get("expected"), "error": "判分运行器未返回结果"}
            case_results[idx] = cr
            if cr.get("passed"):
                passed_count += 1

    out = _base_result("judge" if func_cases else "stdin", passed_count == total, total)
    out.update(
        passed_count=passed_count,
        cases=[c for c in case_results if c is not None],
        stdout="\n".join(s for s in stdout_parts if s),
        stderr="\n".join(s for s in stderr_parts if s),
        duration=round(duration, 3),
    )
    return out


def _run_python_free(code: str, timeout: int, stdin: str | None = None) -> dict:
    """自由练习：只运行、不判对错（passed=None），可传自定义 stdin。"""
    out = _base_result("free", None)
    with tempfile.TemporaryDirectory() as tmp:
        py_file = Path(tmp) / "main.py"
        py_file.write_text(code, encoding="utf-8")
        t0 = time.time()
        try:
            proc = subprocess.run(
                [sys.executable, str(py_file)],
                input=stdin or "",
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                cwd=tmp,
            )
            out["stdout"] = proc.stdout
            out["stderr"] = proc.stderr
        except subprocess.TimeoutExpired:
            out["stderr"] = f"运行超时（超过 {timeout} 秒）"
        out["duration"] = round(time.time() - t0, 3)
    return out


def _run_python_stdin_case(code: str, case: dict, timeout: int) -> dict:
    """输入输出判分：以 stdin 运行程序，比较 stdout。"""
    with tempfile.TemporaryDirectory() as tmp:
        py_file = Path(tmp) / "main.py"
        py_file.write_text(code, encoding="utf-8")
        t0 = time.time()
        try:
            proc = subprocess.run(
                [sys.executable, str(py_file)],
                input=case.get("input", ""),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                cwd=tmp,
            )
            dur = time.time() - t0
            expected = case.get("expected")
            passed = proc.returncode == 0 and proc.stdout.strip() == str(expected).strip()
            return {"passed": passed, "stdout": proc.stdout, "stderr": proc.stderr, "duration": dur}
        except subprocess.TimeoutExpired:
            return {"passed": False, "stdout": "", "stderr": f"运行超时（超过 {timeout} 秒）", "duration": time.time() - t0}


def _run_python_judge(code: str, cases: list[dict], timeout: int, entry: str | None) -> dict:
    """LeetCode 正式判分：调用函数并结构化比较返回值。"""
    result = {"cases": [], "stdout": "", "stderr": "", "duration": 0.0}
    with tempfile.TemporaryDirectory() as tmp:
        sol_file = Path(tmp) / "solution.py"
        cfg_file = Path(tmp) / "cases.json"
        runner_file = Path(tmp) / "runner.py"
        sol_file.write_text(code, encoding="utf-8")
        shutil.copyfile(RUNNER_PATH, runner_file)

        # 用例级 entry 优先；否则用题目预置代码推导的入口名
        case_entry = next((c.get("entry") for c in cases if c.get("entry")), None) or entry
        cfg_file.write_text(json.dumps({"cases": cases, "entry": case_entry}, ensure_ascii=False), encoding="utf-8")

        t0 = time.time()
        try:
            proc = subprocess.run(
                [sys.executable, str(runner_file), str(cfg_file), str(sol_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            result["duration"] = round(time.time() - t0, 3)
            result["stderr"] = f"运行超时（超过 {timeout} 秒）"
            result["cases"] = [{"passed": False, "got": None, "expected": c.get("expected"), "error": "运行超时"} for c in cases]
            return result
        result["duration"] = round(time.time() - t0, 3)

        try:
            payload = json.loads(proc.stdout)
        except Exception:
            result["stderr"] = (proc.stderr or proc.stdout or "判分运行器无输出")[:2000]
            result["cases"] = [{"passed": False, "got": None, "expected": c.get("expected"), "error": "判分运行器异常"} for c in cases]
            return result

        result["stdout"] = payload.get("stdout", "")
        result["stderr"] = payload.get("stderr", "")
        for item in payload.get("results", []):
            result["cases"].append(
                {
                    "passed": bool(item.get("passed")),
                    "got": _short(item.get("got")),
                    "expected": _short(item.get("expected")),
                    "error": item.get("error"),
                }
            )
    return result


def _short(v) -> str:
    try:
        s = json.dumps(v, ensure_ascii=False, default=str)
    except Exception:
        s = str(v)
    return s[:300]


# ---------- C / C++ ----------

def _gpp_path() -> str:
    """C++ 编译器路径：优先配置 GPP_PATH，否则取 GCC_PATH 同目录下的 g++.exe。"""
    if settings.GPP_PATH:
        return settings.GPP_PATH
    gcc = Path(settings.GCC_PATH)
    if gcc.name:
        cand = gcc.with_name("g++.exe")
        if cand.exists():
            return str(cand)
    return "g++"


def _native_toolchain(language: str) -> tuple[str, str, list[str]]:
    """返回 (源码后缀, 编译器, 编译参数)。"""
    if language == "cpp":
        return "main.cpp", _gpp_path(), ["-std=c++11"]
    return "main.c", settings.GCC_PATH, ["-std=c99"]


def _run_native(
    code: str,
    language: str,
    test_cases: list[dict] | None,
    timeout: int,
    stdin: str | None = None,
    entry: str | None = None,
    starter_code: str | None = None,
) -> dict:
    """C / C++ 编译执行：无测试用例为自由练习（可传自定义 stdin）；有测试用例为正式判分（C 支持 stdin，C++ 支持 stdin 与函数型）。"""
    lang_name = "C++" if language == "cpp" else "C"
    # C++ 函数型（args）测试用例：自动生成评测脚手架进行 LeetCode 模式判分
    if test_cases and language == "cpp" and any(classify_case(tc) != "stdin" for tc in test_cases):
        from app.services.sandbox import cpp_harness

        jr = cpp_harness.run_cpp_judge(code, test_cases, timeout, entry, starter_code, _gpp_path())
        total = len(test_cases)
        passed_count = sum(1 for c in jr["cases"] if c.get("passed"))
        out = _base_result("judge", passed_count == total, total)
        out.update(
            passed_count=passed_count,
            cases=jr["cases"],
            stdout=jr.get("stdout", ""),
            stderr=jr.get("stderr", ""),
            duration=jr.get("duration", 0.0),
            compile_error=bool(jr.get("compile_error")),
        )
        return out

    mode = "stdin" if test_cases else "free"
    out = _base_result(mode, None if not test_cases else False, len(test_cases or []))
    suffix, compiler, flags = _native_toolchain(language)
    with tempfile.TemporaryDirectory() as tmp:
        src_file = Path(tmp) / suffix
        src_file.write_text(code, encoding="utf-8")
        exe = Path(tmp) / "main.exe"

        try:
            compile_proc = subprocess.run(
                [compiler, str(src_file), *flags, "-o", str(exe)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
        except FileNotFoundError:
            out["stderr"] = f"未找到 {lang_name} 编译器：{compiler}，请安装 MinGW 或配置 GCC_PATH / GPP_PATH"
            out["compile_error"] = True
            out["passed"] = False
            return out

        if compile_proc.returncode != 0:
            out["stderr"] = compile_proc.stderr
            out["compile_error"] = True
            out["passed"] = False
            return out

        # 无测试用例：自由练习（只编译运行、不判对错，支持自定义 stdin）
        if not test_cases:
            t0 = time.time()
            try:
                proc = subprocess.run(
                    [str(exe)],
                    input=stdin or "",
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                    cwd=tmp,
                )
                out["stdout"] = proc.stdout
                out["stderr"] = proc.stderr
            except subprocess.TimeoutExpired:
                out["stderr"] = f"运行超时（超过 {timeout} 秒）"
            out["duration"] = round(time.time() - t0, 3)
            return out

        # 输入输出判分
        passed_count = 0
        case_results = []
        outs, errs, total_dur = [], [], 0.0
        for idx, tc in enumerate(test_cases):
            if classify_case(tc) != "stdin":
                case_results.append({"passed": False, "got": None, "expected": tc.get("expected"), "error": f"{lang_name} 仅支持输入输出测试用例"})
                continue
            try:
                t0 = time.time()
                proc = subprocess.run(
                    [str(exe)],
                    input=tc.get("input", ""),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                    cwd=tmp,
                )
                total_dur += time.time() - t0
                outs.append(proc.stdout)
                errs.append(proc.stderr)
                ok = proc.returncode == 0 and proc.stdout.strip() == str(tc.get("expected")).strip()
                case_results.append({"passed": ok, "got": proc.stdout.strip()[:200], "expected": str(tc.get("expected", ""))[:200], "error": None})
                if ok:
                    passed_count += 1
            except subprocess.TimeoutExpired:
                errs.append(f"运行超时（超过 {timeout} 秒）")
                case_results.append({"passed": False, "got": None, "expected": tc.get("expected"), "error": "运行超时"})

        out.update(
            passed=passed_count == len(test_cases),
            passed_count=passed_count,
            cases=case_results,
            stdout="\n".join(outs),
            stderr="\n".join(errs),
            duration=round(total_dur, 3),
        )
    return out
