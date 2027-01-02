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
from app.services.question_gen import code_verifier, dedupe, generator, pipeline, question_guardian, retriever, validator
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
    out = [
        {"candidate": candidates[0], "passed": True, "checks": {"schema": {"passed": True}}, "reasons": []},
    ]
    for cand in candidates[1:]:
        out.append(
            {"candidate": cand, "passed": False, "checks": {"dedupe": {"passed": False, "reason": "重复题干"}}, "reasons": ["重复题干"]}
        )
    return out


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
    # 初始 1 通过 1 拒绝；拒绝候选触发最多 1 次修复重试，重试通过后最终 2 道全部 validated
    assert result["lifecycle"]["validated"] == 2
    assert result["lifecycle"]["published"] == 0
    assert len(result["candidates"]) == 2
    statuses = {x["status"] for x in result["candidates"]}
    assert statuses == {"validated"}
    # 校验通过的候选直接下发可见题面预览，但不泄露答案、解析、参考解与隐藏测试数据
    for cand in result["candidates"]:
        prev = cand["payload_preview"]
        assert prev["stem"] and prev["options"]
        assert "answer" not in prev and "explanation" not in prev
        assert "reference_code" not in prev and "test_cases" not in prev
    assert any(e.get("status") == "retrying" and e.get("attempt") == 2 for e in node_events)
    trace_id = result["trace_id"]

    with SessionLocal() as db:
        gen = db.get(QuestionGeneration, trace_id)
        assert gen is not None and gen.status == "generated"
        assert gen.trace_json and json.loads(gen.trace_json)
        rows = db.query(QuestionCandidate).filter(QuestionCandidate.generation_id == trace_id).all()
        assert len(rows) == 2
        by_status = {r.status: r for r in rows}
        assert set(by_status) == {"validated"}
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


# ---------- 阶段二：生成、校验、RAG、Guardian、沙箱与修复上限 ----------

def _ctx_quiz(**over) -> dict:
    ctx = {
        "mode": "request",
        "user_id": 1,
        "course": {"id": 1, "name": "Python程序设计", "code": "python"},
        "kp": {"id": 10, "name": "循环结构", "summary": "for/while 循环", "difficulty": 2},
        "course_language": "python",
        "language": None,
        "question_type": "quiz",
        "difficulty": 2,
        "count": 1,
        "user_request": None,
        "base_question": None,
        "base_stem": None,
        "variant_axes": [],
        "weak_kp_ids": [],
        "kp_name": "循环结构",
    }
    ctx.update(over)
    return ctx


def _valid_quiz(**over) -> dict:
    cand = {
        "type": "quiz",
        "kp_id": 10,
        "difficulty": 2,
        "stem": "关于 for 循环执行次数的说法，哪项正确？",
        "options": ["range(3) 执行 3 次", "range(3) 执行 2 次", "range(3) 执行 4 次", "range(3) 不执行"],
        "answer": "A",
        "explanation": "range(3) 生成 0、1、2，共执行 3 次。",
    }
    cand.update(over)
    return cand


def _valid_code(**over) -> dict:
    cand = {
        "type": "code",
        "kp_id": 10,
        "difficulty": 2,
        "title": "数组求和",
        "stem": "给定整数数组，返回所有元素之和，空数组返回 0。",
        "language": "python",
        "starter_code": "def sum_list(nums):\n    pass",
        "reference_code": "def sum_list(nums):\n    return sum(nums)",
        "test_cases": [
            {"args": [[], ], "expected": 0},
            {"args": [[5]], "expected": 5},
            {"args": [[1, 2, 3]], "expected": 6},
        ],
        "explanation": "直接求和。",
    }
    cand.update(over)
    return cand


