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
    return create_access_token(user.id, "admin")


def _student_token() -> str:
    email = f"stage6_student_{uuid.uuid4().hex[:6]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "123456"})
    return r.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------- 权限校验 ----------

def test_admin_requires_admin_role():
    token = _student_token()
    r = client.get("/api/v1/admin/users", headers=_headers(token))
    assert r.status_code == 403

    r = client.get("/api/v1/admin/users")
    assert r.status_code == 401


# ---------- 用户管理 ----------

def test_users_list_toggle_reset():
    token = _admin_token()
    email = f"stage6_target_{uuid.uuid4().hex[:6]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "123456"})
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
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "123456"})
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


# ---------- 数据看板 ----------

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
