"""阶段三测试：意图识别、拓扑排序、SSE 答疑链路。"""

import io

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _student_token() -> str:
    email = "stage3_student@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    if r.status_code == 200:
        return r.json()["access_token"]
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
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
    return create_access_token(user.id, "admin", int(user.token_version or 0))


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
    # 回答溯源：meta 事件下发 citations 列表；上下文统计随 meta 下发
    assert "citations" in body
    assert '"context"' in body


# ---------- 单元测试：混合检索（向量 + 关键词覆盖加权重排） ----------

def test_hybrid_rank_candidates():
    from app.services.rag.retrieve import keyword_coverage, rank_candidates

    # 关键词覆盖率：查询词命中越多覆盖越高
    assert keyword_coverage("列表推导式", "Python 的列表推导式是一种简洁语法") > keyword_coverage("列表推导式", "循环语句用于重复执行")
    cands = [
        {"content": "循环语句用于重复执行代码块", "source": "a", "chunk_db_id": 1, "similarity": 0.9},
        {"content": "Python 的列表推导式是一种简洁创建列表的语法", "source": "b", "chunk_db_id": 2, "similarity": 0.8},
    ]
    ranked = rank_candidates("列表推导式", cands, top_k=2)
    # 关键词命中的切片在混合得分下排到第一
    assert ranked[0]["chunk_db_id"] == 2
    assert ranked[0]["score"] > ranked[1]["score"]


# ---------- 单元测试：多智能体上下文管理（V1.10） ----------

def test_context_builder_budget_and_trimming():
    from app.services.agents.context import MAX_CONTEXT_CHARS, build_context

    course_id = _python_course_id()
    mastery = {"1": 10, "2": 20, "3": 30, "4": 80}
    chunks = [{"content": "列表是 Python 的有序可变序列。" * 40, "source": "列表"}] * 3
    history = [{"q": "问题" + str(i) + "：" + "问" * 180, "a": "回答" * 90} for i in range(4)]

    # 预算内：问题/画像/片段/历史全部保留
    short_chunks = [{"content": "列表是 Python 的有序可变序列。" * 15, "source": "列表"}]
    sections, meta = build_context(
        question="什么是列表推导式",
        mastery=mastery,
        course_id=course_id,
        history=history[:2],
        chunks=short_chunks,
    )
    assert meta["chars_used"] <= MAX_CONTEXT_CHARS
    assert meta["truncated"] is False
    assert meta["weak_kps"] >= 1
    assert meta["chunks"] == 1
    assert meta["history_rounds"] == 2
    assert "【学生画像】" in sections["profile"] and "变量与数据类型" in sections["profile"]

    # 超预算：片段被截断、最旧历史被丢弃，当前问题与画像始终保留
    sections2, meta2 = build_context(
        question="什么是列表推导式",
        mastery=mastery,
        course_id=course_id,
        history=history,
        chunks=chunks * 4,
    )
    assert meta2["chars_used"] <= MAX_CONTEXT_CHARS
    assert meta2["truncated"] is True
    assert sections2["question"] == "什么是列表推导式"
    assert meta2["weak_kps"] >= 1 and "【学生画像】" in sections2["profile"]
    # 历史按优先级最低被先丢弃/减少（最多 4 轮，且总字数受控）
    assert meta2["history_rounds"] <= 4