def test_generator_prompt_normalize_and_errors(monkeypatch):
    captured = {}

    def fake_chat_json(messages, temperature=0.1):
        captured["messages"] = messages
        return {
            "questions": [
                _valid_quiz(type="code", language="c"),  # 概念请求下被规范化为 quiz
                _valid_quiz(stem="第二道题应该被数量裁剪掉"),
            ]
        }

    monkeypatch.setattr(generator.llm, "chat_json", fake_chat_json)
    ctx = _ctx_quiz(
        mode="example",
        base_stem="计算 1+2 的和是多少？",
        variant_axes=["data"],
        user_request="换一组数据",
        count=1,
    )
    chunks = [{"source": "循环讲义", "content": "for 循环按次数执行"}]
    cands = generator.generate_candidates(ctx, chunks, feedback="上次解析与答案矛盾")
    assert len(cands) == 1
    assert cands[0]["kp_id"] == 10 and cands[0]["type"] == "quiz" and "language" not in cands[0]
    prompt = "\n".join(m["content"] for m in captured["messages"])
    for token in ("循环结构", "循环讲义", "换一组数据", "更换数据", "计算 1+2", "上次解析与答案矛盾", "kp_id=10"):
        assert token in prompt

    monkeypatch.setattr(generator.llm, "chat_json", lambda messages, temperature=0.1: {})
    with pytest.raises(generator.GenerationError):
        generator.generate_candidates(ctx, chunks)


def test_cpp_code_candidate_headers_and_cpp_prompt():
    from app.services.question_gen.generator import normalize_candidates
    from app.services.question_gen.prompts import build_generation_messages

    ctx = {
        "count": 1,
        "question_type": "code",
        "language": "cpp",
        "difficulty": 2,
        "course": {"name": "C语言程序设计"},
        "kp": {"id": 7, "name": "数组与指针", "summary": "指针与数组"},
    }
    raw = [
        {
            "type": "code",
            "stem": "实现数组原地去重并返回新长度",
            "starter_code": "int removeDuplicates(int* nums, int numsSize) {\n}",
            "reference_code": "int removeDuplicates(int* nums, int numsSize) { return numsSize; }",
            "test_cases": [
                {"args": [[1, 1, 2], 3], "expected": 2},
                {"args": [[], 0], "expected": 0},
                {"args": [[5], 1], "expected": 1},
            ],
        }
    ]
    out = normalize_candidates(raw, ctx)[0]
    assert "#include <bits/stdc++.h>" in out["starter_code"]
    assert "using namespace std;" in out["starter_code"]
    assert "#include <bits/stdc++.h>" in out["reference_code"]

    messages = build_generation_messages(ctx, [{"source": "教材", "content": "指针与数组"}])
    system_prompt = messages[0]["content"]
    assert "args 参数数组" in system_prompt
    assert "mutate" in system_prompt


def test_dedupe_numeric_variant_detection():
    assert dedupe.is_numeric_only_variant("计算 1+2 的值", "计算 3+4 的值") is True
    assert dedupe.is_numeric_only_variant("计算 1+2 的值", "循环输出 1 到 10 的和") is False
    assert dedupe.normalize_stem("  Hello   World ") == "hello world"
    assert dedupe.jaccard("循环输出自然数", "循环输出自然数") == 1.0


def test_retriever_citations_and_miss(monkeypatch):
    ctx = _ctx_quiz(user_request="考循环")
    monkeypatch.setattr(
        retriever,
        "retrieve_chunks",
        lambda query, course_id, top_k=4: (
            [{"chunk_db_id": 7, "source": "讲义.pdf", "content": "循环内容", "similarity": 0.83, "keyword_coverage": 0.5, "score": 0.73}],
            0.83,
        ),
    )
    res = retriever.retrieve_for_generation(ctx)
    assert res["citations"][0]["source"] == "讲义.pdf"
    assert res["citations"][0]["similarity"] == 0.83
    assert res["max_similarity"] == 0.83
    assert "循环内容" in res["citations"][0]["content"]

    monkeypatch.setattr(retriever, "retrieve_chunks", lambda query, course_id, top_k=4: ([], 0.31))
    miss = retriever.retrieve_for_generation(ctx)
    assert miss["chunks"] == [] and miss["citations"] == []


def test_question_guardian_pass_fail_and_error(monkeypatch):
    chunks = [{"source": "讲义", "content": "range(3) 产生 0,1,2"}]
    cand = _valid_quiz()
    monkeypatch.setattr(question_guardian.llm, "chat_json", lambda messages, temperature=0.0: {"consistent": True, "reason": "一致"})
    assert question_guardian.guard_candidate(cand, chunks)["passed"] is True

    monkeypatch.setattr(question_guardian.llm, "chat_json", lambda messages, temperature=0.0: {"consistent": False, "reason": "解析与答案矛盾"})
    bad = question_guardian.guard_candidate(cand, chunks)
    assert bad["passed"] is False and "矛盾" in bad["reason"]

    def _boom(messages, temperature=0.0):
        raise RuntimeError("timeout")

    monkeypatch.setattr(question_guardian.llm, "chat_json", _boom)
    err = question_guardian.guard_candidate(cand, chunks)
    assert err["passed"] is False and "Guardian 校验异常" in err["reason"]

    empty = question_guardian.guard_candidate(cand, [])
    assert empty["passed"] is False


