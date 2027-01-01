import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_register_login_me_and_error_paths():
    email = f"stage1_test_{uuid.uuid4().hex[:8]}@example.com"

    # 注册
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["email"] == email

    # 重复注册
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    assert r.status_code == 400, r.text

    # 登录成功
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]

    # 错误密码 401
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong"})
    assert r.status_code == 401, r.text

    # 带 token 访问 /me
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    assert r.json()["email"] == email

    # 无 token 且无 Cookie 访问 /me 401
    r = TestClient(app).get("/api/v1/auth/me")
    assert r.status_code == 401, r.text


def test_password_is_hashed():
    email = f"stage1_hash_{uuid.uuid4().hex[:8]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    from app.db.session import SessionLocal
    from app.models.user import User

    db = SessionLocal()
    user = db.query(User).filter(User.email == email).first()
    db.close()
    assert user is not None
    assert user.password_hash != "abc12345"
