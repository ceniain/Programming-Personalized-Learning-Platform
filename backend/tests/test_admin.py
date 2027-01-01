"""阶段六测试：管理员端（用户/课程/图谱/模板/题库/看板）。"""

import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _admin_token() -> str:
    from app.core.jwt import create_access_token
    from app.db.session import SessionLocal
    from app.models.user import User

    email = "stage6_admin@example.com"
    db = SessionLocal()
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(email=email, password_hash="x", role="admin", status=1)
        db.add(user)
        db.commit()
        db.refresh(user)
    db.close()
    return create_access_token(user.id, "admin", int(user.token_version or 0))


def _student_token() -> str:
    email = f"stage6_student_{uuid.uuid4().hex[:6]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    return r.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------- 权限校验 ----------

def test_admin_requires_admin_role():
    token = _student_token()
    r = client.get("/api/v1/admin/users", headers=_headers(token))
    assert r.status_code == 403

    r = TestClient(app).get("/api/v1/admin/users")
    assert r.status_code == 401


# ---------- 用户管理 ----------

def test_users_list_toggle_reset():
    token = _admin_token()
    email = f"stage6_target_{uuid.uuid4().hex[:6]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    uid = r.json()["user"]["id"]

    # 列表 + 关键字搜索
    r = client.get("/api/v1/admin/users", params={"keyword": email}, headers=_headers(token))
    assert r.status_code == 200, r.text
    users = r.json()
    assert len(users) == 1 and users[0]["id"] == uid

    # 禁用
    r = client.post(f"/api/v1/admin/users/{uid}/toggle", headers=_headers(token))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == 0
    # 禁用后无法登录
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    assert r.status_code == 403

    # 重新启用
    r = client.post(f"/api/v1/admin/users/{uid}/toggle", headers=_headers(token))
    assert r.json()["status"] == 1

    # 重置密码
    r = client.post(f"/api/v1/admin/users/{uid}/reset-password", json={"password": "newpass1"}, headers=_headers(token))
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "newpass1"})
    assert r.status_code == 200, r.text


# ---------- 课程 + 模板 + 知识点 + 图谱边 ----------

def test_course_kp_relation_template_flow():
    token = _admin_token()
    code = f"t{uuid.uuid4().hex[:6]}"
    r = client.post(
        "/api/v1/admin/courses",
        headers=_headers(token),
        json={"name": "测试课程", "code": code, "language": "python", "description": "测试"},
    )
    assert r.status_code == 200, r.text
    cid = r.json()["id"]

    # 重复编码报错
    r = client.post("/api/v1/admin/courses", headers=_headers(token), json={"name": "重复", "code": code})
    assert r.status_code == 400

    # 自动生成路径模板占位
    r = client.get("/api/v1/admin/template", params={"course_id": cid}, headers=_headers(token))
    assert r.status_code == 200 and r.json()["node_sequence"] == []

    # 新增两个知识点
    r1 = client.post("/api/v1/admin/kp", headers=_headers(token), json={"course_id": cid, "name": "知识点A", "difficulty": 2})
    r2 = client.post("/api/v1/admin/kp", headers=_headers(token), json={"course_id": cid, "name": "知识点B", "difficulty": 3})
    assert r1.status_code == 200 and r2.status_code == 200
    kp1, kp2 = r1.json()["id"], r2.json()["id"]

    # 列表
    r = client.get("/api/v1/admin/kp", params={"course_id": cid}, headers=_headers(token))
    assert len(r.json()) == 2

    # 修改知识点
    r = client.put(f"/api/v1/admin/kp/{kp1}", headers=_headers(token), json={"name": "知识点A改", "summary": "摘要"})
    assert r.status_code == 200

    # 建边
    r = client.post(
        "/api/v1/admin/kp/relations",
        headers=_headers(token),
        json={"from_kp_id": kp1, "to_kp_id": kp2, "relation_type": "prereq"},
    )
    assert r.status_code == 200, r.text
    rel_id = r.json()["id"]
    # 重复边报错
    r = client.post(
        "/api/v1/admin/kp/relations",
        headers=_headers(token),
        json={"from_kp_id": kp1, "to_kp_id": kp2},
    )
    assert r.status_code == 400

    # 边列表
    r = client.get("/api/v1/admin/kp/relations", params={"course_id": cid}, headers=_headers(token))
    assert len(r.json()) == 1

    # 保存路径模板
    r = client.put(
        "/api/v1/admin/template",
        params={"course_id": cid},
        headers=_headers(token),
        json={"name": "测试模板", "node_sequence": [kp1, kp2]},
    )
    assert r.status_code == 200, r.text
    r = client.get("/api/v1/admin/template", params={"course_id": cid}, headers=_headers(token))
    assert r.json()["node_sequence"] == [kp1, kp2]

    # 模板引用不属于课程的 kp 报错
    r = client.put(
        "/api/v1/admin/template",
        params={"course_id": cid},
        headers=_headers(token),
        json={"node_sequence": [999999]},
    )
    assert r.status_code == 400

    # 删边
    r = client.delete(f"/api/v1/admin/kp/relations/{rel_id}", headers=_headers(token))
    assert r.status_code == 200

    # 删知识点（同时清理相关边）
    r = client.delete(f"/api/v1/admin/kp/{kp1}", headers=_headers(token))
    assert r.status_code == 200
    r = client.get("/api/v1/admin/kp", params={"course_id": cid}, headers=_headers(token))
    assert len(r.json()) == 1


