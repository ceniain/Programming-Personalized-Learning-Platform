"""执行锚定 Guardian 的代码沙箱验证服务。

能力：
- 提取回答中的 Markdown 代码块；
- Python 语法检查 + 自由运行；C/C++ 有 main 编译运行、无 main 仅语法检查；
- 统一超时、LRU 缓存、全局并发限制与失败降级（不阻断主回答）。
"""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.services.sandbox import executor

MAX_BLOCKS = 2
BLOCK_TIMEOUT = 3.0
CACHE_TTL = 600.0
CACHE_MAX = 128
SEM_WAIT = 1.5

_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_LOCK = threading.Lock()
_SEM = threading.BoundedSemaphore(2)
_ASYNC_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="code-verify")

_LANG_ALIASES = {
    "py": "python",
    "python": "python",
    "python3": "python",
    "c": "c",
    "cpp": "cpp",
    "c++": "cpp",
    "cc": "cpp",
}
_LANG_LABELS = {"python": "Python", "c": "C", "cpp": "C++"}

_BLOCK_RE = re.compile(r"```([A-Za-z0-9_+#-]*)[ \t]*\n(.*?)```", re.S)


def _norm_lang(lang: str | None, default: str | None = None) -> str:
    key = (lang or "").strip().lower()
    if not key and default:
        key = default.strip().lower()
    return _LANG_ALIASES.get(key, key or "text")


def extract_code_blocks(text: str, default_language: str | None = None) -> list[dict]:
    """提取 Markdown 围栏代码块，返回 [{language, code}]。"""
    blocks: list[dict] = []
    for m in _BLOCK_RE.finditer(text or ""):
        lang = _norm_lang(m.group(1), default_language)
        code = m.group(2).strip("\n")
        if code.strip():
            blocks.append({"language": lang, "code": code})
    return blocks


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _cache_get(key: str) -> dict | None:
    with _CACHE_LOCK:
        item = _CACHE.get(key)
        if not item:
            return None
        ts, res = item
        if time.time() - ts > CACHE_TTL:
            _CACHE.pop(key, None)
            return None
        return dict(res)


def _cache_set(key: str, res: dict) -> None:
    with _CACHE_LOCK:
        if len(_CACHE) >= CACHE_MAX:
            oldest = min(_CACHE.items(), key=lambda kv: kv[1][0])[0]
            _CACHE.pop(oldest, None)
        _CACHE[key] = (time.time(), dict(res))


def _result(language: str, status: str, message: str = "", duration: float = 0.0) -> dict:
    return {
        "language": language,
        "status": status,
        "message": message[:300],
        "duration": round(duration, 3),
    }


def _verify_python(code: str, stdin: str | None) -> dict:
    try:
        compile(code, "<verify>", "exec")
    except SyntaxError as e:
        return _result("python", "failed", f"SyntaxError: {e.msg} (line {e.lineno})")
    if re.search(r"\binput\s*\(", code) and not stdin:
        return _result("python", "skipped", "代码含 input() 且未提供输入，跳过运行验证")
    t0 = time.time()
    try:
        r = executor.run_code("python", code, None, timeout=int(BLOCK_TIMEOUT), stdin=stdin)
    except Exception as e:  # noqa: BLE001
        return _result("python", "skipped", f"验证异常：{e}", time.time() - t0)
    dur = time.time() - t0
    stderr = (r.get("stderr") or "").strip()
    if "运行超时" in stderr:
        return _result("python", "timeout", stderr, dur)
    if stderr:
        if "EOFError" in stderr or "EOF when reading" in stderr:
            return _result("python", "skipped", "缺少输入，跳过运行验证", dur)
        first = next((ln for ln in stderr.splitlines() if ln.strip()), stderr)
        return _result("python", "failed", first, dur)
    return _result("python", "passed", "运行通过", dur)