def test_validator_accepts_valid_quiz_and_rejects_bad_cases(monkeypatch):
    chunks = [{"source": "讲义", "content": "range(3) 产生 0,1,2"}]
    monkeypatch.setattr(validator, "find_duplicate", lambda db, course_id, stem: (False, 0.1, ""))
    monkeypatch.setattr(validator, "guard_candidate", lambda cand, ch: {"passed": True, "reason": "一致"})
    res = validator.validate_candidate(_valid_quiz(), _ctx_quiz(), chunks, None)
    assert res["passed"] is True
    assert {"schema", "kp", "difficulty", "dedupe", "variant", "rag", "guardian"} <= set(res["checks"])

    bad_opts = validator.validate_candidate(_valid_quiz(options=["相同", "相同", "C", "D"]), _ctx_quiz(), chunks, None)
    assert bad_opts["passed"] is False and "4 个" in " ".join(bad_opts["reasons"])

    bad_answer = validator.validate_candidate(_valid_quiz(answer="E"), _ctx_quiz(), chunks, None)
    assert bad_answer["passed"] is False and "A/B/C/D" in " ".join(bad_answer["reasons"])

    bad_kp = validator.validate_candidate(_valid_quiz(kp_id=99), _ctx_quiz(), chunks, None)
    assert bad_kp["passed"] is False and bad_kp["checks"]["kp"]["passed"] is False

    monkeypatch.setattr(validator, "find_duplicate", lambda db, course_id, stem: (True, 0.95, "与题库已有题目（ID 1）相似度 0.95，疑似重复"))
    dup = validator.validate_candidate(_valid_quiz(), _ctx_quiz(), chunks, None)
    assert dup["passed"] is False and "疑似重复" in " ".join(dup["reasons"])

    monkeypatch.setattr(validator, "find_duplicate", lambda db, course_id, stem: (False, 0.1, ""))
    monkeypatch.setattr(validator, "guard_candidate", lambda cand, ch: {"passed": False, "reason": "解析与答案矛盾"})
    guard_fail = validator.validate_candidate(_valid_quiz(), _ctx_quiz(), chunks, None)
    assert guard_fail["passed"] is False and "解析与答案矛盾" in " ".join(guard_fail["reasons"])

    # 无 RAG 依据：直接失败且不调用 Guardian
    monkeypatch.setattr(validator, "guard_candidate", lambda cand, ch: (_ for _ in ()).throw(AssertionError("不应调用 Guardian")))
    no_rag = validator.validate_candidate(_valid_quiz(), _ctx_quiz(), [], None)
    assert no_rag["passed"] is False and no_rag["checks"]["rag"]["passed"] is False

    # 例题变式只改数字：无效变式
    monkeypatch.setattr(validator, "guard_candidate", lambda cand, ch: {"passed": True, "reason": "一致"})
    ctx_ex = _ctx_quiz(mode="example", base_stem="计算 1+2 的值是多少？")
    numeric_only = validator.validate_candidate(_valid_quiz(stem="计算 3+4 的值是多少？"), ctx_ex, chunks, None)
    assert numeric_only["passed"] is False and numeric_only["checks"]["variant"]["passed"] is False


def test_validator_code_shape(monkeypatch):
    chunks = [{"source": "讲义", "content": "数组求和"}]
    monkeypatch.setattr(validator, "find_duplicate", lambda db, course_id, stem: (False, 0.1, ""))
    monkeypatch.setattr(validator, "guard_candidate", lambda cand, ch: {"passed": True, "reason": "一致"})
    ctx_code = _ctx_quiz(question_type="code", language="python")
    res = validator.validate_candidate(_valid_code(), ctx_code, chunks, None)
    assert res["passed"] is True

    bad_lang = validator.validate_candidate(_valid_code(language="c"), ctx_code, chunks, None)
    assert bad_lang["passed"] is False and "python" in " ".join(bad_lang["reasons"])

    fewer_cases = validator.validate_candidate(_valid_code(test_cases=_valid_code()["test_cases"][:2]), ctx_code, chunks, None)
    assert fewer_cases["passed"] is False and "不足 3 条" in " ".join(fewer_cases["reasons"])

    no_boundary = _valid_code(
        test_cases=[
            {"args": [[2, 3]], "expected": 5},
            {"args": [[4, 5]], "expected": 9},
            {"args": [[6, 7]], "expected": 13},
        ]
    )
    res_nb = validator.validate_candidate(no_boundary, ctx_code, chunks, None)
    assert res_nb["passed"] is False and "边界用例" in " ".join(res_nb["reasons"])


