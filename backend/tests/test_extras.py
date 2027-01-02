import uuid
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app


def _email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"


def _register(c: TestClient, prefix: str, password: str = "abc12345") -> int:
    r = c.post("/api/v1/auth/register", json={"email": _email(prefix), "password": password})
    assert r.status_code == 200, r.text
    return r.json()["user"]["id"]


def _csrf(c: TestClient) -> dict:
    return {"X-CSRF-Token": c.cookies.get("csrf_token") or ""}


def test_preferences_and_goal_progress():
    c = TestClient(app)
    uid = _register(c, "pref")
    r = c.get("/api/v1/student/preferences")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["daily_target"] == 5 and data["weekly_target"] == 5
    assert data["ai_style"] == "detailed" and data["show_decorations"] is True
    assert data["progress"]["daily_done"] == 0

    no_csrf = c.put("/api/v1/student/preferences", json={"daily_target": 8})
    assert no_csrf.status_code == 403, no_csrf.text
    r = c.put(
        "/api/v1/student/preferences",
        json={"daily_target": 8, "weekly_target": 6, "ai_style": "concise", "show_decorations": False},
        headers=_csrf(c),
    )
    assert r.status_code == 200, r.text
    assert r.json()["daily_target"] == 8 and r.json()["weekly_target"] == 6
    assert r.json()["ai_style"] == "concise" and r.json()["show_decorations"] is False

    bad1 = c.put("/api/v1/student/preferences", json={"daily_target": 0}, headers=_csrf(c))
    bad2 = c.put("/api/v1/student/preferences", json={"weekly_target": 8}, headers=_csrf(c))
    bad3 = c.put("/api/v1/student/preferences", json={"ai_style": "unknown"}, headers=_csrf(c))
    assert bad1.status_code == 422 and bad2.status_code == 422 and bad3.status_code == 422

    from app.db.session import SessionLocal
    from app.models.answer import AnswerRecord
    from app.models.course import Course
    from app.models.log import CodeRun
    from app.models.question import Question

    db = SessionLocal()
    course = db.query(Course).first()
    q = db.query(Question).filter(Question.course_id == course.id).first()
    ans = AnswerRecord(
        user_id=uid,
        question_id=q.id,
        course_id=course.id,
        kp_id=q.kp_id,
        question_type=q.type,
        source="node",
        is_correct=1,
        created_at=datetime.now(),
    )
    run = CodeRun(user_id=uid, language="python", code="print(1)", passed=None, created_at=datetime.now())
    db.add(ans)
    db.add(run)
    db.commit()
    try:
        r = c.get("/api/v1/student/preferences")
        prog = r.json()["progress"]
        assert prog["daily_done"] == 1, prog
        assert prog["weekly_done"] >= 1, prog
        assert prog["daily_target"] == 8 and prog["weekly_target"] == 6
    finally:
        from sqlalchemy import text

        db.execute(text("DELETE FROM answer_records WHERE id = :id"), {"id": ans.id})
        db.execute(text("DELETE FROM code_runs WHERE id = :id"), {"id": run.id})
        db.commit()
        db.close()

    from app.services.preferences import style_instruction

    assert "简洁" in style_instruction("concise")
    assert "详细" in style_instruction("detailed")
    assert "鼓励" in style_instruction("encouraging")


