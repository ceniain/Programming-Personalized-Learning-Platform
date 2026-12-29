"""阶段五测试：方向选择、入学测评、路径生成、知识图谱、作答与 BKT 画像。"""

import json

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _student_token(email="stage5_student@example.com") -> str:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "123456"})
    if r.status_code == 200:
        return r.json()["access_token"]
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "123456"})
    return r.json()["access_token"]


def _course_id(code="python"):
    from app.db.session import SessionLocal
    from app.models.course import Course

    db = SessionLocal()
    course = db.query(Course).filter(Course.code == code).first()
    if course is None:
        course = Course(name="Python 程序设计", code=code, language="python", description="测试课程")
        db.add(course)
        db.commit()
        db.refresh(course)
    cid = course.id
    db.close()
    return cid


def _ensure_kps(course_id):
    """返回该课程知识点列表；若为空则造 3 个知识点 + 2 条前置边，保证路径/图谱可生成。"""
    from app.db.session import SessionLocal
    from app.models.course import KnowledgePoint, KnowledgeRelation

    db = SessionLocal()
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
    if not kps:
        names = ["变量与类型", "条件与循环", "函数与模块"]
        for name in names:
            db.add(KnowledgePoint(course_id=course_id, name=name, difficulty=1, summary=f"{name}知识点"))
        db.commit()
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
        db.add(KnowledgeRelation(from_kp_id=kps[0].id, to_kp_id=kps[1].id, relation_type="prereq"))
        db.add(KnowledgeRelation(from_kp_id=kps[1].id, to_kp_id=kps[2].id, relation_type="prereq"))
        db.commit()
    result = [(k.id, k.name) for k in kps]
    db.close()
    return result


def _seed_quiz(course_id, n=12):
    from app.db.session import SessionLocal
    from app.models.question import Question

    db = SessionLocal()
    existing = db.query(Question).filter(Question.course_id == course_id, Question.type == "quiz").count()
    if existing == 0:
        for i in range(n):
            db.add(
                Question(
                    course_id=course_id,
                    type="quiz",
                    stem=f"入学测评第 {i + 1} 题",
                    options_json=json.dumps(["选项A", "选项B", "选项C", "选项D"]),
                    answer="A",
                    difficulty=1,
                )
            )
        db.commit()
    db.close()


def _seed_concept(course_id, kp_id):
    from app.db.session import SessionLocal
    from app.models.question import Question

    db = SessionLocal()
    existing = db.query(Question).filter(Question.kp_id == kp_id, Question.type == "concept").count()
    if existing == 0:
        db.add(
            Question(
                course_id=course_id,
                kp_id=kp_id,
                type="concept",
                stem="下列哪个是 Python 中定义变量的正确方式？",
                options_json=json.dumps(["x = 1", "int x = 1", "var x = 1", "let x = 1"]),
                answer="A",
                difficulty=1,
                explanation="Python 变量直接赋值即可，无需声明类型。",
            )
        )
        db.commit()
    db.close()


def _seed_code(course_id, kp_id):
    from app.db.session import SessionLocal
    from app.models.question import Question

    db = SessionLocal()
    existing = db.query(Question).filter(Question.kp_id == kp_id, Question.type == "code").count()
    if existing == 0:
        db.add(
            Question(
                course_id=course_id,
                kp_id=kp_id,
                type="code",
                stem="读取一个整数，输出它的两倍。",
                language="python",
                starter_code="x = int(input())\n",
                test_cases_json=json.dumps([{"input": "5\n", "expected": "10"}]),
                difficulty=1,
                explanation="输入 5，输出 10。",
            )
        )
        db.commit()
    db.close()


def _get_question(kp_id, qtype):
    from app.db.session import SessionLocal
    from app.models.question import Question

    db = SessionLocal()
    q = db.query(Question).filter(Question.kp_id == kp_id, Question.type == qtype).first()
    db.close()
    return q


# ---------- 方向列表 ----------

