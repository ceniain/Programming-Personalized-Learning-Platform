"""智能出题阶段一：数据模型、请求解析、SSE 流水线骨架与访问控制。"""

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import inspect

from app.db.session import SessionLocal, engine
from app.main import app
from app.models.question import Question
from app.models.question_generation import QuestionCandidate, QuestionGeneration
from app.services.question_gen import pipeline
from app.services.question_gen.parser import course_language
from app.services.question_gen.schemas import GenerateRequest

client = TestClient(app)


def _register(c: TestClient, prefix: str, password: str = "abc12345") -> str:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    r = c.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return email


def _csrf(c: TestClient) -> dict:
    return {"X-CSRF-Token": c.cookies.get("csrf_token") or ""}


def _context(c: TestClient) -> dict:
    r = c.get("/api/v1/student/questions/generate/context")
    assert r.status_code == 200, r.text
    return r.json()


def _quiz_course(ctx: dict) -> dict:
    courses = [x for x in ctx["courses"] if x["kps"]]
    assert courses, "测试库缺少课程知识点数据"
    # 优先选非网络方向，覆盖编程题入口；若不存在则取任意有知识点的方向
    for course in courses:
        if course["code"] == "python" or course["question_types"] == ["quiz", "code"]:
            return course
    return courses[0]


def _parse_sse(text: str) -> list:
    events = []
    for line in text.splitlines():
        if not line.startswith("data: "):
            continue
        payload = line[len("data: "):].strip()
        if payload == "[DONE]":
            continue
        events.append(json.loads(payload))
    return events


def _fake_candidates(ctx, chunks, feedback=None):
    kp_id = ctx["kp"]["id"]
    return [
        {
            "type": "quiz",
            "kp_id": kp_id,
            "difficulty": 2,
            "stem": "关于该知识点的说法哪项正确？",
            "options": ["A选项", "B选项", "C选项", "D选项"],
            "answer": "A",
            "explanation": "依据课程资料，A 项表述正确。",
        },
        {
            "type": "quiz",
            "kp_id": kp_id,
            "difficulty": 2,
            "stem": "另一道候选题目？",
            "options": ["A选项", "B选项", "C选项", "D选项"],
            "answer": "B",
            "explanation": "该候选会被校验拒绝。",
        },
    ]


def _fake_validate_pass_first(candidates, ctx, chunks, db):
    return [
        {"candidate": candidates[0], "passed": True, "checks": {"schema": {"passed": True}}, "reasons": []},
        {"candidate": candidates[1], "passed": False, "checks": {"dedupe": {"passed": False, "reason": "重复题干"}}, "reasons": ["重复题干"]},
    ]


def _fake_retrieve_ok(ctx):
    return {
        "query": "测试查询",
        "chunks": [{"chunk_db_id": 1, "source": "课程文档", "content": "知识点讲解内容", "similarity": 0.8}],
        "citations": [{"chunk_id": 1, "source": "课程文档", "content": "知识点讲解内容", "similarity": 0.8, "score": 0.8}],
        "max_similarity": 0.8,
    }


def _post_stream(c: TestClient, payload: dict, headers: dict) -> tuple[int, list]:
    with c.stream("POST", "/api/v1/student/questions/generate", json=payload, headers=headers) as r:
        body = r.read().decode("utf-8")
        return r.status_code, _parse_sse(body)


# ---------- Task 1.1 数据模型与迁移 ----------

def test_question_generation_schema():
    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("questions")}
    assert {"source", "generation_id", "candidate_id", "version"} <= cols
    assert insp.has_table("ai_question_generations")
    assert insp.has_table("ai_question_candidates")
    gen_cols = {c["name"] for c in insp.get_columns("ai_question_generations")}
    assert {
        "id", "user_id", "mode", "course_id", "kp_id", "request_json", "status",
        "trace_json", "question_ids_json", "duration_ms", "created_at",
    } <= gen_cols
    cand_cols = {c["name"] for c in insp.get_columns("ai_question_candidates")}
    assert {
        "id", "generation_id", "user_id", "course_id", "kp_id", "question_type", "language",
        "difficulty", "payload_json", "status", "version", "root_id", "parent_candidate_id",
        "validation_json", "review_json", "question_id", "created_at", "updated_at", "published_at",
    } <= cand_cols


