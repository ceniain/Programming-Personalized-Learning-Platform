"""Python 沙箱运行引导：安装审计钩子，阻断危险模块导入、网络/进程调用与越界文件访问。

由 executor 以 `python -I -B -X utf8 python_guard.py <target.py> [args...]` 方式启动，
再通过 runpy 执行目标脚本，保证学生代码在同一解释器进程内受审计事件约束。
"""
import os
import runpy
import sys

BLOCKED_MODULES = {
    "socket",
    "subprocess",
    "urllib",
    "http",
    "ftplib",
    "requests",
    "ctypes",
    "multiprocessing",
    "shutil",
}
BLOCKED_EVENTS = {
    "subprocess.Popen",
    "os.system",
    "os.popen",
    "os.exec",
    "os.spawn",
    "os.posix_spawn",
    "os.fork",
    "os.forkpty",
    "socket.__new__",
    "socket.connect",
    "socket.bind",
    "socket.getaddrinfo",
    "webbrowser.open",
}
PATH_EVENT_ARGS = {
    "open": 1,
    "os.remove": 1,
    "os.listdir": 1,
    "os.scandir": 1,
    "os.chmod": 1,
    "os.truncate": 1,
    "os.rename": 2,
    "os.replace": 2,
}


def _deny(message: str) -> None:
    sys.stderr.write(f"[沙箱拦截] {message}\n")
    raise PermissionError(message)


def _within(path: str, roots: list[str]) -> bool:
    return any(path == r or path.startswith(r + os.sep) for r in roots)


def main() -> None:
    if len(sys.argv) < 2:
        sys.stderr.write("python_guard 缺少目标脚本\n")
        raise SystemExit(2)
    target = os.path.abspath(sys.argv[1])
    extra = sys.argv[2:]
    workdir = os.path.realpath(os.getcwd())
    allowed_roots = [workdir, os.path.realpath(sys.prefix), os.path.realpath(sys.base_prefix)]
    for env_key in ("TEMP", "TMP"):
        value = os.environ.get(env_key)
        if value:
            allowed_roots.append(os.path.realpath(value))
    # 去重并规范
    allowed_roots = sorted(set(allowed_roots))
    blocked_modules = BLOCKED_MODULES
    blocked_events = BLOCKED_EVENTS
    path_event_args = PATH_EVENT_ARGS

    def audit_hook(event: str, args: tuple) -> None:
        if event in blocked_events or event.startswith(("os.exec", "os.spawn", "os.posix_spawn")):
            _deny(f"禁止的系统或网络调用：{event}")
        if event == "import" and args:
            name = str(args[0])
            if name.split(".")[0] in blocked_modules:
                _deny(f"禁止导入模块：{name}")
        argc = path_event_args.get(event)
        if argc and args:
            for raw in args[:argc]:
                if not isinstance(raw, (str, bytes, os.PathLike)):
                    continue
                try:
                    resolved = os.path.realpath(os.fsdecode(raw))
                except Exception:
                    continue
                if not _within(resolved, allowed_roots):
                    _deny(f"禁止访问工作目录之外的文件：{resolved}")

    sys.addaudithook(audit_hook)
    sys.argv = [target, *extra]
    runpy.run_path(target, run_name="__main__")


if __name__ == "__main__":
    main()
