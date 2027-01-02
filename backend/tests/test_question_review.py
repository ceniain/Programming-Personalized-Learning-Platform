"""阶段二：管理员人工审核、四态流转、发布入库与题目版本管理。"""

import json
import uuid

from fastapi.testclient import TestClient

from app.core.jwt import create_access_token
from app.db.session import SessionLocal
from app.main import app
from app.models.course import Course, KnowledgePoint
from app.models.question import Question
from app.models.question_generation import (
    CANDIDATE_APPROVED,
    CANDIDATE_GENERATED,
    CANDIDATE_PUBLISHED,
    CANDIDATE_VALIDATED,
    QuestionCandidate,
    QuestionGeneration,
)
from app.models.user import User
from app.services.question_gen.review import create_next_version

client = TestClient(app)


def _csrf(c: TestClient) -> dict:
    return {"X-CSRF-Token": c.cookies.get("csrf_token") or ""}


def _register_student() -> tuple[TestClient, int]:
    c = TestClient(app)
    email = f"qrev_stu_{uuid.uuid4().hex[:8]}@example.com"
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    assert r.status_code == 200, r.text
    return c, int(r.json()["user"]["id"])


def _admin_headers() -> dict:
    email = "stage2_review_admin@example.com"
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            user = User(email=email, password_hash="x", role="admin", status=1)
            db.add(user)
            db.commit()
            db.refresh(user)
        token = create_access_token(user.id, "admin", int(user.token_version or 0))
    return {"Authorization": f"Bearer {token}"}, user.id


def _sample_kp() -> dict:
    with SessionLocal() as db:
        kp = db.query(KnowledgePoint).filter(KnowledgePoint.course_id.isnot(None)).first()
        assert kp is not None, "测试库缺少知识点"
        course = db.get(Course, kp.course_id)
        return {"course_id": kp.course_id, "course_code": course.code, "kp_id": kp.id}


def _quiz_payload(kp_id: int, stem: str = "关于循环说法哪项正确？") -> dict:
    return {
        "type": "quiz",
        "kp_id": kp_id,
        "difficulty": 2,
        "stem": stem,
        "options": ["选项一内容", "选项二内容", "选项三内容", "选项四内容"],
        "answer": "A",
        "explanation": "选项一正确，其余错误。",
    }


def _code_payload(kp_id: int) -> dict:
    return {
        "type": "code",
        "kp_id": kp_id,
        "difficulty": 2,
        "title": "数组求和",
        "stem": "给定整数数组，返回所有元素之和，空数组返回 0。",
        "language": "python",
        "starter_code": "def sum_list(nums):\n    pass",
        "reference_code": "def sum_list(nums):\n    return sum(nums)",
        "test_cases": [
            {"args": [[]], "expected": 0},
            {"args": [[5]], "expected": 5},
            {"args": [[1, 2, 3]], "expected": 6},
        ],
        "explanation": "求和即可。",
    }


def _make_candidate(
    user_id: int,
    payload: dict,
    status: str = CANDIDATE_VALIDATED,
    *,
    question_type: str | None = None,
    language: str | None = None,
    version: int = 1,
    root_id: int | None = None,
    parent_candidate_id: int | None = None,
    generation: QuestionGeneration | None = None,
) -> tuple[int, int, int]:
    kp = _sample_kp()
    with SessionLocal() as db:
        gen = generation or db.get(QuestionGeneration, 0)
        if gen is None:
            gen = QuestionGeneration(
                user_id=user_id,
                mode="request",
                course_id=kp["course_id"],
                kp_id=kp["kp_id"],
                request_json="{}",
                status="generated",
            )
            db.add(gen)
            db.commit()
            db.refresh(gen)
        gen_id = gen.id
        cand = QuestionCandidate(
            generation_id=gen_id,
            user_id=user_id,
            course_id=kp["course_id"],
            kp_id=kp["kp_id"],
            question_type=question_type or payload.get("type") or "quiz",
            language=language if language is not None else payload.get("language"),
            difficulty=payload.get("difficulty", 2),
            payload_json=json.dumps(payload, ensure_ascii=False),
            status=status,
            version=version,
            root_id=root_id,
            parent_candidate_id=parent_candidate_id,
            validation_json=json.dumps({"checks": {"schema": {"passed": True}}, "reasons": []}, ensure_ascii=False),
        )
        db.add(cand)
        db.commit()
        db.refresh(cand)
        if cand.root_id is None:
            cand.root_id = cand.id
            db.commit()
        return cand.id, gen_id, cand.root_id


