"""V1.15 安全回归测试：认证、Cookie/CSRF、令牌吊销与登录限流。"""
import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"


def test_register_rejects_weak_password():
    r = client.post("/api/v1/auth/register", json={"email": _email("weak"), "password": "123456"})
    assert r.status_code == 422, r.text


def test_register_rejects_bad_email():
    r = client.post("/api/v1/auth/register", json={"email": "not-an-email", "password": "abc12345"})
    assert r.status_code == 422, r.text


def test_login_sets_httponly_cookie_and_csrf():
    c = TestClient(app)
    email = _email("sec_cookie")
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    assert r.status_code == 200, r.text
    cookies = r.headers.get_list("set-cookie")
    joined = " ; ".join(cookies)
    assert "access_token=" in joined and "HttpOnly" in joined and "csrf_token=" in joined
    # Cookie 会话可直接访问 /me
    r = c.get("/api/v1/auth/me")
    assert r.status_code == 200, r.text
    assert r.json()["email"] == email


def test_logout_clears_cookie():
    c = TestClient(app)
    email = _email("sec_logout")
    c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    r = c.post("/api/v1/auth/logout")
    assert r.status_code == 200
    assert c.get("/api/v1/auth/me").status_code == 401


def test_csrf_rejects_missing_header():
    c = TestClient(app)
    email = _email("sec_csrf")
    c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    r = c.post("/api/v1/student/messages", json={"content": "你好"})
    assert r.status_code == 403, r.text
    csrf = c.cookies.get("csrf_token")
    r = c.post("/api/v1/student/messages", json={"content": "你好"}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text


def test_token_version_revokes_old_token():
    c = TestClient(app)
    email = _email("sec_ver")
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    old_token = r.json()["access_token"]
    csrf = c.cookies.get("csrf_token")
    r = c.post(
        "/api/v1/auth/change-password",
        json={"old_password": "abc12345", "new_password": "xyz98765"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r.status_code == 200, r.text
    # 旧令牌立即失效（使用不带新 Cookie 的独立客户端验证）
    r = TestClient(app).get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert r.status_code == 401, r.text


def test_login_lockout_returns_429():
    c = TestClient(app)
    email = _email("sec_lock")
    c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    for _ in range(5):
        r = c.post("/api/v1/auth/login", json={"email": email, "password": "wrong1234"})
        assert r.status_code == 401, r.text
    r = c.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    assert r.status_code == 429, r.text
