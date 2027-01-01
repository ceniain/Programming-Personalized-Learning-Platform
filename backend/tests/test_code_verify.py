"""V1.13 代码沙箱验证服务单测：提取、验证、缓存、超时/繁忙降级。"""

from app.services.agents import code_verify


def setup_function(_):
    code_verify.clear_cache()


def test_extract_code_blocks():
    text = "先看这段：\n```python\nprint(1)\n```\n然后改：\n```c\nint main(){return 0;}\n```"
    blocks = code_verify.extract_code_blocks(text)
    assert len(blocks) == 2
    assert blocks[0]["language"] == "python" and "print(1)" in blocks[0]["code"]
    assert blocks[1]["language"] == "c"
    assert code_verify.extract_code_blocks("没有代码") == []
    # 无语言标签时使用提示语言
    assert code_verify.extract_code_blocks("```\nprint(1)\n```", "python")[0]["language"] == "python"


def test_verify_python_pass_and_fail():
    ok = code_verify.verify_block("python", "print(1 + 1)")
    assert ok["status"] == "passed", ok
    bad = code_verify.verify_block("python", "def f(:\n    pass")
    assert bad["status"] == "failed", bad
    runtime = code_verify.verify_block("python", "x = 1 / 0")
    assert runtime["status"] == "failed", runtime


def test_verify_python_missing_input_not_failed():
    res = code_verify.verify_block("python", "x = input()\nprint(x)")
    assert res["status"] == "skipped", res


def test_verify_c_syntax_and_run():
    ok = code_verify.verify_block("c", "int main(){return 0;}")
    assert ok["status"] == "passed", ok
    syntax_only = code_verify.verify_block("c", "int add(int a, int b){return a + b;}")
    assert syntax_only["status"] == "syntax_ok", syntax_only
    bad = code_verify.verify_block("c", "int main(){ return ; }")
    assert bad["status"] == "failed", bad


