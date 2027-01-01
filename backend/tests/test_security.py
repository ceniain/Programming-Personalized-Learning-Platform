"""V1.15 安全回归测试：认证、Cookie/CSRF、令牌吊销与登录限流。"""
import uuid

import pytest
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


def _bearer(prefix: str = "sec_user") -> dict:
    c = TestClient(app)
    email = _email(prefix)
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _admin_headers() -> dict:
    from app.core.jwt import create_access_token
    from app.db.session import SessionLocal
    from app.models.user import User

    db = SessionLocal()
    user = db.query(User).filter(User.role == "admin").first()
    db.close()
    return {"Authorization": f"Bearer {create_access_token(user.id, 'admin', user.token_version)}"}


def test_security_headers_on_response():
    r = TestClient(app).get("/health")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "default-src 'self'" in r.headers.get("Content-Security-Policy", "")


def test_cors_rejects_unknown_origin():
    r = TestClient(app).options(
        "/api/v1/auth/login",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert r.headers.get("access-control-allow-origin") != "*"
    assert r.headers.get("access-control-allow-origin") != "http://evil.example"


def test_body_size_limit_returns_413():
    r = TestClient(app).post("/api/v1/auth/login", content=b"x" * (1024 * 1024 + 10))
    assert r.status_code == 413, r.text


def test_input_length_limits():
    headers = _bearer("sec_len")
    r = TestClient(app).post("/api/v1/code/run", json={"language": "python", "code": "x" * 30001}, headers=headers)
    assert r.status_code == 422, r.text
    r = TestClient(app).post("/api/v1/chat/ask", json={"question": "问" * 2001}, headers=headers)
    assert r.status_code == 422, r.text


def test_upload_rejects_fake_pdf():
    headers = _admin_headers()
    c = TestClient(app)
    courses = c.get("/api/v1/admin/courses", headers=headers).json()
    course_id = courses[0]["id"] if courses else 1
    r = c.post(
        "/api/v1/admin/kb/documents",
        headers=headers,
        data={"course_id": str(course_id), "title": "fake"},
        files={"file": ("fake.pdf", b"not a pdf", "application/pdf")},
    )
    assert r.status_code == 400, r.text


def test_sandbox_env_hides_secrets(monkeypatch):
    from app.services.sandbox import executor

    monkeypatch.setenv("SECRET_KEY", "super-secret-value")
    r = executor.run_code("python", "import os; print(os.environ.get('SECRET_KEY', 'MISSING'))")
    assert "super-secret-value" not in r["stdout"]
    assert "MISSING" in r["stdout"]


def test_sandbox_timeout_kills_infinite_loop():
    from app.services.sandbox import executor

    r = executor.run_code("python", "while True:\n    pass", timeout=2)
    assert "超时" in r["stderr"]


def test_sandbox_output_truncated():
    from app.services.sandbox import executor

    r = executor.run_code("python", "print('a' * 200000)")
    assert "截断" in r["stdout"]
    assert len(r["stdout"]) < 70000


def test_detect_suspicious_code():
    from app.services.sandbox.audit_code import detect_suspicious_code

    flags = detect_suspicious_code("import socket\nimport os\nos.system('dir')\n")
    assert any("socket" in f for f in flags)
    assert any("os.system" in f for f in flags)


def test_unauthenticated_returns_401():
    c = TestClient(app)
    assert c.get("/api/v1/auth/me").status_code == 401
    assert c.get("/api/v1/student/courses").status_code == 401
    assert c.get("/api/v1/admin/users").status_code == 401


def test_student_cannot_access_admin():
    headers = _bearer("sec_stu")
    r = TestClient(app).get("/api/v1/admin/users", headers=headers)
    assert r.status_code == 403, r.text


def test_admin_reset_rejects_weak_password():
    headers = _admin_headers()
    c = TestClient(app)
    users = c.get("/api/v1/admin/users", headers=headers).json()
    target = next((u for u in users if u["role"] == "student"), None)
    assert target is not None
    r = c.post(f"/api/v1/admin/users/{target['id']}/reset-password", json={"password": "123456"}, headers=headers)
    assert r.status_code == 422, r.text


def test_admin_toggle_revokes_token_and_writes_audit():
    from app.db.session import SessionLocal
    from app.models.audit import AuditLog

    c = TestClient(app)
    email = _email("sec_toggle")
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    user_id = r.json()["user"]["id"]
    old_token = r.json()["access_token"]
    admin = _admin_headers()
    r = c.post(f"/api/v1/admin/users/{user_id}/toggle", headers=admin)
    assert r.status_code == 200, r.text
    # 被禁用后旧令牌失效
    r = TestClient(app).get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert r.status_code == 401, r.text
    # 审计日志写入
    db = SessionLocal()
    try:
        log = (
            db.query(AuditLog)
            .filter(AuditLog.action == "admin_toggle_user", AuditLog.target_id == user_id)
            .order_by(AuditLog.id.desc())
            .first()
        )
        assert log is not None
    finally:
        db.close()


def test_logout_revokes_token_server_side():
    c = TestClient(app)
    email = _email("sec_logout_revoke")
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert TestClient(app).get("/api/v1/auth/me", headers=headers).status_code == 200
    r = c.post("/api/v1/auth/logout", headers=headers)
    assert r.status_code == 200, r.text
    # 登出后旧令牌被服务端吊销，重放也无效
    assert TestClient(app).get("/api/v1/auth/me", headers=headers).status_code == 401


def test_code_run_blocks_suspicious_python():
    headers = _bearer("sec_block")
    r = TestClient(app).post(
        "/api/v1/code/run",
        json={"language": "python", "code": "import socket\nprint(1)"},
        headers=headers,
    )
    assert r.status_code == 400, r.text
    assert "阻止执行" in r.json().get("detail", "")


def test_python_guard_blocks_file_and_socket(tmp_path=None):
    from app.services.sandbox import executor

    r = executor.run_code("python", "print(open(r'd:/over2/backend/.env').read()[:20])")
    assert "沙箱拦截" in r.get("stderr", ""), r
    r = executor.run_code("python", "import socket\nprint(socket.gethostname())")
    assert "沙箱拦截" in r.get("stderr", ""), r


def test_answer_submit_input_bounds():
    headers = _bearer("sec_bound")
    c = TestClient(app)
    r = c.post("/api/v1/student/answer/submit", json={"question_id": 1, "language": "ruby"}, headers=headers)
    assert r.status_code == 422, r.text
    r = c.post(
        "/api/v1/student/answer/submit",
        json={"question_id": 1, "code": "a" * 30001, "source": "ide"},
        headers=headers,
    )
    assert r.status_code == 422, r.text


def test_admin_denied_action_writes_audit():
    from app.db.session import SessionLocal
    from app.models.audit import AuditLog

    email = _email("sec_deny")
    token = TestClient(app).post("/api/v1/auth/register", json={"email": email, "password": "abc12345"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    r = TestClient(app).post("/api/v1/admin/courses", json={"name": "x", "code": "x"}, headers=headers)
    assert r.status_code == 403, r.text
    db = SessionLocal()
    try:
        log = db.query(AuditLog).filter(AuditLog.action == "admin_action_denied").order_by(AuditLog.id.desc()).first()
        assert log is not None
        assert (log.detail or "").find("admin_course_create") >= 0
    finally:
        db.close()


def test_production_security_settings_enforced(monkeypatch):
    from app.core.config import settings, validate_security_settings

    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "COOKIE_SECURE", False)
    monkeypatch.setattr(settings, "ALLOW_BEARER_TOKEN", True)
    monkeypatch.setattr(settings, "EXPOSE_ACCESS_TOKEN", True)
    with pytest.raises(RuntimeError) as exc:
        validate_security_settings()
    assert "生产环境安全配置不完整" in str(exc.value)


def test_tutor_sets_kb_miss_flag_when_no_chunks(monkeypatch):
    from app.services.agents import tutor as tutor_mod

    monkeypatch.setattr(tutor_mod, "retrieve_chunks", lambda *a, **k: ([], 0.0))
    state = tutor_mod.tutor({"question": "课程外的量子力学问题", "course_id": 1, "mastery": {}, "history": []})
    assert state["kb_miss"] is True
    assert state["retrieved_chunks"] == []
    assert "未检索到" in state["draft_answer"]


def test_kb_miss_feedback_flow():
    headers = _bearer("sec_kbfb")
    c = TestClient(app)
    content = "【知识库缺失反馈】\n原问题：什么是红黑树？\n补充说明：希望补充平衡树章节"
    r = c.post(
        "/api/v1/student/messages",
        json={"kind": "kb_miss", "content": content},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["kind"] == "kb_miss" and data["question_id"] is None
    admin = _admin_headers()
    r = c.get("/api/v1/admin/messages", headers=admin)
    assert r.status_code == 200, r.text
    row = next((m for m in r.json() if m["id"] == data["id"]), None)
    assert row is not None and row["kind"] == "kb_miss"
    # 非法留言类型被拒绝
    r = c.post("/api/v1/student/messages", json={"kind": "hack", "content": "x"}, headers=headers)
    assert r.status_code == 422, r.text


def test_log_secret_filter_keeps_numeric_args_formattable():
    import logging

    from app.core.logging_guard import SecretFilter

    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s" %d',
        ("127.0.0.1", 'GET /api?token=abc123', 200),
        None,
    )
    assert SecretFilter().filter(record) is True
    text = record.getMessage()
    assert "200" in text and "abc123" not in text and "token=***" in text


def test_code_run_rate_limit(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "CODE_RUN_PER_MINUTE", 1)
    headers = _bearer("sec_rate")
    c = TestClient(app)
    r1 = c.post("/api/v1/code/run", json={"language": "python", "code": "print(1)"}, headers=headers)
    assert r1.status_code == 200, r1.text
    r2 = c.post("/api/v1/code/run", json={"language": "python", "code": "print(1)"}, headers=headers)
    assert r2.status_code == 429, r2.text
