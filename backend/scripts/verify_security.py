"""V1.15 安全验收脚本：对运行中的后端逐项校验安全能力（不含破坏性操作）。

用法：cd backend; python scripts/verify_security.py
"""
import sys
import uuid

import httpx

BASE = "http://127.0.0.1:8000"


def main() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))

    client = httpx.Client(base_url=BASE, timeout=20)

    # 1. 健康检查与安全响应头
    r = client.get("/health")
    headers = r.headers
    check(
        "安全响应头（CSP / nosniff / DENY / Referrer-Policy）",
        r.status_code == 200
        and "default-src 'self'" in headers.get("content-security-policy", "")
        and headers.get("x-content-type-options") == "nosniff"
        and headers.get("x-frame-options") == "DENY"
        and headers.get("referrer-policy") == "strict-origin-when-cross-origin",
    )

    # 2. 未登录 401
    c = httpx.Client(base_url=BASE + "/api/v1", timeout=20)
    check("未登录访问 /auth/me 返回 401", c.get("/auth/me").status_code == 401)

    # 3. 非法邮箱与弱密码注册被拒
    r = c.post("/auth/register", json={"email": "bad-email", "password": "abc12345"})
    check("非法邮箱注册被拒", r.status_code == 422, f"status={r.status_code}")
    r = c.post("/auth/register", json={"email": f"weak_{uuid.uuid4().hex[:8]}@example.com", "password": "123456"})
    check("弱密码注册被拒", r.status_code == 422, f"status={r.status_code}")

    # 4. 演示账号登录：HttpOnly Cookie + CSRF Cookie
    r = c.post("/auth/login", json={"email": "demo@example.com", "password": "Demo12345"})
    set_cookie = " ; ".join(r.headers.get_list("set-cookie")).lower()
    check(
        "登录写入 HttpOnly access_token 与 csrf_token",
        r.status_code == 200 and "httponly" in set_cookie and "csrf_token=" in set_cookie,
        f"status={r.status_code}",
    )

    # 5. Cookie 会话恢复
    r = c.get("/auth/me")
    check("Cookie 会话访问 /auth/me 成功", r.status_code == 200 and r.json().get("email") == "demo@example.com")

    # 6. 缺 CSRF 头的非安全请求被拒（用改密接口探测，缺头不会产生副作用）
    r = c.post("/auth/change-password", json={"old_password": "x", "new_password": "abc12345"})
    check("缺失 CSRF 头的 POST 返回 403", r.status_code == 403, f"status={r.status_code}")

    # 7. 带合法 CSRF 头可正常完成登出，且旧 Cookie 重放失效（服务端吊销）
    csrf = c.cookies.get("csrf_token") or ""
    old_cookies = dict(c.cookies)
    r = c.post("/auth/logout", headers={"X-CSRF-Token": csrf})
    replay = httpx.Client(base_url=BASE + "/api/v1", cookies=old_cookies, timeout=20)
    check("携带 CSRF 头登出成功且旧令牌被吊销", r.status_code == 200 and replay.get("/auth/me").status_code == 401)

    # 8. 沙箱环境变量隔离（本地导入校验，不依赖服务）
    try:
        sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
        import os

        os.environ["SECRET_KEY"] = os.environ.get("SECRET_KEY", "verify-secret-value")
        from app.services.sandbox import executor

        rr = executor.run_code("python", "import os; print(os.environ.get('SECRET_KEY', 'MISSING'))")
        check("沙箱内读不到 SECRET_KEY", "MISSING" in rr["stdout"], rr["stdout"].strip()[:60])
        rr = executor.run_code("python", "print(open(r'd:/over2/backend/.env').read()[:10])")
        check("沙箱阻断越界文件读取", "沙箱拦截" in rr["stderr"], rr["stderr"].strip()[:60])
        rr = executor.run_code("python", "import socket; print(1)")
        check("沙箱阻断危险模块导入", "沙箱拦截" in rr["stderr"], rr["stderr"].strip()[:60])
    except Exception as e:  # pragma: no cover
        check("沙箱内读不到 SECRET_KEY", False, str(e)[:100])

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n共 {len(results)} 项，通过 {passed} 项")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