# ---------- Task 1.2 请求校验与上下文解析 ----------

def test_generate_request_validation():
    ok = GenerateRequest(mode="request", course_id=1, kp_id=1, question_type="quiz", count=2)
    assert ok.count == 2
    with pytest.raises(ValidationError):
        GenerateRequest(mode="request", course_id=1, question_type="quiz")
    with pytest.raises(ValidationError):
        GenerateRequest(mode="example", course_id=1, question_type="quiz")
    with pytest.raises(ValidationError):
        GenerateRequest(mode="request", course_id=1, kp_id=1, question_type="quiz", count=4)
    with pytest.raises(ValidationError):
        GenerateRequest(
            mode="request",
            course_id=1,
            kp_id=1,
            question_type="quiz",
            user_request="x" * 501,
        )


def test_course_language_mapping():
    assert course_language("python", "python") == "python"
    assert course_language("c", "c") == "cpp"
    assert course_language("ds", "c") == "c"
    assert course_language("ds", "cpp") == "cpp"
    assert course_language("net", "c") is None


def test_generate_context_requires_auth_and_returns_options():
    assert TestClient(app).get("/api/v1/student/questions/generate/context").status_code == 401
    c = TestClient(app)
    _register(c, "qgen_ctx")
    data = _context(c)
    assert data["courses"]
    course = _quiz_course(data)
    assert course["kps"] and course["question_types"]
    assert "quiz" in course["question_types"]
    assert isinstance(data["weak_kps"], list)


# ---------- Task 1.3 SSE 流水线骨架与接口 ----------

def test_generate_stream_skeleton_and_candidate_states(monkeypatch):
    c = TestClient(app)
    _register(c, "qgen_stream")
    course = _quiz_course(_context(c))
    kp = course["kps"][0]
    payload = {
        "mode": "request",
        "course_id": course["id"],
        "kp_id": kp["id"],
        "question_type": "quiz",
        "count": 2,
        "user_request": "基础练习",
    }
    monkeypatch.setattr(pipeline, "_retrieve_chunks", _fake_retrieve_ok)
    monkeypatch.setattr(pipeline, "_generate_candidates", _fake_candidates)
    monkeypatch.setattr(pipeline, "_validate_candidates", _fake_validate_pass_first)

    with SessionLocal() as db:
        questions_before = db.query(Question).count()

    status, events = _post_stream(c, payload, _csrf(c))
    assert status == 200, events
    node_events = [e for e in events if e.get("type") == "node"]
    node_names = []
    for e in node_events:
        if e["node"] not in node_names:
            node_names.append(e["node"])
    assert node_names == ["IntentParser", "Retriever", "Generator", "QualityValidator", "CodeVerifier", "Persist"]
    assert any(e["status"] == "running" for e in node_events)
    assert any(e["status"] == "skipped" and e["node"] == "CodeVerifier" for e in node_events)
    result = next(e for e in events if e.get("type") == "result")
    assert result["status"] == "generated"
    assert result["lifecycle"]["generated"] is True
    assert result["lifecycle"]["validated"] == 1
    assert result["lifecycle"]["published"] == 0
    assert len(result["candidates"]) == 2
    statuses = {x["status"] for x in result["candidates"]}
    assert statuses == {"validated", "rejected"}
    assert result["rejected"] and result["rejected"][0]["reasons"] == ["重复题干"]
    trace_id = result["trace_id"]

    with SessionLocal() as db:
        gen = db.get(QuestionGeneration, trace_id)
        assert gen is not None and gen.status == "generated"
        assert gen.trace_json and json.loads(gen.trace_json)
        rows = db.query(QuestionCandidate).filter(QuestionCandidate.generation_id == trace_id).all()
        assert len(rows) == 2
        by_status = {r.status: r for r in rows}
        assert set(by_status) == {"validated", "rejected"}
        assert by_status["validated"].version == 1
        assert by_status["validated"].root_id == by_status["validated"].id
        assert by_status["validated"].question_id is None
        # validated 仅进入待审核队列，不能直接写入正式题库
        assert db.query(Question).count() == questions_before