def test_favorites_question_and_knowledge():
    from app.db.session import SessionLocal
    from app.models.course import KnowledgePoint
    from app.models.question import Question

    c1, c2 = TestClient(app), TestClient(app)
    uid1 = _register(c1, "fav")
    _register(c2, "fav_other")
    db = SessionLocal()
    q = db.query(Question).filter(Question.type == "code").first()
    kp = db.query(KnowledgePoint).first()
    db.close()

    assert c1.get("/api/v1/student/favorites").json() == []
    no_csrf = c1.post("/api/v1/student/favorites", json={"target_type": "question", "target_id": q.id})
    assert no_csrf.status_code == 403, no_csrf.text
    r = c1.post("/api/v1/student/favorites", json={"target_type": "question", "target_id": q.id}, headers=_csrf(c1))
    assert r.status_code == 200 and r.json()["favorited"] is True, r.text
    # 重复收藏幂等，不产生重复记录
    r2 = c1.post("/api/v1/student/favorites", json={"target_type": "question", "target_id": q.id}, headers=_csrf(c1))
    assert r2.status_code == 200 and r2.json()["id"] == r.json()["id"]
    r3 = c1.post("/api/v1/student/favorites", json={"target_type": "knowledge", "target_id": kp.id}, headers=_csrf(c1))
    assert r3.status_code == 200, r3.text

    bad_type = c1.post("/api/v1/student/favorites", json={"target_type": "bad", "target_id": 1}, headers=_csrf(c1))
    missing = c1.post("/api/v1/student/favorites", json={"target_type": "question", "target_id": 99999999}, headers=_csrf(c1))
    assert bad_type.status_code == 422 and missing.status_code == 404

    items = c1.get("/api/v1/student/favorites").json()
    assert len(items) == 2
    by_type = {it["target_type"]: it for it in items}
    assert by_type["question"]["target_id"] == q.id and "/student/" in by_type["question"]["link"]
    assert by_type["knowledge"]["target_id"] == kp.id and by_type["knowledge"]["title"] == kp.name
    # 题单与知识点详情回传收藏状态
    problems = c1.get("/api/v1/student/problems").json()
    assert any(p["id"] == q.id and p["favorited"] is True for p in problems)
    kd = c1.get(f"/api/v1/student/knowledge/{kp.id}").json()
    assert kd["favorited"] is True
    # 其他用户看不到、也不能删除别人的收藏
    assert c2.get("/api/v1/student/favorites").json() == []
    del_other = c2.delete(f"/api/v1/student/favorites/question/{q.id}", headers=_csrf(c2))
    assert del_other.status_code == 200
    assert len(c1.get("/api/v1/student/favorites").json()) == 2

    d1 = c1.delete(f"/api/v1/student/favorites/question/{q.id}", headers=_csrf(c1))
    d2 = c1.delete(f"/api/v1/student/favorites/knowledge/{kp.id}", headers=_csrf(c1))
    assert d1.status_code == 200 and d2.status_code == 200
    assert c1.get("/api/v1/student/favorites").json() == []
    assert c1.get(f"/api/v1/student/knowledge/{kp.id}").json()["favorited"] is False
    _ = uid1


def test_mistake_book_wrong_and_due():
    from app.db.session import SessionLocal
    from app.models.answer import AnswerRecord
    from app.models.course import Course, KnowledgePoint
    from app.models.profile import LearningPath, PathNode
    from app.models.question import Question

    c = TestClient(app)
    uid = _register(c, "mistake")
    db = SessionLocal()
    course = db.query(Course).first()
    kp = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id).first()
    qs = db.query(Question).filter(Question.course_id == course.id).limit(2).all()
    assert len(qs) >= 2
    q1, q2 = qs[0], qs[1]
    path = LearningPath(user_id=uid, course_id=course.id)
    db.add(path)
    db.flush()
    node = PathNode(
        path_id=path.id,
        kp_id=kp.id,
        status="review",
        next_review_at=date.today() - timedelta(days=1),
        interval_days=3,
    )
    db.add(node)
    w1 = AnswerRecord(
        user_id=uid, question_id=q1.id, course_id=course.id, kp_id=kp.id,
        question_type=q1.type, source="node", is_correct=0, created_at=datetime.now(),
    )
    w2 = AnswerRecord(
        user_id=uid, question_id=q2.id, course_id=course.id, kp_id=kp.id,
        question_type=q2.type, source="node", is_correct=0, created_at=datetime.now(),
    )
    p2 = AnswerRecord(
        user_id=uid, question_id=q2.id, course_id=course.id, kp_id=kp.id,
        question_type=q2.type, source="node", is_correct=1, created_at=datetime.now(),
    )
    db.add_all([w1, w2, p2])
    db.commit()
    try:
        r = c.get("/api/v1/student/mistake-book")
        assert r.status_code == 200, r.text
        data = r.json()
        wrong_ids = [x["question_id"] for x in data["wrong_questions"]]
        assert q1.id in wrong_ids and q2.id not in wrong_ids
        assert all(x["link"] for x in data["wrong_questions"])
        assert data["wrong_count"] == len(data["wrong_questions"])
        assert any(x["node_id"] == node.id for x in data["due_reviews"])
        assert data["due_count"] == len(data["due_reviews"])
        assert all(x["link"].startswith("/student/learn/") for x in data["due_reviews"])
    finally:
        from sqlalchemy import text

        for rid in (w1.id, w2.id, p2.id):
            db.execute(text("DELETE FROM answer_records WHERE id = :id"), {"id": rid})
        db.execute(text("DELETE FROM path_nodes WHERE id = :id"), {"id": node.id})
        db.execute(text("DELETE FROM learning_paths WHERE id = :id"), {"id": path.id})
        db.commit()
        db.close()


