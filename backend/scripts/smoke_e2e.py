"""前后端联调冒烟测试：启动后端服务，按真实 HTTP 链路走完学生端 + 管理员端主流程。

用法：python scripts/smoke_e2e.py
（脚本会自行在 127.0.0.1:8010 启动 uvicorn，测完自动关闭；若设置 BASE_URL 则直接测该地址）
"""

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent
PORT = 8010
BASE = os.environ.get("BASE_URL", f"http://127.0.0.1:{PORT}")

results: list[tuple[str, bool, str]] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    results.append((name, cond, detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


def start_server() -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(BACKEND_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        try:
            r = httpx.get(f"{BASE}/health", timeout=2)
            if r.status_code == 200:
                return proc
        except Exception:
            time.sleep(0.5)
    proc.terminate()
    raise RuntimeError("后端服务启动超时")


def main() -> int:
    proc = None
    if "BASE_URL" not in os.environ:
        proc = start_server()
    client = httpx.Client(base_url=BASE, timeout=120)
    try:
        # 1. 健康检查
        r = client.get("/health")
        check("健康检查 /health", r.status_code == 200 and r.json().get("status") == "ok", r.text[:80])

        # 2. 学生注册 + 登录
        email = f"smoke_{uuid.uuid4().hex[:8]}@example.com"
        r = client.post("/api/v1/auth/register", json={"email": email, "password": "123456"})
        check("学生注册", r.status_code == 200, f"email={email}")
        token = r.json()["access_token"]
        sh = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/auth/login", json={"email": email, "password": "123456"})
        check("学生登录", r.status_code == 200)

        # 3. 方向列表 + 选择方向
        r = client.get("/api/v1/student/courses", headers=sh)
        courses = r.json()
        check("方向列表（4 门）", r.status_code == 200 and len(courses) == 4, f"codes={[c['code'] for c in courses]}")
        py = next(c for c in courses if c["code"] == "python")
        c_course = next(c for c in courses if c["code"] == "c")

        r = client.post("/api/v1/student/enroll", headers=sh, json={"course_ids": [py["id"], c_course["id"]]})
        check("选择方向（Python + C）", r.status_code == 200 and r.json().get("ok") is True)

        # 4. 入学测评
        r = client.get("/api/v1/student/onboarding", headers=sh, params={"course_id": py["id"]})
        quiz = r.json()
        check("入学测评取题（12 题）", r.status_code == 200 and len(quiz) == 12, f"count={len(quiz)}")

        answers = [{"question_id": q["id"], "selected": "A"} for q in quiz]
        r = client.post("/api/v1/student/onboarding/submit", headers=sh, json={"course_id": py["id"], "answers": answers})
        data = r.json()
        check(
            "提交测评并生成路径",
            r.status_code == 200 and len(data.get("path_nodes", [])) == 10,
            f"correct_rate={data.get('correct_rate')}, nodes={len(data.get('path_nodes', []))}",
        )

        # 5. 学习路径 + 知识图谱
        r = client.get("/api/v1/student/path", headers=sh, params={"course_id": py["id"]})
        nodes = r.json()
        check("学习路径", r.status_code == 200 and len(nodes) == 10, f"nodes={len(nodes)}")

        r = client.get("/api/v1/student/graph", headers=sh, params={"course_id": py["id"]})
        graph = r.json()
        check("知识图谱", r.status_code == 200 and len(graph["nodes"]) == 10 and len(graph["edges"]) == 10, f"nodes={len(graph['nodes'])}, edges={len(graph['edges'])}")

        # 6. 节点学习：取"函数"知识点题目并作答
        kp_id = next(n["id"] for n in graph["nodes"] if n["name"] == "函数")
        r = client.get("/api/v1/student/exercises", headers=sh, params={"kp_id": kp_id})
        exercises = r.json()
        types = {q["type"] for q in exercises}
        check("节点题目（概念题+编程题）", r.status_code == 200 and {"concept", "code"} <= types, f"types={types}")

        concept_q = next(q for q in exercises if q["type"] == "concept")
        r = client.post("/api/v1/student/answer/submit", headers=sh, json={"question_id": concept_q["id"], "selected": "A"})
        d = r.json()
        check("概念题作答（BKT 更新）", r.status_code == 200 and d["passed"] is True and d["mastery"] > 0, f"mastery={d.get('mastery')}")

        code_q = next(q for q in exercises if q["type"] == "code")
        good_code = "def add(a, b):\n    return a + b\n\nx, y = map(int, input().split())\nprint(add(x, y))\n"
        r = client.post("/api/v1/student/answer/submit", headers=sh, json={"question_id": code_q["id"], "code": good_code})
        d = r.json()
        check("编程题作答（沙箱判分）", r.status_code == 200 and d["passed"] is True, f"passed={d.get('passed')}")

        # 7. 在线 IDE：C 语言编译运行
        c_code = '#include <stdio.h>\nint main(){ printf("smoke-c"); return 0; }'
        r = client.post("/api/v1/code/run", headers=sh, json={"language": "c", "code": c_code})
        d = r.json()
        check("在线 IDE 运行 C 代码（gcc）", r.status_code == 200 and "smoke-c" in d.get("stdout", ""), f"stdout={d.get('stdout', '').strip()}")

        # 8. 学情画像
        r = client.get("/api/v1/profile/me", headers=sh)
        d = r.json()
        check("学情画像", r.status_code == 200 and len(d.get("progress", [])) == 2, f"progress={d.get('progress')}")

        # 9. AI 答疑（SSE 流式）
        meta, text, done = None, "", False
        with client.stream("POST", "/api/v1/chat/ask", headers=sh, json={"question": "什么是列表推导式？", "course_id": py["id"]}) as resp:
            ok_status = resp.status_code == 200
            for line in resp.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    done = True
                    break
                obj = json.loads(payload)
                if obj.get("type") == "meta":
                    meta = obj
                elif obj.get("type") == "delta":
                    text += obj.get("text", "")
        check("AI 答疑 SSE 流式", ok_status and done and meta is not None and len(text) > 10, f"guard={meta.get('guard') if meta else None}, chars={len(text)}")

        # 10. 管理员登录 + 管理端接口
        r = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "admin123"})
        check("管理员登录", r.status_code == 200 and r.json()["user"]["role"] == "admin")
        ah = {"Authorization": f"Bearer {r.json()['access_token']}"}

        r = client.get("/api/v1/admin/stats/overview", headers=ah)
        d = r.json()
        check("数据看板", r.status_code == 200 and d["total_courses"] == 4 and len(d["daily"]) == 7, f"students={d.get('total_students')}, questions={d.get('total_questions')}")

        r = client.get("/api/v1/admin/kb/documents", headers=ah)
        check("知识库文档列表（4 份教材）", r.status_code == 200 and len(r.json()) == 4, f"docs={len(r.json())}")

        r = client.get("/api/v1/admin/questions", headers=ah, params={"course_id": py["id"]})
        check("题库列表", r.status_code == 200 and len(r.json()) >= 12, f"python_questions={len(r.json())}")

        r = client.get("/api/v1/admin/template", headers=ah, params={"course_id": py["id"]})
        check("路径模板读取", r.status_code == 200 and len(r.json().get("node_sequence", [])) == 10, f"seq={len(r.json().get('node_sequence', []))}")

        r = client.post("/api/v1/admin/kb/test-retrieval", headers=ah, json={"query": "列表推导式", "course_id": py["id"], "top_k": 3})
        hits = r.json().get("results", [])
        check("知识库检索测试", r.status_code == 200 and len(hits) > 0, f"hits={len(hits)}")
    finally:
        client.close()
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n联调冒烟结果：{passed}/{total} 通过")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
