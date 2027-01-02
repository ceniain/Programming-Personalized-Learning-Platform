import io
import uuid

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

client = TestClient(app)


def _email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"


def _register(c: TestClient, prefix: str, password: str = "abc12345") -> str:
    email = _email(prefix)
    r = c.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return email


def _csrf(c: TestClient) -> dict:
    return {"X-CSRF-Token": c.cookies.get("csrf_token") or ""}


def test_me_returns_profile_fields():
    c = TestClient(app)
    _register(c, "acct_me")
    r = c.get("/api/v1/auth/me")
    assert r.status_code == 200, r.text
    data = r.json()
    assert "avatar_url" in data and "bio" in data and "created_at" in data


def test_update_profile_and_validation():
    c = TestClient(app)
    _register(c, "acct_profile")
    h = _csrf(c)
    r = c.patch(
        "/api/v1/auth/profile",
        json={"nickname": "明明", "bio": "今天也要变好一点"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["nickname"] == "明明" and data["bio"] == "今天也要变好一点"
    bad = c.patch("/api/v1/auth/profile", json={"nickname": "a"}, headers=h)
    assert bad.status_code == 422, bad.text
    no_csrf = c.patch("/api/v1/auth/profile", json={"nickname": "新名字"})
    assert no_csrf.status_code == 403, no_csrf.text


def test_avatar_preset_upload_read_and_reset():
    c = TestClient(app)
    _register(c, "acct_avatar")
    h = _csrf(c)
    r = c.put("/api/v1/auth/avatar/preset", json={"preset_id": "mint-1"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["avatar_url"] == "preset:mint-1"
    bad = c.put("/api/v1/auth/avatar/preset", json={"preset_id": "../etc"}, headers=h)
    assert bad.status_code == 422, bad.text

    fake = c.post(
        "/api/v1/auth/avatar",
        headers=h,
        files={"file": ("a.png", b"not an image", "image/png")},
    )
    assert fake.status_code == 400, fake.text

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (213, 234, 227)).save(buf, "PNG")
    ok = c.post(
        "/api/v1/auth/avatar",
        headers=h,
        files={"file": ("ok.png", buf.getvalue(), "image/png")},
    )
    assert ok.status_code == 200, ok.text
    url = ok.json()["avatar_url"]
    assert url.startswith("file:")
    img = c.get("/api/v1/auth/avatar/me")
    assert img.status_code == 200 and img.headers["content-type"].startswith("image/png")
    # 未登录不能读取头像
    assert TestClient(app).get("/api/v1/auth/avatar/me").status_code == 401

    r = c.delete("/api/v1/auth/avatar", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["avatar_url"] is None
    assert c.get("/api/v1/auth/avatar/me").status_code == 404


def test_logout_others_keeps_current_session():
    c1, c2 = TestClient(app), TestClient(app)
    email = _email("acct_others")
    pw = "abc12345"
    c1.post("/api/v1/auth/register", json={"email": email, "password": pw})
    c2.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert c2.get("/api/v1/auth/me").status_code == 200
    r = c1.post("/api/v1/auth/logout-others", headers=_csrf(c1))
    assert r.status_code == 200, r.text
    assert c1.get("/api/v1/auth/me").status_code == 200
    assert c2.get("/api/v1/auth/me").status_code == 401