def _approve_and_publish(admin_headers: dict, candidate_id: int) -> dict:
    r = client.post(
        f"/api/v1/admin/question-candidates/{candidate_id}/approve",
        json={"comment": "审核通过"},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == CANDIDATE_APPROVED
    r2 = client.post(f"/api/v1/admin/question-candidates/{candidate_id}/publish", headers=admin_headers)
    assert r2.status_code == 200, r2.text
    return r2.json()


def test_review_api_access_control_and_queue():
    _student, student_id = _register_student()
    kp = _sample_kp()
    cand_id, _gen_id, _root = _make_candidate(student_id, _quiz_payload(kp["kp_id"]))
    headers, _admin_id = _admin_headers()

    # 非管理员 / 未登录不可访问审核接口
    s_client, _ = _register_student()
    assert s_client.get("/api/v1/admin/question-candidates").status_code == 403
    assert s_client.post(f"/api/v1/admin/question-candidates/{cand_id}/approve", json={}, headers={**_csrf(s_client)}).status_code == 403
    assert TestClient(app).get("/api/v1/admin/question-candidates").status_code == 401

    r = client.get("/api/v1/admin/question-candidates", params={"status": "validated"}, headers=headers)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert any(x["id"] == cand_id for x in rows)
    assert all(x["status"] == "validated" for x in rows)

    detail = client.get(f"/api/v1/admin/question-candidates/{cand_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    data = detail.json()
    assert data["payload"]["stem"] == _quiz_payload(kp["kp_id"])["stem"]
    assert data["validation"]["checks"]["schema"]["passed"] is True
    assert data["version_chain"] and data["version_chain"][0]["version"] == 1
    assert client.get("/api/v1/admin/question-candidates/99999999", headers=headers).status_code == 404


def test_review_approve_reject_and_publish_lifecycle():
    _student, student_id = _register_student()
    kp = _sample_kp()
    headers, admin_id = _admin_headers()

    # 通过 → 审核通过 → 发布
    cand_id, gen_id, _root = _make_candidate(student_id, _quiz_payload(kp["kp_id"], "关于循环的第一道题？"))
    with SessionLocal() as db:
        before_questions = db.query(Question).count()

    bad_approve = client.post(
        f"/api/v1/admin/question-candidates/{cand_id}/approve",
        json={"comment": "重复审核"},
        headers=headers,
    )  # 尚未审核，正常应通过；此请求作为第一次审核
    assert bad_approve.status_code == 200
    again = client.post(
        f"/api/v1/admin/question-candidates/{cand_id}/approve",
        json={"comment": "重复审核"},
        headers=headers,
    )
    assert again.status_code == 409
    # 人工审核通过但尚未发布时，正式题库仍不增加题目（学生不可见）
    with SessionLocal() as db:
        assert db.query(Question).count() == before_questions
    # 发布后才写入正式题库
    pub = client.post(f"/api/v1/admin/question-candidates/{cand_id}/publish", headers=headers)
    assert pub.status_code == 200, pub.text
    out = pub.json()
    qid = out["question_id"]
    assert out["version"] == 1 and out["source"] == "ai"
    assert out["candidate"]["status"] == CANDIDATE_PUBLISHED
    assert client.post(f"/api/v1/admin/question-candidates/{cand_id}/publish", headers=headers).status_code == 409

    with SessionLocal() as db:
        assert db.query(Question).count() == before_questions + 1
        q = db.get(Question, qid)
        assert q is not None and q.source == "ai" and q.version == 1
        assert q.generation_id == gen_id and q.candidate_id == cand_id
        assert json.loads(q.options_json)[0] == "选项一内容"
        assert q.answer == "A"
        cand = db.get(QuestionCandidate, cand_id)
        assert cand.status == CANDIDATE_PUBLISHED and cand.question_id == qid and cand.published_at is not None
        review = json.loads(cand.review_json)
        assert review["decision"] == "approved" and review["reviewer_id"] == admin_id

    # 管理员题库接口返回来源与版本号
    qlist = client.get("/api/v1/admin/questions", headers=headers)
    assert qlist.status_code == 200
    item = next(x for x in qlist.json() if x["id"] == qid)
    assert item["source"] == "ai" and item["version"] == 1 and item["candidate_id"] == cand_id

    # 审核拒绝：必须填原因；拒绝后不可发布
    cand2, _gen2, _root2 = _make_candidate(student_id, _quiz_payload(kp["kp_id"], "第二道待拒题目？"))
    empty_reason = client.post(
        f"/api/v1/admin/question-candidates/{cand2}/reject",
        json={"reason": "   "},
        headers=headers,
    )
    assert empty_reason.status_code == 422
    rej = client.post(
        f"/api/v1/admin/question-candidates/{cand2}/reject",
        json={"reason": "解析不够清晰"},
        headers=headers,
    )
    assert rej.status_code == 200, rej.text
    assert rej.json()["status"] == "review_rejected"
    assert rej.json()["review"]["reason"] == "解析不够清晰"
    hist = _student.get(f"/api/v1/student/questions/generate/traces/{_gen2}")
    assert hist.status_code == 200
    cand_hist = next(x for x in hist.json()["candidates"] if x["candidate_id"] == cand2)
    assert cand_hist["status"] == "review_rejected"
    assert cand_hist["review"]["reason"] == "解析不够清晰"
    assert client.post(f"/api/v1/admin/question-candidates/{cand2}/publish", headers=headers).status_code == 409
    # 已被拒绝的候选不能再审核通过
    assert client.post(f"/api/v1/admin/question-candidates/{cand2}/approve", json={}, headers=headers).status_code == 409


def test_review_code_candidate_publish_fields():
    _student, student_id = _register_student()
    kp = _sample_kp()
    headers, _admin_id = _admin_headers()
    if kp["course_code"] not in ("python",):
        # 代码题候选发布字段与方向无关，使用合法 Python 语言即可测试字段映射
        pass
    payload = _code_payload(kp["kp_id"])
    cand_id, gen_id, _root = _make_candidate(student_id, payload, question_type="code", language="python")
    out = _approve_and_publish(headers, cand_id)
    qid = out["question_id"]
    with SessionLocal() as db:
        q = db.get(Question, qid)
        assert q.type == "code" and q.language == "python"
        assert q.source == "ai" and q.generation_id == gen_id and q.candidate_id == cand_id
        assert json.loads(q.test_cases_json) == payload["test_cases"]
        refs = json.loads(q.reference_solutions_json)
        assert refs[0]["code"] == payload["reference_code"] and refs[0]["language"] == "python"
        assert q.starter_code == payload["starter_code"]


def test_review_version_management_updates_published_question():
    _student, student_id = _register_student()
    kp = _sample_kp()
    headers, _admin_id = _admin_headers()
    payload_v1 = _quiz_payload(kp["kp_id"], "第一版题目内容哪项正确？")
    cand_v1, gen_id, root_id = _make_candidate(student_id, payload_v1)
    out1 = _approve_and_publish(headers, cand_v1)
    qid = out1["question_id"]

    # 基于已发布候选创建新版本快照
    with SessionLocal() as db:
        old = db.get(QuestionCandidate, cand_v1)
        v2 = create_next_version(db, old, _quiz_payload(kp["kp_id"], "第二版修订题目内容哪项正确？"))
        assert v2.version == 2 and v2.root_id == root_id and v2.parent_candidate_id == cand_v1
        assert v2.status == CANDIDATE_GENERATED
        v2_id = v2.id
        # 模拟第二版通过自动校验进入待审核
        v2.status = CANDIDATE_VALIDATED
        v2.validation_json = json.dumps({"checks": {"schema": {"passed": True}}, "reasons": []}, ensure_ascii=False)
        db.commit()

    out2 = _approve_and_publish(headers, v2_id)
    assert out2["question_id"] == qid  # 更新同一道正式题目
    assert out2["version"] == 2
    with SessionLocal() as db:
        q = db.get(Question, qid)
        assert q.version == 2 and q.candidate_id == v2_id and q.source == "ai"
        assert q.stem == "第二版修订题目内容哪项正确？"
        old = db.get(QuestionCandidate, cand_v1)
        assert old.status == CANDIDATE_PUBLISHED and old.version == 1
        assert old.question_id == qid  # 旧版本快照与审核记录保留可追溯

    detail = client.get(f"/api/v1/admin/question-candidates/{v2_id}", headers=headers)
    assert detail.status_code == 200
    chain = detail.json()["version_chain"]
    assert [x["version"] for x in chain] == [1, 2]
    assert chain[1]["is_current"] is True and chain[0]["published_at"]
