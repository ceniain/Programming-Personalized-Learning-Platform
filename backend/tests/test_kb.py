"""阶段二测试：切片器、文档解析、知识图谱初始化、文档上传与检索。"""

import io

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.rag.chunker import chunk_text
from app.services.rag.parser import parse_document

client = TestClient(app)


def _admin_token() -> str:
    email = "stage2_admin@example.com"
    # 注册（role=student），再用脚本直接提权为 admin
    from app.db.session import SessionLocal
    from app.models.user import User

    db = SessionLocal()
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(email=email, password_hash="x", role="admin", status=1)
        db.add(user)
        db.commit()
        db.refresh(user)
    elif user.role != "admin":
        user.role = "admin"
        db.commit()
    db.close()

    from app.core.jwt import create_access_token

    return create_access_token(user.id, "admin", int(user.token_version or 0))


# ---------- 单元测试：切片 ----------

def test_chunker_basic():
    text = "这是一段测试文本。" * 200  # 约 1800 字
    chunks = chunk_text(text, chunk_size=500, overlap=50)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)


def test_chunker_empty():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


# ---------- 单元测试：解析 ----------

def test_parser_txt(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hello world\n第二行", encoding="utf-8")
    text = parse_document(str(f))
    assert "hello world" in text


# ---------- 集成测试：知识图谱初始化 ----------

def test_graph_initialized():
    from app.db.session import SessionLocal
    from app.models.course import Course, KnowledgePoint, KnowledgeRelation

    db = SessionLocal()
    courses = db.query(Course).all()
    db.close()
    assert len(courses) >= 4


# ---------- 集成测试：上传文档 + 检索 ----------

def test_upload_and_retrieve():
    from app.db.session import SessionLocal
    from app.models.course import Course

    db = SessionLocal()
    course = db.query(Course).filter(Course.code == "python").first()
    db.close()
    assert course is not None

    token = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}

    content = "Python 的列表推导式是一种简洁的创建列表的语法，例如 [x*2 for x in range(10)]。" * 30
    r = client.post(
        "/api/v1/admin/kb/documents",
        headers=headers,
        data={"course_id": str(course.id), "title": "测试文档", "chapter": "列表"},
        files={"file": ("test.md", io.BytesIO(content.encode("utf-8")), "text/markdown")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "success", r.text
    doc_id = r.json()["id"]

    # 检索测试
    r = client.post(
        "/api/v1/admin/kb/test-retrieval",
        headers=headers,
        json={"query": "什么是列表推导式", "course_id": course.id, "top_k": 3},
    )
    assert r.status_code == 200, r.text
    assert len(r.json()["results"]) > 0