def test_code_verifier_sandbox(monkeypatch):
    calls = []

    def fake_run_code(language, code, test_cases=None, timeout=None, entry=None, stdin=None, starter_code=None):
        calls.append({"language": language, "code": code, "test_cases": test_cases, "starter_code": starter_code})
        return {"passed": True, "passed_count": len(test_cases), "total": len(test_cases), "compile_error": False}

    monkeypatch.setattr(code_verifier.executor, "run_code", fake_run_code)
    cand = _valid_code()
    ok = code_verifier.verify_code_candidate(cand, "python")
    assert ok["passed"] is True and ok["passed_count"] == 3 and ok["total"] == 3
    assert calls and calls[0]["language"] == "python" and calls[0]["starter_code"] == cand["starter_code"]

    monkeypatch.setattr(
        code_verifier.executor,
        "run_code",
        lambda **kw: {"passed": False, "passed_count": 1, "total": 3, "compile_error": False},
    )
    failed = code_verifier.verify_code_candidate(cand, "python")
    assert failed["passed"] is False and "1/3" in failed["reason"]

    monkeypatch.setattr(
        code_verifier.executor,
        "run_code",
        lambda **kw: {"passed": False, "passed_count": 0, "total": 3, "compile_error": True},
    )
    compile_fail = code_verifier.verify_code_candidate(cand, "python")
    assert compile_fail["passed"] is False and "编译失败" in compile_fail["reason"]

    fewer = code_verifier.verify_code_candidate(_valid_code(test_cases=_valid_code()["test_cases"][:2]), "python")
    assert fewer["passed"] is False and "不足 3 条" in fewer["reason"]

    bad_lang = code_verifier.verify_code_candidate(cand, "java")
    assert bad_lang["passed"] is False and "不支持" in bad_lang["reason"]


def test_pipeline_repair_limit_and_rejected_result(monkeypatch):
    c = TestClient(app)
    _register(c, "qgen_repair_fail")
    course = _quiz_course(_context(c))
    kp = course["kps"][0]
    payload = {"mode": "request", "course_id": course["id"], "kp_id": kp["id"], "question_type": "quiz"}
    calls = []

    def gen_hook(ctx, chunks, feedback=None):
        calls.append(feedback)
        return [_valid_quiz(kp_id=kp["id"], stem="一道会被拒绝的题目？")]

    def validate_hook(candidates, ctx, chunks, db):
        return [
            {
                "candidate": candidates[0],
                "passed": False,
                "checks": {"guardian": {"passed": False, "reason": "解析与答案矛盾"}},
                "reasons": ["解析与答案矛盾"],
            }
        ]

    monkeypatch.setattr(pipeline, "_retrieve_chunks", _fake_retrieve_ok)
    monkeypatch.setattr(pipeline, "_generate_candidates", gen_hook)
    monkeypatch.setattr(pipeline, "_validate_candidates", validate_hook)
    status, events = _post_stream(c, payload, _csrf(c))
    assert status == 200
    assert len(calls) == 2 and calls[0] is None and calls[1] and "解析与答案矛盾" in calls[1]
    result = next(e for e in events if e.get("type") == "result")
    assert result["status"] == "generated"  # 生成成功，但校验全部拒绝
    assert result["lifecycle"]["validated"] == 0
    assert [x["status"] for x in result["candidates"]] == ["rejected"]
    assert result["rejected"] and "解析与答案矛盾" in " ".join(result["rejected"][0]["reasons"])
    retry_events = [e for e in events if e.get("type") == "node" and e.get("status") == "retrying"]
    assert retry_events and retry_events[0]["attempt"] == 2
    with SessionLocal() as db:
        gen = db.get(QuestionGeneration, result["trace_id"])
        assert gen.status == "generated"
        rows = db.query(QuestionCandidate).filter(QuestionCandidate.generation_id == gen.id).all()
        assert len(rows) == 1 and rows[0].status == "rejected" and rows[0].question_id is None



