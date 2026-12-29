"""代码沙箱执行器：Python 解释执行 + C 语言 gcc 编译执行（子进程隔离 + 超时）。"""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.core.config import settings


def run_code(language: str, code: str, test_cases: list[dict] | None = None, timeout: int | None = None) -> dict:
    """统一入口，按 language 分发。返回 {stdout, stderr, passed, duration, compile_error}。"""
    timeout = timeout or settings.SANDBOX_TIMEOUT
    if language == "python":
        return _run_python(code, test_cases, timeout)
    if language == "c":
        return _run_c(code, test_cases, timeout)
    return {"stdout": "", "stderr": f"不支持的语言：{language}", "passed": False, "duration": 0.0}


def _run_python(code: str, test_cases: list[dict] | None, timeout: int) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        py_file = Path(tmp) / "main.py"
        py_file.write_text(code, encoding="utf-8")
        cases = test_cases or [{"input": "", "expected": None}]

        outs, errs, passed_count, total_dur = [], [], 0, 0.0
        for tc in cases:
            try:
                t0 = time.time()
                proc = subprocess.run(
                    [sys.executable, str(py_file)],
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
                expected = tc.get("expected")
                if expected is not None:
                    if proc.stdout.strip() == str(expected).strip() and proc.returncode == 0:
                        passed_count += 1
                else:
                    if proc.returncode == 0:
                        passed_count += 1
            except subprocess.TimeoutExpired:
                errs.append(f"运行超时（超过 {timeout} 秒）")
                return {"stdout": "\n".join(outs), "stderr": "\n".join(errs), "passed": False, "duration": round(total_dur, 3)}

        return {
            "stdout": "\n".join(outs),
            "stderr": "\n".join(errs),
            "passed": passed_count == len(cases) and len(cases) > 0,
            "duration": round(total_dur, 3),
            "compile_error": False,
        }


def _run_c(code: str, test_cases: list[dict] | None, timeout: int) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "main.c"
        c_file.write_text(code, encoding="utf-8")
        exe = Path(tmp) / "main.exe"

        gcc = settings.GCC_PATH
        try:
            compile_proc = subprocess.run(
                [gcc, str(c_file), "-std=c99", "-o", str(exe)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
        except FileNotFoundError:
            return {"stdout": "", "stderr": f"未找到 C 编译器：{gcc}，请安装 MinGW 或配置 GCC_PATH", "passed": False, "duration": 0.0, "compile_error": True}

        if compile_proc.returncode != 0:
            return {"stdout": "", "stderr": compile_proc.stderr, "passed": False, "duration": 0.0, "compile_error": True}

        cases = test_cases or [{"input": "", "expected": None}]
        outs, errs, passed_count, total_dur = [], [], 0, 0.0
        for tc in cases:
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
                expected = tc.get("expected")
                if expected is not None:
                    if proc.stdout.strip() == str(expected).strip() and proc.returncode == 0:
                        passed_count += 1
                else:
                    if proc.returncode == 0:
                        passed_count += 1
            except subprocess.TimeoutExpired:
                errs.append(f"运行超时（超过 {timeout} 秒）")
                return {"stdout": "\n".join(outs), "stderr": "\n".join(errs), "passed": False, "duration": round(total_dur, 3), "compile_error": False}

        return {
            "stdout": "\n".join(outs),
            "stderr": "\n".join(errs),
            "passed": passed_count == len(cases) and len(cases) > 0,
            "duration": round(total_dur, 3),
            "compile_error": False,
        }
