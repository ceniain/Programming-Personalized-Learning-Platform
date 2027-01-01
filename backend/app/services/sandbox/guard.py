"""沙箱进程级防护：环境变量白名单、资源限制、超时杀进程树、输出截断、并发限制。

Windows 使用 Job Object 限制内存与进程数并在作业关闭时终止子进程；POSIX 使用 setrlimit 降级。
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from app.core.config import settings

_SEM = threading.BoundedSemaphore(max(1, settings.SANDBOX_CONCURRENCY))
_ENV_WHITELIST = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "WINDIR", "LANG", "LC_ALL")

_K32 = None
if sys.platform == "win32":
    try:
        import ctypes
        import ctypes.wintypes as wt

        _K32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _K32.CreateJobObjectW.restype = wt.HANDLE
        _K32.CreateJobObjectW.argtypes = [wt.LPVOID, wt.LPCWSTR]
        _K32.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, wt.LPVOID, wt.DWORD]
        _K32.SetInformationJobObject.restype = wt.BOOL
        _K32.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
        _K32.AssignProcessToJobObject.restype = wt.BOOL
        _K32.CloseHandle.argtypes = [wt.HANDLE]
        _K32.CloseHandle.restype = wt.BOOL
    except Exception:
        _K32 = None


def safe_env() -> dict[str, str]:
    """最小环境变量白名单，不向学生代码暴露 .env 中的密钥与连接串。"""
    env = {k: os.environ[k] for k in _ENV_WHITELIST if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _read_limited(path: Path, limit: int | None = None) -> str:
    limit = limit or settings.SANDBOX_MAX_OUTPUT_BYTES
    size = path.stat().st_size if path.exists() else 0
    with open(path, "rb") as f:
        raw = f.read(limit)
    text = raw.decode("utf-8", errors="replace")
    if size > limit:
        text += "\n...[输出过长已截断]"
    return text


class _WinJob:
    """Windows Job Object：限制内存、活跃进程数，句柄关闭时终止全部子进程。"""

    def __init__(self, limit_resources: bool = True) -> None:
        self.handle = None
        if _K32 is None or not limit_resources:
            return
        try:
            import ctypes

            class IO_COUNTERS(ctypes.Structure):
                _fields_ = [("ReadOperationCount", ctypes.c_uint64), ("WriteOperationCount", ctypes.c_uint64),
                            ("OtherOperationCount", ctypes.c_uint64), ("ReadTransferCount", ctypes.c_uint64),
                            ("WriteTransferCount", ctypes.c_uint64), ("OtherTransferCount", ctypes.c_uint64)]

            class BASIC_LIMIT(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                            ("SchedulingClass", ctypes.c_uint32)]

            class EXT_LIMIT(ctypes.Structure):
                _fields_ = [("BasicLimitInformation", BASIC_LIMIT), ("IoInfo", IO_COUNTERS),
                            ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

            handle = _K32.CreateJobObjectW(None, None)
            if not handle:
                return
            info = EXT_LIMIT()
            # ACTIVE_PROCESS(0x8) | PROCESS_MEMORY(0x100) | JOB_MEMORY(0x200) | KILL_ON_JOB_CLOSE(0x2000)
            info.BasicLimitInformation.LimitFlags = 0x0008 | 0x0100 | 0x0200 | 0x2000
            info.BasicLimitInformation.ActiveProcessLimit = max(1, settings.SANDBOX_MAX_PROCS)
            mem = settings.SANDBOX_MEMORY_MB * 1024 * 1024
            info.ProcessMemoryLimit = mem
            info.JobMemoryLimit = mem
            ok = _K32.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info))
            if ok:
                self.handle = handle
            else:
                _K32.CloseHandle(handle)
        except Exception:
            self.handle = None

    def assign(self, proc: subprocess.Popen) -> None:
        if self.handle is None:
            return
        try:
            _K32.AssignProcessToJobObject(self.handle, int(proc._handle))
        except Exception:
            pass

    def close(self) -> None:
        if self.handle is not None:
            try:
                _K32.CloseHandle(self.handle)
            except Exception:
                pass
            self.handle = None


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def run_limited(
    args: list[str],
    *,
    input_text: str | None = None,
    timeout: int | float | None = None,
    cwd: str | None = None,
    python_isolated: bool = False,
    limit_resources: bool = True,
) -> dict:
    """受控运行子进程，返回 {stdout, stderr, returncode, duration, timed_out}。"""
    timeout = timeout or settings.SANDBOX_TIMEOUT
    io_dir = Path(tempfile.mkdtemp(prefix="sbx_io_"))
    out_path, err_path, in_path = io_dir / "out.txt", io_dir / "err.txt", io_dir / "in.txt"
    cmd = list(args)
    if python_isolated:
        cmd = [cmd[0], "-I", "-B", "-X", "utf8", *cmd[1:]]
    creation = 0
    if sys.platform == "win32":
        creation = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

    def _preexec():
        os.setsid()
        try:
            import resource

            mem = settings.SANDBOX_MEMORY_MB * 1024 * 1024
            cpu = max(1, int(timeout))
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
            fsize = settings.SANDBOX_MAX_OUTPUT_BYTES * 8
            resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, fsize))
        except Exception:
            pass

    try:
        t0 = time.time()
        job = _WinJob(limit_resources=limit_resources)
        proc = None
        timed_out = False
        with _SEM:
            fin = fout = ferr = None
            try:
                if input_text is not None:
                    in_path.write_text(input_text, encoding="utf-8")
                    fin = open(in_path, "rb")
                    stdin_arg = fin
                else:
                    fin = None
                    stdin_arg = subprocess.DEVNULL
                fout = open(out_path, "wb")
                ferr = open(err_path, "wb")
                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdin=stdin_arg,
                        stdout=fout,
                        stderr=ferr,
                        cwd=cwd,
                        env=safe_env(),
                        creationflags=creation,
                        preexec_fn=_preexec if sys.platform != "win32" else None,
                    )
                    job.assign(proc)
                    try:
                        proc.wait(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        timed_out = True
                        kill_tree(proc)
                        try:
                            proc.wait(timeout=3)
                        except Exception:
                            pass
                finally:
                    for h in (fin, fout, ferr):
                        if h is not None:
                            try:
                                h.close()
                            except Exception:
                                pass
                duration = round(time.time() - t0, 3)
                stdout = _read_limited(out_path)
                stderr = _read_limited(err_path)
                if timed_out:
                    stderr = f"运行超时（超过 {timeout} 秒）" + (("\n" + stderr) if stderr.strip() else "")
                returncode = proc.returncode if (proc is not None and not timed_out) else -1
                return {"stdout": stdout, "stderr": stderr, "returncode": returncode,
                        "duration": duration, "timed_out": timed_out}
            finally:
                job.close()
    finally:
        shutil.rmtree(io_dir, ignore_errors=True)