# ---------- 题库管理 ----------

def test_questions_crud():
    token = _admin_token()
    code = f"q{uuid.uuid4().hex[:6]}"
    cid = client.post("/api/v1/admin/courses", headers=_headers(token), json={"name": "题库课", "code": code}).json()["id"]
    kp_id = client.post("/api/v1/admin/kp", headers=_headers(token), json={"course_id": cid, "name": "KP1"}).json()["id"]

    # quiz
    r = client.post(
        "/api/v1/admin/questions",
        headers=_headers(token),
        json={
            "course_id": cid,
            "kp_id": kp_id,
            "type": "quiz",
            "stem": "1+1=?",
            "options": ["1", "2", "3", "4"],
            "answer": "B",
            "explanation": "基础加法",
        },
    )
    assert r.status_code == 200, r.text
    qid = r.json()["id"]
    assert r.json()["options"] == ["1", "2", "3", "4"]

    # concept（含判分要点）
    r = client.post(
        "/api/v1/admin/questions",
        headers=_headers(token),
        json={"course_id": cid, "kp_id": kp_id, "type": "concept", "stem": "解释变量", "concept_rubric": "提到作用域"},
    )
    assert r.status_code == 200, r.text

    # code（含测试用例）
    r = client.post(
        "/api/v1/admin/questions",
        headers=_headers(token),
        json={
            "course_id": cid,
            "kp_id": kp_id,
            "type": "code",
            "stem": "输出两倍",
            "language": "python",
            "starter_code": "x = int(input())\n",
            "test_cases": [{"input": "2\n", "expected": "4"}],
        },
    )
    assert r.status_code == 200, r.text

    # 按类型过滤
    r = client.get("/api/v1/admin/questions", params={"course_id": cid, "type": "code"}, headers=_headers(token))
    assert len(r.json()) == 1
    r = client.get("/api/v1/admin/questions", params={"course_id": cid}, headers=_headers(token))
    assert len(r.json()) == 3

    # 更新
    r = client.put(
        f"/api/v1/admin/questions/{qid}",
        headers=_headers(token),
        json={"course_id": cid, "kp_id": kp_id, "type": "quiz", "stem": "2+2=?", "options": ["4", "5"], "answer": "A"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["stem"] == "2+2=?"

    # 删除
    r = client.delete(f"/api/v1/admin/questions/{qid}", headers=_headers(token))
    assert r.status_code == 200
    r = client.get("/api/v1/admin/questions", params={"course_id": cid}, headers=_headers(token))
    assert len(r.json()) == 2


# ---------- 管理员维护编程题测试用例 ----------

def test_admin_question_test_cases():
    """管理员为编程题手动维护测试用例：校验、学生视角判分模式切换、正式判分闭环。"""
    token = _admin_token()
    code = f"q{uuid.uuid4().hex[:6]}"
    cid = client.post("/api/v1/admin/courses", headers=_headers(token), json={"name": "判分测试课", "code": code}).json()["id"]
    kp_id = client.post("/api/v1/admin/kp", headers=_headers(token), json={"course_id": cid, "name": "KP1"}).json()["id"]
    r = client.post(
        "/api/v1/admin/questions",
        headers=_headers(token),
        json={
            "course_id": cid,
            "kp_id": kp_id,
            "type": "code",
            "stem": "【简单】两数之和判分",
            "language": "python",
            "starter_code": "class Solution:\n    def twoSum(self, nums, target):\n        pass\n",
        },
    )
    assert r.status_code == 200, r.text
    qid = r.json()["id"]

    stu = _student_token()
    # 初始无测试用例 → 自由练习
    r = client.get(f"/api/v1/student/question/{qid}", headers=_headers(stu))
    assert r.json()["judge_mode"] == "free"

    # 管理员配置 LeetCode 模式用例
    cases = [
        {"args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
        {"args": [[3, 2, 4], 6], "expected": [1, 2]},
    ]
    r = client.put(f"/api/v1/admin/questions/{qid}/test-cases", headers=_headers(token), json={"test_cases": cases})
    assert r.status_code == 200, r.text
    assert len(r.json()["test_cases"]) == 2

    # 校验：非法用例 → 400
    r = client.put(f"/api/v1/admin/questions/{qid}/test-cases", headers=_headers(token), json={"test_cases": [{"args": "not-a-list", "expected": 1}]})
    assert r.status_code == 400
    r = client.put(f"/api/v1/admin/questions/{qid}/test-cases", headers=_headers(token), json={"test_cases": [{"foo": 1}]})
    assert r.status_code == 400

    # 非编程题 → 400
    r = client.post("/api/v1/admin/questions", headers=_headers(token), json={"course_id": cid, "kp_id": kp_id, "type": "concept", "stem": "概念题"})
    cqid = r.json()["id"]
    r = client.put(f"/api/v1/admin/questions/{cqid}/test-cases", headers=_headers(token), json={"test_cases": cases})
    assert r.status_code == 400

    # 学生视角：变为 LeetCode 正式判分，正确代码通过
    r = client.get(f"/api/v1/student/question/{qid}", headers=_headers(stu))
    assert r.json()["judge_mode"] == "leetcode" and r.json()["case_count"] == 2
    sol = "class Solution:\n    def twoSum(self, nums, target):\n        seen = {}\n        for i, x in enumerate(nums):\n            if target - x in seen:\n                return [seen[target - x], i]\n            seen[x] = i\n"
    r = client.post("/api/v1/student/answer/submit", headers=_headers(stu), json={"question_id": qid, "code": sol, "source": "ide"})
    assert r.status_code == 200, r.text
    assert r.json()["passed"] is True and r.json()["passed_count"] == 2

    # 清空测试用例 → 回到自由练习
    r = client.put(f"/api/v1/admin/questions/{qid}/test-cases", headers=_headers(token), json={"test_cases": []})
    assert r.status_code == 200
    r = client.get(f"/api/v1/student/question/{qid}", headers=_headers(stu))
    assert r.json()["judge_mode"] == "free"

    # 清理测试数据（答题记录 → 题目 → 课程），避免脏数据
    from app.db.session import SessionLocal
    from app.models.answer import AnswerRecord

    db = SessionLocal()
    db.query(AnswerRecord).filter(AnswerRecord.question_id.in_([qid, cqid])).delete(synchronize_session=False)
    db.commit()
    db.close()
    client.delete(f"/api/v1/admin/questions/{qid}", headers=_headers(token))
    client.delete(f"/api/v1/admin/questions/{cqid}", headers=_headers(token))
    r = client.delete(f"/api/v1/admin/courses/{cid}", headers=_headers(token))
    assert r.status_code == 200, r.text


# ---------- 学生向管理员留言 / 管理员回复 ----------

def test_student_message_to_admin():
    stu = _student_token()
    r = client.post("/api/v1/student/messages", headers=_headers(stu), json={"content": "这道题的边界条件怎么考虑？"})
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    assert r.json()["status"] == "pending"

    # 空内容 → 400
    r = client.post("/api/v1/student/messages", headers=_headers(stu), json={"content": "   "})
    assert r.status_code == 400

    # 学生查看自己的留言
    r = client.get("/api/v1/student/messages", headers=_headers(stu))
    assert r.status_code == 200
    assert any(m["id"] == mid for m in r.json())

    # 管理员查看待回复列表
    token = _admin_token()
    r = client.get("/api/v1/admin/messages?status=pending", headers=_headers(token))
    assert r.status_code == 200, r.text
    assert any(m["id"] == mid for m in r.json())

    # 管理员回复
    r = client.post(f"/api/v1/admin/messages/{mid}/reply", headers=_headers(token), json={"reply": "注意 n=0 的情况"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "replied"

    # 空回复 → 400
    r = client.post(f"/api/v1/admin/messages/{mid}/reply", headers=_headers(token), json={"reply": "  "})
    assert r.status_code == 400

    # 学生看到回复
    r = client.get("/api/v1/student/messages", headers=_headers(stu))
    mine = next(m for m in r.json() if m["id"] == mid)
    assert mine["status"] == "replied" and mine["admin_reply"] == "注意 n=0 的情况"

    # 学生不能访问管理员留言接口
    r = client.get("/api/v1/admin/messages", headers=_headers(stu))
    assert r.status_code == 403

    # 清理测试留言
    from app.db.session import SessionLocal
    from app.models.message import Message

    db = SessionLocal()
    db.query(Message).filter(Message.id == mid).delete(synchronize_session=False)
    db.commit()
    db.close()


# ---------- 数据看板 ----------

def test_admin_reference_solutions_validation():
    token = _admin_token()
    headers = _headers(token)
    courses = client.get("/api/v1/admin/courses", headers=headers).json()
    course_id = courses[0]["id"]
    payload = {
        "course_id": course_id,
        "type": "code",
        "difficulty": 1,
        "stem": "【测试】参考代码校验题",
        "language": "python",
        "starter_code": "def f(x):\n    pass\n",
        "reference_solutions": [
            {"title": "解法一", "language": "python", "code": "def f(x):\n    return x\n"},
            {"title": "解法二", "language": "python", "code": "def f(x):\n    return int(x)\n", "explanation": "等价写法"},
        ],
    }
    r = client.post("/api/v1/admin/questions", headers=headers, json=payload)
    assert r.status_code == 200, r.text
    q = r.json()
    assert len(q["reference_solutions"]) == 2 and q["reference_solutions"][0]["title"] == "解法一"
    # 空代码应被拒绝
    bad = dict(payload, reference_solutions=[{"title": "空", "code": "   "}])
    r2 = client.post("/api/v1/admin/questions", headers=headers, json=bad)
    assert r2.status_code == 400
    client.delete(f"/api/v1/admin/questions/{q['id']}", headers=headers)


def test_stats_overview():
    token = _admin_token()
    r = client.get("/api/v1/admin/stats/overview", headers=_headers(token))
    assert r.status_code == 200, r.text
    data = r.json()
    for key in ("total_students", "total_courses", "total_documents", "total_questions", "total_qa", "total_code_runs", "today_active"):
        assert key in data
    assert len(data["daily"]) == 7
    assert len(data["per_course"]) >= 4
    assert "guard_stats" in data


# ---------- 课程批量管理 ----------

def test_admin_batch_delete_courses():
    token = _admin_token()
    headers = _headers(token)

    # 空列表 → 400
    r = client.post("/api/v1/admin/courses/batch-delete", headers=headers, json={"ids": []})
    assert r.status_code == 400

    # 建两门自建课程（带知识点与题目）
    ids = []
    for i in range(2):
        code = f"bd_{uuid.uuid4().hex[:6]}"
        cid = client.post("/api/v1/admin/courses", headers=headers, json={"name": f"批删测试课{i}", "code": code}).json()["id"]
        kp_id = client.post("/api/v1/admin/kp", headers=headers, json={"course_id": cid, "name": "KP"}).json()["id"]
        client.post(
            "/api/v1/admin/questions",
            headers=headers,
            json={"course_id": cid, "kp_id": kp_id, "type": "code", "stem": "print(1)", "language": "python"},
        )
        ids.append(cid)

    # 核心课程不可删
    courses = client.get("/api/v1/admin/courses", headers=headers).json()
    core_id = next(c["id"] for c in courses if c["code"] == "python")

    r = client.post(
        "/api/v1/admin/courses/batch-delete",
        headers=headers,
        json={"ids": [core_id, *ids, 99999999]},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data["deleted"]) == 2
    assert {d["id"] for d in data["deleted"]} == set(ids)
    assert len(data["skipped"]) == 2
    reasons = " ".join(s["reason"] for s in data["skipped"])
    assert "核心课程" in reasons and "不存在" in reasons

    # 确认已删除且核心课程仍在
    left = {c["id"] for c in client.get("/api/v1/admin/courses", headers=headers).json()}
    assert core_id in left
    assert not (set(ids) & left)


# ---------- 知识库文档批量删除 ----------

def test_admin_batch_delete_kb_documents():
    from app.db.session import SessionLocal
    from app.models.kb import KbDocument

    token = _admin_token()
    headers = _headers(token)
    courses = client.get("/api/v1/admin/courses", headers=headers).json()
    course_id = courses[0]["id"]

    # 空列表 → 400
    r = client.post("/api/v1/admin/kb/documents/batch-delete", headers=headers, json={"ids": []})
    assert r.status_code == 400

    # 直接插入两篇文档记录（不触发解析/向量化）
    db = SessionLocal()
    doc_ids = []
    for i in range(2):
        doc = KbDocument(title=f"批删测试文档{i}", course_id=course_id, chapter="第1章", status="success")
        db.add(doc)
        db.commit()
        db.refresh(doc)
        doc_ids.append(doc.id)
    db.close()

    r = client.post(
        "/api/v1/admin/kb/documents/batch-delete",
        headers=headers,
        json={"ids": [*doc_ids, 99999999]},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert {d["id"] for d in data["deleted"]} == set(doc_ids)
    assert len(data["skipped"]) == 1 and "不存在" in data["skipped"][0]["reason"]

    # 确认已从列表移除
    left_ids = {d["id"] for d in client.get("/api/v1/admin/kb/documents", headers=headers).json()}
    assert not (set(doc_ids) & left_ids)

    # 学生无权调用
    stu = _student_token()
    r = client.post("/api/v1/admin/kb/documents/batch-delete", headers=_headers(stu), json={"ids": [1]})
    assert r.status_code == 403