def test_notes_crud_and_isolation():
    from app.db.session import SessionLocal
    from app.models.course import KnowledgePoint

    c1, c2 = TestClient(app), TestClient(app)
    uid1 = _register(c1, "note")
    _register(c2, "note_other")
    db = SessionLocal()
    kp = db.query(KnowledgePoint).first()
    db.close()

    assert c1.get("/api/v1/student/notes").json() == []
    r = c1.get(f"/api/v1/student/notes/{kp.id}")
    assert r.status_code == 200 and r.json()["content"] == ""
    no_csrf = c1.put(f"/api/v1/student/notes/{kp.id}", json={"content": "无 CSRF"})
    assert no_csrf.status_code == 403
    r = c1.put(f"/api/v1/student/notes/{kp.id}", json={"content": "  我的第一条笔记：先理解递归出口  "}, headers=_csrf(c1))
    assert r.status_code == 200, r.text
    assert r.json()["content"] == "我的第一条笔记：先理解递归出口" and r.json()["updated_at"]
    r = c1.put(f"/api/v1/student/notes/{kp.id}", json={"content": "更新后的笔记"}, headers=_csrf(c1))
    assert r.status_code == 200 and r.json()["content"] == "更新后的笔记"
    notes = c1.get("/api/v1/student/notes").json()
    assert len(notes) == 1 and notes[0]["kp_id"] == kp.id and notes[0]["kp_name"] == kp.name
    # 其他用户不可见
    assert c2.get(f"/api/v1/student/notes/{kp.id}").json()["content"] == ""
    assert c2.get("/api/v1/student/notes").json() == []
    # 超长与非法知识点
    too_long = c1.put(f"/api/v1/student/notes/{kp.id}", json={"content": "a" * 5001}, headers=_csrf(c1))
    assert too_long.status_code == 422
    assert c1.get("/api/v1/student/notes/99999999").status_code == 404
    # 空内容等同删除
    empty = c1.put(f"/api/v1/student/notes/{kp.id}", json={"content": "   "}, headers=_csrf(c1))
    assert empty.status_code == 200 and empty.json()["content"] == ""
    assert c1.get("/api/v1/student/notes").json() == []
    # 再次写入并显式删除
    c1.put(f"/api/v1/student/notes/{kp.id}", json={"content": "待删除"}, headers=_csrf(c1))
    d = c1.delete(f"/api/v1/student/notes/{kp.id}", headers=_csrf(c1))
    assert d.status_code == 200 and d.json()["ok"] is True
    assert c1.get("/api/v1/student/notes").json() == []
    _ = uid1
