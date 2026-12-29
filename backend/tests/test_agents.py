"""阶段三测试：意图识别、拓扑排序、SSE 答疑链路。"""

import io

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _student_token() -> str:
    email = "stage3_student@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "123456"})
    if r.status_code == 200:
        return r.json()["access_token"]
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "123456"})
    return r.json()["access_token"]


def _admin_token() -> str:
    from app.core.jwt import create_access_token
    from app.db.session import SessionLocal
    from app.models.user import User

    email = "stage3_admin@example.com"
    db = SessionLocal()
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(email=email, password_hash="x", role="admin", status=1)
        db.add(user)
        db.commit()
        db.refresh(user)
    db.close()
    return create_access_token(user.id, "admin")


def _python_course_id() -> int:
    from app.db.session import SessionLocal
    from app.models.course import Course

    db = SessionLocal()
    course = db.query(Course).filter(Course.code == "python").first()
    db.close()
    return course.id


def _ensure_kb(course_id: int) -> None:
    token = _admin_token()
    content = "Python 的列表推导式是一种简洁创建列表的语法，例如 [x*2 for x in range(10)]。循环语句用于重复执行代码块。" * 20
    client.post(
        "/api/v1/admin/kb/documents",
        headers={"Authorization": f"Bearer {token}"},
        data={"course_id": str(course_id), "title": "阶段三测试文档", "chapter": "列表与循环"},
        files={"file": ("t.md", io.BytesIO(content.encode("utf-8")), "text/markdown")},
    )


# ---------- 单元测试：意图识别 ----------

def test_router_intent():
    from app.services.agents.router import route

    assert route({"question": "什么是列表推导式"})["intent"] == "chat"
    assert route({"question": "我的学习路径是什么"})["intent"] == "path"
    assert route({"question": "def foo():\n    return 1\n"})["intent"] == "code"


# ---------- 单元测试：拓扑排序 ----------

def test_planner_topological():
    from app.services.agents.planner import topological_sort

    order = topological_sort([1, 2, 3, 4], [(1, 2), (2, 3), (1, 4)])
    assert order.index(1) < order.index(2) < order.index(3)
    assert order.index(1) < order.index(4)


# ---------- 集成测试：SSE 答疑 ----------

def test_chat_ask_stream():
    course_id = _python_course_id()
    _ensure_kb(course_id)
    token = _student_token()

    with client.stream(
        "POST",
        "/api/v1/chat/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "什么是列表推导式", "course_id": course_id},
    ) as resp:
        assert resp.status_code == 200, resp.read()
        body = "".join(resp.iter_text())

    assert "data:" in body
    assert "meta" in body
