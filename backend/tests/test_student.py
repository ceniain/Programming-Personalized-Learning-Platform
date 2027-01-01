"""阶段五测试：方向选择、入学测评、路径生成、知识图谱、作答与 BKT 画像。"""

import json

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _student_token(email="stage5_student@example.com") -> str:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    if r.status_code == 200:
        return r.json()["access_token"]
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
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
    # 检查是否已有"两倍"echo 题（测试专用），避免与 Hot100 题混淆
    existing = db.query(Question).filter(
        Question.kp_id == kp_id,
        Question.type == "code",
        Question.stem.like("%两倍%"),
    ).count()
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
    # 优先找 stem 含"两倍"的简单 echo 题（_seed_code 生成的），避免拿到 Hot100 题
    q = (
        db.query(Question)
        .filter(Question.kp_id == kp_id, Question.type == qtype, Question.stem.like("%两倍%"))
        .first()
    )
    if q is None:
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
    # 进度包含平均掌握度与学习状态统计；当天有作答行为 → 连续学习天数至少 1
    p0 = data["progress"][0]
    assert "avg_mastery" in p0 and "learning" in p0 and "mastered" in p0
    assert 0 <= p0["avg_mastery"] <= 100
    assert data["streak_days"] >= 1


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


# ---------- 编程题判分模式：LeetCode 正式判分 / 自由练习 / 通过率 ----------