def test_cache_hit_avoids_second_sandbox_call(monkeypatch):
    calls = {"n": 0}
    real = code_verify.executor.run_code

    def counted(*args, **kwargs):
        calls["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(code_verify.executor, "run_code", counted)
    code = "print('cache-test-1')"
    r1 = code_verify.verify_block("python", code)
    r2 = code_verify.verify_block("python", code)
    assert r1["status"] == "passed" and r2["status"] == "passed"
    assert r2.get("cached") is True
    assert calls["n"] == 1


def test_busy_and_timeout_degrade(monkeypatch):
    class FakeSem:
        def acquire(self, timeout=None):
            return False

        def release(self):
            pass

    monkeypatch.setattr(code_verify, "_SEM", FakeSem())
    busy = code_verify.verify_block("python", "print('busy-test')")
    assert busy["status"] == "busy"

    # 恢复信号量后模拟超时输出
    monkeypatch.setattr(code_verify, "_SEM", __import__("threading").BoundedSemaphore(2))
    monkeypatch.setattr(
        code_verify.executor,
        "run_code",
        lambda *a, **k: {"stderr": "运行超时（超过 3 秒）", "stdout": "", "duration": 3.0},
    )
    timeout = code_verify.verify_block("python", "print('timeout-test')")
    assert timeout["status"] == "timeout"


def test_verify_answer_strict_vs_lenient():
    text = "修复如下：\n```python\ndef f(:\n    pass\n```"
    strict = code_verify.verify_answer(text, "python", strict=True)
    assert strict["failed"] is True
    assert "未通过" in strict["text"]
    assert strict["checks"][0]["status"] == "failed"
    lenient = code_verify.verify_answer(text, "python", strict=False)
    assert lenient["failed"] is False
    assert "未通过" in lenient["text"]


def test_verify_answer_no_code_blocks():
    res = code_verify.verify_answer("这是一段纯文字回答", "python", strict=True)
    assert res["checks"] == [] and res["failed"] is False
    assert res["text"] == "这是一段纯文字回答"


def test_guardian_lenient_only_annotates():
    from app.services.agents import guardian

    res = guardian.guardian(
        {
            "draft_answer": "示例：\n```python\ndef f(:\n    pass\n```",
            "retrieved_chunks": [],
            "verify_mode": "lenient",
            "code_language_hint": "python",
        }
    )
    assert res["guard_result"] == "passed"
    assert "未通过" in res["final_answer"]
    assert res["code_checks"][0]["status"] == "failed"


def test_analyze_strict_retries_once(monkeypatch):
    from app.services.agents import analyze

    code_verify.clear_cache()
    calls = {"n": 0}

    def fake_chat(messages):
        calls["n"] += 1
        if calls["n"] == 1:
            return "修复如下：\n```python\ndef f(:\n    pass\n```"
        return "修复如下：\n```python\nprint(1 + 1)\n```"

    monkeypatch.setattr(analyze, "_retrieve", lambda *a, **k: [])
    monkeypatch.setattr(analyze.router, "route", lambda state: {"intent": "code"})
    monkeypatch.setattr(analyze.llm, "chat", fake_chat)
    res = analyze.analyze_code_error("x = 1", "帮我分析错误", language="python")
    assert calls["n"] == 2
    assert res["guard"] == "passed"
    assert res["code_checks"][0]["status"] == "passed"
    assert "已通过 Python 沙箱验证" in res["feedback"]


def test_analyze_degrade_when_verify_busy(monkeypatch):
    from app.services.agents import analyze, code_verify as cv

    calls = {"n": 0}

    def fake_chat(messages):
        calls["n"] += 1
        return "修复如下：\n```python\nprint(1)\n```"

    monkeypatch.setattr(analyze, "_retrieve", lambda *a, **k: [])
    monkeypatch.setattr(analyze.router, "route", lambda state: {"intent": "code"})
    monkeypatch.setattr(analyze.llm, "chat", fake_chat)
    monkeypatch.setattr(
        cv,
        "verify_answer",
        lambda *a, **k: {
            "text": "修复如下：\n```python\nprint(1)\n```\n> 沙箱验证：验证服务繁忙，已跳过",
            "checks": [{"language": "python", "status": "busy", "message": "繁忙", "duration": 0}],
            "failed": False,
        },
    )
    res = analyze.analyze_code_error("x = 1", "帮我分析错误", language="python")
    assert calls["n"] == 1  # 繁忙降级不触发重试
    assert res["guard"] == "passed"
    assert res["code_checks"][0]["status"] == "busy"


def test_chat_async_verification_writes_and_polls():
    import json

    from fastapi.testclient import TestClient

    from app.db.session import SessionLocal
    from app.main import app
    from app.models.log import QaLog
    from app.models.user import User

    client = TestClient(app)
    email = "v113_verify_student@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    if r.status_code != 200:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    token = r.json()["access_token"]

    db = SessionLocal()
    user = db.query(User).filter(User.email == email).first()
    log = QaLog(
        user_id=user.id,
        question="测试异步验证",
        answer="```python\nprint(1)\n```",
        guard_result="passed",
        context_meta=json.dumps({"history_rounds": 0}),
    )
    db.add(log)
    db.commit()
    log_id = log.id
    db.close()

    # 未验证时轮询为 pending
    r = client.get(f"/api/v1/chat/verify/{log_id}", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["status"] == "pending"

    # 执行异步验证任务后写入 code_checks
    code_verify.clear_cache()
    checks = code_verify.run_chat_verification(log_id, "```python\nprint(1)\n```", "python")
    assert checks and checks[0]["status"] == "passed"

    r = client.get(f"/api/v1/chat/verify/{log_id}", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "done"
    assert data["code_checks"][0]["status"] == "passed"

    # 其他用户越权访问 403
    r2 = client.post("/api/v1/auth/register", json={"email": "v113_other@example.com", "password": "abc12345"})
    if r2.status_code != 200:
        r2 = client.post("/api/v1/auth/login", json={"email": "v113_other@example.com", "password": "abc12345"})
    other = r2.json()["access_token"]
    r = client.get(f"/api/v1/chat/verify/{log_id}", headers={"Authorization": f"Bearer {other}"})
    assert r.status_code == 403
