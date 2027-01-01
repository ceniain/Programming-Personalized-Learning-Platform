"""V1.13 学习行为分类规则单测（不依赖数据库与 LLM）。"""

from app.services.behavior import (
    advice_for,
    behavior_payload,
    classify_behavior,
    classify_error,
    code_diff_span,
)


def test_classify_error():
    assert classify_error("SyntaxError: invalid syntax", False, False) == "syntax"
    assert classify_error("", True, False) == "syntax"
    assert classify_error("ZeroDivisionError: division by zero", False, False) == "runtime"
    assert classify_error("", False, False, "judge") == "wrong_answer"
    assert classify_error("", False, True, "judge") == "passed"
    assert classify_error("", False, None, "free") == "free"


def test_code_diff_span():
    assert code_diff_span("print(1)", "print(1)") == 0.0
    assert code_diff_span(None, "print(1)") is None
    assert code_diff_span("print(1)", "print(123456789)") > 0.2


def test_classify_behavior_rules():
    # 首次 / 通过 / 自由运行正常
    assert classify_behavior(1, None, None, "wrong_answer", False) == "initial"
    assert classify_behavior(1, None, None, "passed", True) == "normal"
    assert classify_behavior(1, None, None, "free", None) == "normal"
    # 语法卡壳
    assert classify_behavior(2, 0.1, 30, "syntax", False) == "syntax"
    # 逻辑卡壳：连续运行且改动很小仍失败
    assert classify_behavior(2, 0.1, 40, "wrong_answer", False) == "logic"
    # 概念卡壳：连续运行、改动较大且错误类型未变化
    assert classify_behavior(2, 0.4, 40, "wrong_answer", False, prev_error_type="wrong_answer") == "concept"
    # 盲目试错：连续多次且改动跨度大或间隔很短
    assert classify_behavior(4, 0.6, 40, "wrong_answer", False) == "blind"
    assert classify_behavior(4, 0.3, 10, "runtime", False) == "blind"


def test_advice_and_payload():
    assert advice_for("logic")
    assert advice_for("unknown")
    p = behavior_payload("logic", 2, 0.1, 40.126)
    assert p["type"] == "logic" and p["label"] == "逻辑卡壳"
    assert p["elapsed_sec"] == 40.13


def test_code_run_behavior_and_student_behavior_api(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api.v1 import code as code_api
    from app.main import app

    import uuid

    monkeypatch.setattr(code_api, "_coach_explain", lambda *a, **k: "")
    client = TestClient(app)
    email = f"v113_behavior_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    if r.status_code != 200:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 第一次运行：运行异常 → 首次尝试
    r = client.post("/api/v1/code/run", headers=headers, json={"language": "python", "code": "x = 1 / 0\nprint(x)"})
    assert r.status_code == 200, r.text
    b1 = r.json()["behavior"]
    assert b1["run_seq"] == 1 and b1["type"] == "initial", b1

    # 第二次运行：几乎相同代码仍失败 → 逻辑卡壳
    r = client.post("/api/v1/code/run", headers=headers, json={"language": "python", "code": "x = 1 / 0\nprint(x) "})
    assert r.status_code == 200, r.text
    b2 = r.json()["behavior"]
    assert b2["run_seq"] == 2 and b2["type"] == "logic", b2

    # 语法错误 → 语法卡壳
    r = client.post("/api/v1/code/run", headers=headers, json={"language": "python", "code": "def f(:\n    pass"})
    assert r.status_code == 200, r.text
    assert r.json()["behavior"]["type"] == "syntax"

    # 行为汇总接口
    r = client.get("/api/v1/student/behavior", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["latest"]["behavior_type"] == "syntax"
    assert len(data["recent"]) >= 3
    assert any(s["type"] == "logic" and s["count"] >= 1 for s in data["stats"])
