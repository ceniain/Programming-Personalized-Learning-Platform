"""阶段四测试：沙箱执行（Python/C）、BKT、SM-2、/code/run 接口。"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.profile.bkt import bkt_update
from app.services.profile.sm2 import sm2_update
from app.services.sandbox import executor

client = TestClient(app)


# ---------- 沙箱：Python ----------

def test_python_run_ok():
    r = executor.run_code("python", "print('hello')")
    assert "hello" in r["stdout"]
    assert r["passed"] is True


def test_python_error():
    r = executor.run_code("python", "print(1/0)")
    assert r["stderr"]
    assert r["passed"] is False


def test_python_testcases():
    code = "x = int(input())\nprint(x * 2)"
    r = executor.run_code("python", code, [{"input": "5\n", "expected": "10"}])
    assert r["passed"] is True


# ---------- 沙箱：C ----------

def test_c_compile_and_run():
    code = '#include <stdio.h>\nint main(){ printf("hi"); return 0; }'
    r = executor.run_code("c", code)
    assert "hi" in r["stdout"]
    assert r["passed"] is True


def test_c_compile_error():
    code = "int main(){ return 0 }"
    r = executor.run_code("c", code)
    assert r["compile_error"] is True
    assert r["passed"] is False


# ---------- BKT ----------

def test_bkt_correct_increases():
    assert bkt_update(0.3, True) > 0.3


def test_bkt_wrong_lower_than_correct():
    p_correct = bkt_update(0.3, True)
    p_wrong = bkt_update(0.3, False)
    assert p_wrong < p_correct


# ---------- SM-2 ----------

def test_sm2_interval_grows():
    _, i1, _ = sm2_update(2.5, 0, 5)
    _, i2, _ = sm2_update(2.5, 1, 5)
    _, i3, _ = sm2_update(2.5, 6, 5)
    assert i1 == 1
    assert i2 == 6
    assert i3 == 15


def test_sm2_fail_resets():
    _, i, days = sm2_update(2.5, 15, 2)
    assert i == 1
    assert days == 1


# ---------- /code/run 接口 ----------

def test_code_run_api():
    email = "stage4_student@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "123456"})
    if r.status_code != 200:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "123456"})
    token = r.json()["access_token"]

    r = client.post(
        "/api/v1/code/run",
        headers={"Authorization": f"Bearer {token}"},
        json={"language": "python", "code": "print('ok')"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["passed"] is True
