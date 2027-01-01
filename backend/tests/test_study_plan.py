"""V1.12 对话式学习计划：约束解析、排程预算、导入覆盖路径（保留 SM-2）、越权校验。"""

from datetime import date

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _student_token(email: str) -> str:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    if r.status_code == 200:
        return r.json()["access_token"]
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    return r.json()["access_token"]


def _course_id(code: str) -> int:
    from app.db.session import SessionLocal
    from app.models.course import Course

    db = SessionLocal()
    c = db.query(Course).filter(Course.code == code).first()
    cid = c.id
    db.close()
    return cid


def test_constraints_and_plan_budget():
    from app.services.agents.study_plan import build_temp_plan, extract_constraints

    cid = _course_id("c")
    cons = extract_constraints("我下周要考数组和链表，每天 1 小时，帮我排计划", cid)
    assert cons["days"] == 7
    assert cons["daily_minutes"] == 60
    assert cons["source"] == "rule"
    assert cons["target_kp_ids"], "应匹配到 C 课程「数组」知识点"

    plan = build_temp_plan(cid, {}, cons["target_kp_ids"], cons["days"], cons["daily_minutes"])
    assert plan["days"] == 7 and plan["daily_minutes"] == 60
    assert "数组" in plan["title"]
    items = plan["items"]
    assert any(it["kp_name"] == "数组" for it in items)
    # 每天总时长不超过预算，且 7 天都有安排
    per_day: dict[int, int] = {}
    for it in items:
        per_day[it["day"]] = per_day.get(it["day"], 0) + it["minutes"]
    assert set(per_day.keys()) == {1, 2, 3, 4, 5, 6, 7}
    assert all(v <= 60 for v in per_day.values())


def test_import_temp_plan_covers_path_and_keeps_sm2():
    from app.db.session import SessionLocal
    from app.models.course import KnowledgePoint
    from app.models.profile import LearningPath, PathNode
    from app.models.temp_plan import TempPlan
    from app.models.user import User
    from app.services.agents.study_plan import build_temp_plan, extract_constraints, save_temp_plan

    cid = _course_id("c")
    email = "v112_plan_student@example.com"
    token = _student_token(email)
    headers = {"Authorization": f"Bearer {token}"}

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == cid).order_by(KnowledgePoint.id).all()
        kp_ids = [k.id for k in kps]
        array_kp = next(k for k in kps if k.name == "数组")
        array_kp_id = array_kp.id

        # 预置旧路径：数组节点带 SM-2 数据，验证导入后保留
        path = db.query(LearningPath).filter(LearningPath.user_id == user.id, LearningPath.course_id == cid).first()
        if path is None:
            path = LearningPath(user_id=user.id, course_id=cid)
            db.add(path)
            db.flush()
        db.query(PathNode).filter(PathNode.path_id == path.id).delete()
        db.add(
            PathNode(
                path_id=path.id, kp_id=array_kp.id, status="learning", sort=0,
                ease_factor=2.1, interval_days=5, next_review_at=date(2027, 1, 5),
            )
        )
        db.commit()

        cons = extract_constraints("我下周要考数组和链表，每天 1 小时，帮我排计划", cid)
        plan = build_temp_plan(cid, {}, cons["target_kp_ids"], cons["days"], cons["daily_minutes"])
        tp = save_temp_plan(db, user.id, cid, plan)
        plan_id = tp.id
        plan_kp_order = []
        for it in plan["items"]:
            if it["kp_id"] and it["kp_id"] not in plan_kp_order:
                plan_kp_order.append(it["kp_id"])
        # 另一学生用于越权测试
        other_token = _student_token("v112_plan_other@example.com")
    finally:
        db.close()

    # 越权导入 → 403
    r_forbid = client.post(f"/api/v1/student/temp-plans/{plan_id}/import", headers={"Authorization": f"Bearer {other_token}"})
    assert r_forbid.status_code == 403

    # 本人导入 → 200
    r = client.post(f"/api/v1/student/temp-plans/{plan_id}/import", headers=headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True
    assert d["imported_kps"] == plan_kp_order
    assert d["order"][: len(plan_kp_order)] == plan_kp_order
    assert set(d["order"]) == set(kp_ids)

    db = SessionLocal()
    try:
        nodes = db.query(PathNode).filter(PathNode.path_id == d["path_id"]).order_by(PathNode.sort).all()
        assert [n.kp_id for n in nodes] == d["order"]
        arr_node = next(n for n in nodes if n.kp_id == array_kp_id)
        assert arr_node.ease_factor == 2.1 and arr_node.interval_days == 5
        assert arr_node.next_review_at == date(2027, 1, 5)
        tp = db.get(TempPlan, plan_id)
        assert tp.status == "imported"
    finally:
        db.close()
