import io
import json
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


def test_account_overview_structure_and_auth():
    c = TestClient(app)
    _register(c, "acct_overview")
    r = c.get("/api/v1/student/account/overview")
    assert r.status_code == 200, r.text
    data = r.json()
    for k in ("user", "stats", "badges", "recent", "security", "courses"):
        assert k in data
    assert len(data["badges"]) == 6
    assert all(b["earned"] is False for b in data["badges"])
    assert data["recent"] == []
    assert data["stats"]["passed_problems"] == 0
    assert data["stats"]["mastered_kps"] == 0
    # 未登录不可访问
    assert TestClient(app).get("/api/v1/student/account/overview").status_code == 401


def test_account_overview_reflects_learning_activity():
    from datetime import datetime

    from app.db.session import SessionLocal
    from app.models.answer import AnswerRecord
    from app.models.audit import AuditLog
    from app.models.course import Course, KnowledgePoint
    from app.models.enrollment import UserCourseEnrollment
    from app.models.log import QaLog
    from app.models.profile import LearningPath, PathNode, Profile
    from app.models.question import Question

    c = TestClient(app)
    email = _register(c, "acct_overview_data")
    uid = c.get("/api/v1/auth/me").json()["id"]
    db = SessionLocal()
    course = db.query(Course).first()
    kp = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id).first()
    q = db.query(Question).filter(Question.course_id == course.id).first()
    ids: dict[str, int] = {}
    try:
        db.add(Profile(user_id=uid, mastery_json=json.dumps({str(kp.id): 95})))
        db.add(UserCourseEnrollment(user_id=uid, course_id=course.id))
        path = LearningPath(user_id=uid, course_id=course.id)
        db.add(path)
        db.flush()
        node = PathNode(path_id=path.id, kp_id=kp.id, status="mastered", interval_days=1)
        db.add(node)
        ans = AnswerRecord(
            user_id=uid,
            question_id=q.id,
            course_id=course.id,
            kp_id=kp.id,
            question_type=q.type,
            source="node",
            is_correct=1,
        )
        db.add(ans)
        qa = QaLog(user_id=uid, question="什么是递归", answer="函数调用自身")
        db.add(qa)
        login_log = AuditLog(actor_id=uid, action="login_success", target_type="user", target_id=uid)
        pwd_log = AuditLog(actor_id=uid, action="auth_change_password", target_type="user", target_id=uid)
        db.add(login_log)
        db.add(pwd_log)
        db.commit()
        ids = {
            "answer_records": ans.id,
            "qa_logs": qa.id,
            "path_nodes": node.id,
            "learning_paths": path.id,
            "audit_logs_1": login_log.id,
            "audit_logs_2": pwd_log.id,
        }

        r = c.get("/api/v1/student/account/overview")
        assert r.status_code == 200, r.text
        data = r.json()
        stats = data["stats"]
        assert stats["streak_days"] >= 1
        assert stats["mastered_kps"] == 1
        assert stats["passed_problems"] == 1
        assert stats["qa_count"] == 1
        earned = {b["key"]: b["earned"] for b in data["badges"]}
        assert earned["first_problem"] is True
        assert earned["first_review"] is True
        assert earned["first_onboarding"] is False
        assert data["recent"], data["recent"]
        assert {item["type"] for item in data["recent"]} >= {"submission", "qa"}
        assert data["security"]["last_login_at"] is not None
        assert data["security"]["password_changed_at"] is not None
        assert any(co["id"] == course.id for co in data["courses"])
        assert data["user"]["email"] == email
    finally:
        from sqlalchemy import text

        db.rollback()
        for key, table in [
            ("answer_records", "answer_records"),
            ("qa_logs", "qa_logs"),
            ("path_nodes", "path_nodes"),
            ("learning_paths", "learning_paths"),
            ("audit_logs_1", "audit_logs"),
            ("audit_logs_2", "audit_logs"),
        ]:
            if ids.get(key):
                db.execute(text(f"DELETE FROM {table} WHERE id = :id"), {"id": ids[key]})
        db.execute(text("DELETE FROM user_course_enrollments WHERE user_id = :uid"), {"uid": uid})
        db.execute(text("DELETE FROM profiles WHERE user_id = :uid"), {"uid": uid})
        db.commit()
        db.close()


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