def test_code_judge_modes_and_problem_list():
    from app.db.session import SessionLocal
    from app.models.answer import AnswerRecord
    from app.models.question import Question
    from app.models.user import User

    course_id = _course_id("python")
    kps = _ensure_kps(course_id)
    kp_id = kps[0][0]
    email = "stage5_judge_student@example.com"
    token = _student_token(email)
    headers = {"Authorization": f"Bearer {token}"}

    db = SessionLocal()
    q1 = db.query(Question).filter(Question.course_id == course_id, Question.type == "code", Question.stem == "【简单】判分测试两数之和").first()
    if q1 is None:
        q1 = Question(
            course_id=course_id, kp_id=kp_id, type="code", stem="【简单】判分测试两数之和", language="python",
            starter_code="class Solution:\n    def twoSum(self, nums, target):\n        pass\n",
            test_cases_json=json.dumps([{"args": [[2, 7, 11, 15], 9], "expected": [0, 1]}]), difficulty=1,
        )
        db.add(q1)
    q2 = db.query(Question).filter(Question.course_id == course_id, Question.type == "code", Question.stem == "【简单】自由练习测试").first()
    if q2 is None:
        q2 = Question(
            course_id=course_id, kp_id=kp_id, type="code", stem="【简单】自由练习测试", language="python",
            starter_code="print(1)\n", test_cases_json=None, difficulty=1,
        )
        db.add(q2)
    db.commit()
    db.refresh(q1)
    db.refresh(q2)
    q1_id, q2_id = q1.id, q2.id
    # 清掉该测试学生之前的作答记录，保证通过率断言稳定
    user = db.query(User).filter(User.email == email).first()
    if user:
        db.query(AnswerRecord).filter(AnswerRecord.user_id == user.id, AnswerRecord.question_id.in_([q1_id, q2_id])).delete(synchronize_session=False)
        db.commit()
    db.close()

    # 题目详情：判分模式 + 不泄露参考答案
    r = client.get(f"/api/v1/student/question/{q1_id}", headers=headers)
    assert r.status_code == 200, r.text
    d1 = r.json()
    assert d1["judge_mode"] == "leetcode" and d1["has_test_cases"] is True
    assert "answer" not in d1
    r = client.get(f"/api/v1/student/question/{q2_id}", headers=headers)
    assert r.json()["judge_mode"] == "free"

    # 正确实现 → passed True
    code = "class Solution:\n    def twoSum(self, nums, target):\n        seen = {}\n        for i, x in enumerate(nums):\n            if target - x in seen:\n                return [seen[target - x], i]\n            seen[x] = i\n"
    r = client.post("/api/v1/student/answer/submit", headers=headers, json={"question_id": q1_id, "code": code, "source": "ide"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["passed"] is True and d["mode"] == "judge" and d["passed_count"] == 1 and d["total"] == 1

    # 错误实现 → passed False
    r = client.post(
        "/api/v1/student/answer/submit",
        headers=headers,
        json={"question_id": q1_id, "code": "class Solution:\n    def twoSum(self, nums, target):\n        return [0, 0]\n"},
    )
    assert r.json()["passed"] is False

    # 自由练习（无测试用例）→ passed None，不判错
    r = client.post("/api/v1/student/answer/submit", headers=headers, json={"question_id": q2_id, "code": "print(1)"})
    assert r.status_code == 200, r.text
    assert r.json()["passed"] is None and r.json()["mode"] == "free"

    # 题单：has_test_cases 与通过率（按用户维度：答对过即 100%，重复提交不拉低；自由练习不计入通过率）
    r = client.get("/api/v1/student/problems", headers=headers)
    items = {it["id"]: it for it in r.json()}
    assert items[q1_id]["has_test_cases"] is True
    assert items[q1_id]["pass_rate"] == 100.0
    assert items[q1_id]["passed_by_me"] is True
    assert items[q2_id]["has_test_cases"] is False
    assert items[q2_id]["pass_rate"] is None
    assert items[q2_id]["passed_by_me"] is False


# ---------- V1.11 参考代码（多种解法）通过后解锁 + 练习题正确答案 ----------

def test_reference_solutions_unlock_after_pass():
    from app.db.session import SessionLocal
    from app.models.answer import AnswerRecord
    from app.models.question import Question
    from app.models.user import User

    course_id = _course_id("python")
    kps = _ensure_kps(course_id)
    kp_id = kps[0][0]
    email = "stage5_ref_student@example.com"
    token = _student_token(email)
    headers = {"Authorization": f"Bearer {token}"}

    refs = [
        {"title": "解法一：直接返回", "language": "python", "code": "class Solution:\n    def inc(self, x):\n        return x + 1\n", "explanation": "直接加一"},
        {"title": "解法二：位运算", "language": "python", "code": "class Solution:\n    def inc(self, x):\n        return -~x\n", "explanation": "按位取反再取负"},
    ]
    db = SessionLocal()
    q = db.query(Question).filter(Question.course_id == course_id, Question.stem == "【简单】参考代码解锁测试").first()
    if q is None:
        q = Question(
            course_id=course_id, kp_id=kp_id, type="code", stem="【简单】参考代码解锁测试", language="python",
            starter_code="class Solution:\n    def inc(self, x):\n        pass\n",
            test_cases_json=json.dumps([{"args": [1], "expected": 2}, {"args": [9], "expected": 10}]),
            reference_solutions_json=json.dumps(refs, ensure_ascii=False),
            difficulty=1,
        )
        db.add(q)
    else:
        q.reference_solutions_json = json.dumps(refs, ensure_ascii=False)
    qz = db.query(Question).filter(Question.course_id == course_id, Question.stem == "【简单】练习题答案展示测试").first()
    if qz is None:
        qz = Question(
            course_id=course_id, kp_id=kp_id, type="quiz", stem="【简单】练习题答案展示测试",
            options_json=json.dumps(["A 项", "B 项", "C 项"], ensure_ascii=False), answer="B",
            explanation="B 项正确", difficulty=1,
        )
        db.add(qz)
    db.commit()
    db.refresh(q)
    db.refresh(qz)
    qid, qzid = q.id, qz.id
    user = db.query(User).filter(User.email == email).first()
    if user:
        db.query(AnswerRecord).filter(
            AnswerRecord.user_id == user.id, AnswerRecord.question_id.in_([qid, qzid])
        ).delete(synchronize_session=False)
        db.commit()
    db.close()

    # 未通过：详情只给数量，不下发参考代码
    r = client.get(f"/api/v1/student/question/{qid}", headers=headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["passed_before"] is False
    assert d["reference_count"] == 2
    assert d["reference_solutions"] is None

    # 提交错误代码：仍不下发参考代码
    r = client.post(
        "/api/v1/student/answer/submit", headers=headers,
        json={"question_id": qid, "code": "class Solution:\n    def inc(self, x):\n        return x\n"},
    )
    d = r.json()
    assert d["passed"] is False
    assert d["reference_solutions"] is None and d["reference_count"] == 2

    # 提交正确代码：通过并解锁 2 种解法
    r = client.post(
        "/api/v1/student/answer/submit", headers=headers,
        json={"question_id": qid, "code": refs[0]["code"]},
    )
    d = r.json()
    assert d["passed"] is True
    assert d["reference_solutions"] and len(d["reference_solutions"]) == 2
    assert d["reference_solutions"][1]["title"] == "解法二：位运算"

    # 通过后再次进入详情：直接解锁
    d2 = client.get(f"/api/v1/student/question/{qid}", headers=headers).json()
    assert d2["passed_before"] is True
    assert len(d2["reference_solutions"]) == 2

    # 练习题（选择题）提交后返回正确答案
    r = client.post("/api/v1/student/answer/submit", headers=headers, json={"question_id": qzid, "selected": "B"})
    dq = r.json()
    assert dq["passed"] is True
    assert dq["correct_answer"] == "B"