def test_generate_retriever_miss_fails_without_candidates(monkeypatch):
    c = TestClient(app)
    _register(c, "qgen_miss")
    course = _quiz_course(_context(c))
    kp = course["kps"][0]
    payload = {"mode": "request", "course_id": course["id"], "kp_id": kp["id"], "question_type": "quiz"}

    def _empty(ctx):
        return {"query": "测试查询", "chunks": [], "citations": [], "max_similarity": 0.0}

    monkeypatch.setattr(pipeline, "_retrieve_chunks", _empty)
    status, events = _post_stream(c, payload, _csrf(c))
    assert status == 200
    result = next(e for e in events if e.get("type") == "result")
    assert result["status"] == "failed"
    assert result["candidates"] == []
    nodes = [e for e in events if e.get("type") == "node"]
    retriever_events = [e for e in nodes if e["node"] == "Retriever"]
    assert any(e["status"] == "failed" for e in retriever_events)
    assert any(e["status"] == "skipped" for e in nodes if e["node"] == "Generator")
    with SessionLocal() as db:
        gen = db.get(QuestionGeneration, result["trace_id"])
        assert gen.status == "failed"
        assert db.query(QuestionCandidate).filter(QuestionCandidate.generation_id == gen.id).count() == 0


def test_generate_access_control_and_trace_isolation(monkeypatch):
    monkeypatch.setattr(pipeline, "_retrieve_chunks", _fake_retrieve_ok)
    monkeypatch.setattr(pipeline, "_generate_candidates", _fake_candidates)
    monkeypatch.setattr(pipeline, "_validate_candidates", _fake_validate_pass_first)

    anon = TestClient(app)
    course = _quiz_course(_context_with_new_user("qgen_ctx2"))
    payload = {"mode": "request", "course_id": course["id"], "kp_id": course["kps"][0]["id"], "question_type": "quiz"}
    assert anon.post("/api/v1/student/questions/generate", json=payload).status_code == 401

    c1 = TestClient(app)
    _register(c1, "qgen_a")
    assert c1.post("/api/v1/student/questions/generate", json=payload).status_code == 403  # 缺 CSRF
    status, events = _post_stream(c1, payload, _csrf(c1))
    assert status == 200
    trace_id = next(e for e in events if e.get("type") == "result")["trace_id"]

    c2 = TestClient(app)
    _register(c2, "qgen_b")
    traces = c2.get("/api/v1/student/questions/generate/traces")
    assert traces.status_code == 200
    assert all(t["id"] != trace_id for t in traces.json())
    assert c2.get(f"/api/v1/student/questions/generate/traces/{trace_id}").status_code == 403
    assert c2.get("/api/v1/student/questions/generate/traces/99999999").status_code == 404

    mine = c1.get("/api/v1/student/questions/generate/traces")
    assert mine.status_code == 200 and any(t["id"] == trace_id for t in mine.json())
    detail = c1.get(f"/api/v1/student/questions/generate/traces/{trace_id}")
    assert detail.status_code == 200
    data = detail.json()
    assert data["status"] == "generated" and data["trace"] and data["candidates"]


def _context_with_new_user(prefix: str) -> dict:
    c = TestClient(app)
    _register(c, prefix)
    return _context(c)


def test_generate_rate_limit(monkeypatch):
    monkeypatch.setattr(pipeline, "_retrieve_chunks", _fake_retrieve_ok)
    monkeypatch.setattr(pipeline, "_generate_candidates", _fake_candidates)
    monkeypatch.setattr(pipeline, "_validate_candidates", _fake_validate_pass_first)
    c = TestClient(app)
    _register(c, "qgen_limit")
    h = _csrf(c)
    course = _quiz_course(_context(c))
    payload = {"mode": "request", "course_id": course["id"], "kp_id": course["kps"][0]["id"], "question_type": "quiz"}
    for _ in range(5):
        status, _events = _post_stream(c, payload, h)
        assert status == 200
    status, _events = _post_stream(c, payload, h)
    assert status == 429