def _verify_native(code: str, language: str, stdin: str | None) -> dict:
    suffix, compiler, flags = executor._native_toolchain(language)
    has_main = re.search(r"\bmain\s*\(", code) is not None
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / suffix
        src.write_text(code, encoding="utf-8")
        t0 = time.time()
        if not has_main:
            try:
                proc = subprocess.run(
                    [compiler, str(src), *flags, "-fsyntax-only"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=BLOCK_TIMEOUT,
                )
            except subprocess.TimeoutExpired:
                return _result(language, "timeout", "语法检查超时", time.time() - t0)
            except FileNotFoundError:
                return _result(language, "skipped", f"未找到编译器：{compiler}", time.time() - t0)
            dur = time.time() - t0
            if proc.returncode != 0:
                first = next((ln for ln in (proc.stderr or "").splitlines() if "error" in ln.lower()), "")
                return _result(language, "failed", first or (proc.stderr or "语法检查失败")[:200], dur)
            return _result(language, "syntax_ok", "语法检查通过（片段未运行）", dur)

        exe = Path(tmp) / "verify.exe"
        try:
            comp = subprocess.run(
                [compiler, str(src), *flags, "-o", str(exe)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=BLOCK_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            return _result(language, "timeout", "编译超时", time.time() - t0)
        except FileNotFoundError:
            return _result(language, "skipped", f"未找到编译器：{compiler}", time.time() - t0)
        if comp.returncode != 0:
            first = next((ln for ln in (comp.stderr or "").splitlines() if "error" in ln.lower()), "")
            return _result(language, "failed", first or (comp.stderr or "编译失败")[:200], time.time() - t0)
        try:
            run = subprocess.run(
                [str(exe)],
                input=stdin or "",
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=BLOCK_TIMEOUT,
                cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            return _result(language, "timeout", "运行超时", time.time() - t0)
        dur = time.time() - t0
        if run.returncode != 0:
            msg = (run.stderr or run.stdout or f"退出码 {run.returncode}").strip()
            return _result(language, "failed", msg.splitlines()[0] if msg else "运行失败", dur)
        return _result(language, "passed", "编译运行通过", dur)


def verify_block(language: str, code: str, stdin: str | None = None) -> dict:
    """验证单个代码块，带缓存、并发限制与失败降级。"""
    lang = _norm_lang(language)
    if lang not in _LANG_LABELS:
        return _result(lang, "skipped", f"暂不支持验证 {lang or '未知'} 代码块")
    if not (code or "").strip():
        return _result(lang, "skipped", "代码块为空")
    raw = f"{lang}\x00{stdin or ''}\x00{code}"
    key = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    cached = _cache_get(key)
    if cached is not None:
        cached["cached"] = True
        return cached

    if not _SEM.acquire(timeout=SEM_WAIT):
        return _result(lang, "busy", "验证服务繁忙，已跳过")
    try:
        if lang == "python":
            res = _verify_python(code, stdin)
        else:
            res = _verify_native(code, lang, stdin)
    except Exception as e:  # noqa: BLE001
        res = _result(lang, "skipped", f"验证异常：{e}")
    finally:
        _SEM.release()
    if res.get("status") not in ("busy", "timeout", "skipped"):
        _cache_set(key, res)
    return res


def _annotation(res: dict) -> str:
    status = res.get("status")
    label = _LANG_LABELS.get(res.get("language", ""), res.get("language", ""))
    dur = res.get("duration") or 0.0
    if status == "passed":
        return f"> 沙箱验证：已通过 {label} 沙箱验证（{dur:.2f}s）"
    if status == "syntax_ok":
        return f"> 沙箱验证：语法检查通过（片段未运行，{dur:.2f}s）"
    if status == "failed":
        return f"> 沙箱验证：未通过（{(res.get('message') or '运行失败')[:120]}）"
    if status == "timeout":
        return "> 沙箱验证：验证超时，已跳过"
    if status == "busy":
        return "> 沙箱验证：验证服务繁忙，已跳过"
    return f"> 沙箱验证：已跳过（{(res.get('message') or '未验证')[:120]}）"


def verify_answer(
    text: str,
    language_hint: str | None = None,
    strict: bool = False,
    max_blocks: int = MAX_BLOCKS,
    budget_sec: float = 5.0,
) -> dict:
    """验证回答中的代码块并生成标注文本。

    返回 {text, checks, failed}；严格模式下只有明确 failed 才置 failed=True，
    超时/繁忙/缺少输入等基础设施或片段不完整情况不触发重生成。
    """
    blocks = extract_code_blocks(text, language_hint)
    if not blocks:
        return {"text": text, "checks": [], "failed": False}

    deadline = time.time() + budget_sec
    checks: list[dict] = []
    pieces: list[str] = []
    last = 0
    idx = 0
    for m in _BLOCK_RE.finditer(text or ""):
        code = m.group(2).strip("\n")
        if not code.strip():
            continue
        lang = _norm_lang(m.group(1), language_hint)
        if idx < max_blocks:
            if time.time() >= deadline:
                res = _result(lang, "timeout", "验证总预算已用完")
            else:
                res = verify_block(lang, code)
            checks.append(res)
        else:
            res = _result(lang, "skipped", f"仅验证前 {max_blocks} 个代码块")
        idx += 1
        pieces.append(text[last : m.end()])
        pieces.append("\n" + _annotation(res))
        last = m.end()
    pieces.append(text[last:])
    failed = strict and any(c.get("status") == "failed" for c in checks)
    return {"text": "".join(pieces), "checks": checks, "failed": failed}


def run_chat_verification(qa_log_id: int, answer: str, language_hint: str | None = None) -> list[dict]:
    """同步执行答疑回答的宽松验证，并把 code_checks 写回 qa_logs.context_meta。"""
    from app.db.session import SessionLocal
    from app.models.log import QaLog

    try:
        res = verify_answer(answer, language_hint=language_hint, strict=False, budget_sec=6.0)
        checks = res.get("checks") or []
    except Exception as e:  # noqa: BLE001
        checks = [_result(language_hint or "text", "skipped", f"验证服务异常：{e}")]

    db = SessionLocal()
    try:
        log = db.get(QaLog, qa_log_id)
        if log is not None:
            try:
                meta = json.loads(log.context_meta or "{}")
            except Exception:  # noqa: BLE001
                meta = {}
            meta["code_checks"] = checks
            log.context_meta = json.dumps(meta, ensure_ascii=False)
            db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
    finally:
        db.close()
    return checks


def schedule_chat_verification(qa_log_id: int, answer: str, language_hint: str | None = None) -> None:
    """提交异步验证任务；任何异常都在任务内部降级，不影响主回答。"""
    try:
        _ASYNC_POOL.submit(run_chat_verification, qa_log_id, answer, language_hint)
    except Exception:  # noqa: BLE001
        pass