def test_courses_list():
    token = _student_token()
    r = client.get("/api/v1/student/courses", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    courses = r.json()
    codes = {c["code"] for c in courses}
    assert {"python", "c", "ds", "net"} <= codes


# ---------- 选方向 → 入学测评 → 生成路径 ----------

def test_enroll_onboarding_generates_path():
    course_id = _course_id("python")
    _ensure_kps(course_id)
    _seed_quiz(course_id)
    token = _student_token()

    r = client.post("/api/v1/student/enroll", headers={"Authorization": f"Bearer {token}"}, json={"course_ids": [course_id]})
    assert r.status_code == 200, r.text

    r = client.get("/api/v1/student/onboarding", params={"course_id": course_id}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    questions = r.json()
    assert len(questions) == 12

    # 从题库读取标准答案，保证无论题库来源（测试造题/演示题库）都能全对
    from app.db.session import SessionLocal
    from app.models.question import Question

    db = SessionLocal()
    answer_map = {q.id: q.answer for q in db.query(Question).filter(Question.id.in_([x["id"] for x in questions])).all()}
    db.close()
    answers = [{"question_id": q["id"], "selected": answer_map.get(q["id"], "A")} for q in questions]
    r = client.post(
        "/api/v1/student/onboarding/submit",
        headers={"Authorization": f"Bearer {token}"},
        json={"course_id": course_id, "answers": answers},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["correct_rate"] == 1.0
    assert len(data["path_nodes"]) >= 1

    # 路径
    r = client.get("/api/v1/student/path", params={"course_id": course_id}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    assert len(r.json()) >= 1

    # 图谱
    r = client.get("/api/v1/student/graph", params={"course_id": course_id}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    g = r.json()
    assert "nodes" in g and "edges" in g
    assert len(g["nodes"]) >= 1


# ---------- 作答触发 BKT 掌握度更新 ----------

def test_answer_submit_updates_mastery():
    course_id = _course_id("python")
    kps = _ensure_kps(course_id)
    kp_id = kps[0][0]
    _seed_quiz(course_id)
    _seed_concept(course_id, kp_id)
    token = _student_token()

    client.post("/api/v1/student/enroll", headers={"Authorization": f"Bearer {token}"}, json={"course_ids": [course_id]})

    # 入学测评全错 → 掌握度归 0
    r = client.get("/api/v1/student/onboarding", params={"course_id": course_id}, headers={"Authorization": f"Bearer {token}"})
    qs = r.json()
    client.post(
        "/api/v1/student/onboarding/submit",
        headers={"Authorization": f"Bearer {token}"},
        json={"course_id": course_id, "answers": [{"question_id": q["id"], "selected": "B"} for q in qs]},
    )

    q = _get_question(kp_id, "concept")
    assert q is not None

    # 答对 → BKT 掌握度上升（> 0）
    r = client.post(
        "/api/v1/student/answer/submit",
        headers={"Authorization": f"Bearer {token}"},
        json={"question_id": q.id, "selected": "A"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["passed"] is True
    assert r.json()["mastery"] > 0


# ---------- 编程题作答走沙箱判分 ----------

def test_answer_submit_code_runs_sandbox():
    course_id = _course_id("python")
    kps = _ensure_kps(course_id)
    kp_id = kps[0][0]
    _seed_code(course_id, kp_id)
    token = _student_token()

    q = _get_question(kp_id, "code")
    assert q is not None

    code = "x = int(input())\nprint(x * 2)"
    r = client.post(
        "/api/v1/student/answer/submit",
        headers={"Authorization": f"Bearer {token}"},
        json={"question_id": q.id, "code": code},
    )
    assert r.status_code == 200, r.text
    assert r.json()["passed"] is True


# ---------- 学情画像 ----------

def test_profile_me():
    course_id = _course_id("python")
    _ensure_kps(course_id)
    _seed_quiz(course_id)
    token = _student_token()

    client.post("/api/v1/student/enroll", headers={"Authorization": f"Bearer {token}"}, json={"course_ids": [course_id]})
    r = client.get("/api/v1/student/onboarding", params={"course_id": course_id}, headers={"Authorization": f"Bearer {token}"})
    qs = r.json()
    client.post(
        "/api/v1/student/onboarding/submit",
        headers={"Authorization": f"Bearer {token}"},
        json={"course_id": course_id, "answers": [{"question_id": q["id"], "selected": "A"} for q in qs]},
    )

    r = client.get("/api/v1/profile/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert "mastery" in data
    assert "progress" in data
    assert len(data["progress"]) >= 1
    assert data["progress"][0]["course_name"]


# ---------- 作答后 SM-2 安排复习 + 知识点详情 ----------

def test_answer_submit_schedules_sm2_review():
    from datetime import date, timedelta

    course_id = _course_id("python")
    kps = _ensure_kps(course_id)
    kp_id = kps[0][0]
    _seed_quiz(course_id)
    _seed_concept(course_id, kp_id)
    token = _student_token("stage5_sm2_student@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    client.post("/api/v1/student/enroll", headers=headers, json={"course_ids": [course_id]})
    r = client.get("/api/v1/student/onboarding", params={"course_id": course_id}, headers=headers)
    qs = r.json()
    client.post(
        "/api/v1/student/onboarding/submit",
        headers=headers,
        json={"course_id": course_id, "answers": [{"question_id": q["id"], "selected": "A"} for q in qs]},
    )

    q = _get_question(kp_id, "concept")
    assert q is not None

    # 第 1 次答对：间隔 1 天，下次复习为明天
    r = client.post("/api/v1/student/answer/submit", headers=headers, json={"question_id": q.id, "selected": "A"})
    review = r.json()["review"]
    assert review["interval_days"] == 1
    assert review["next_review_at"] == (date.today() + timedelta(days=1)).isoformat()

    # 第 2 次答对：间隔增长到 6 天
    r = client.post("/api/v1/student/answer/submit", headers=headers, json={"question_id": q.id, "selected": "A"})
    assert r.json()["review"]["interval_days"] == 6

    # 答错：间隔重置为 1 天
    r = client.post("/api/v1/student/answer/submit", headers=headers, json={"question_id": q.id, "selected": "B"})
    assert r.json()["review"]["interval_days"] == 1

    # 知识点详情含讲解摘要与掌握度
    r = client.get(f"/api/v1/student/knowledge/{kp_id}", headers=headers)
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["name"] and detail["summary"] is not None and "mastery" in detail

    # 画像返回复习计划（今日 + 即将到期）
    r = client.get("/api/v1/profile/me", headers=headers)
    data = r.json()
    assert "review_today" in data and "review_upcoming" in data
    assert len(data["review_upcoming"]) >= 1
    assert data["review_upcoming"][0]["kp_name"]
