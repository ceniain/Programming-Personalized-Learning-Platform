"""V1.4 端到端验证（针对运行中的后端 127.0.0.1:8000）。"""
import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8000/api/v1"


def req(method, path, token=None, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


def login(email, password):
    code, data = req("POST", "/auth/login", body={"email": email, "password": password})
    assert code == 200, (code, data)
    return data["access_token"]


# 1) 学生登录
stu = login("demo@example.com", "123456")

# 2) 题单：Python 课程编程题均应有测试用例（leetcode 判分）
code, problems = req("GET", "/student/problems?course_id=1", stu)
assert code == 200, (code, problems)
print(f"[1] Python 题单共 {len(problems)} 题；无测试用例（自由练习）{sum(1 for p in problems if not p['has_test_cases'])} 题")
q281 = next(p for p in problems if p["title"].startswith("【简单】两数之和") or "两数之和" in p["title"])
print("    示例题：", q281)

# 3) 题目详情：判分模式 + 不泄露答案
code, detail = req("GET", f"/student/question/{q281['id']}", stu)
assert code == 200, (code, detail)
assert detail["judge_mode"] == "leetcode", detail
assert "answer" not in detail
print(f"[2] 题目详情 judge_mode={detail['judge_mode']} case_count={detail['case_count']} starter={detail['starter_code']!r}")

# 4) 提交正确解法 → 正式判分通过
sol = (
    "class Solution:\n"
    "    def twoSum(self, nums, target):\n"
    "        seen = {}\n"
    "        for i, x in enumerate(nums):\n"
    "            if target - x in seen:\n"
    "                return [seen[target - x], i]\n"
    "            seen[x] = i\n"
)
code, res = req("POST", "/student/answer/submit", stu, {"question_id": q281["id"], "code": sol, "source": "ide"})
assert code == 200, (code, res)
assert res["passed"] is True and res["mode"] == "judge", res
print(f"[3] 正确解法判分：passed={res['passed']} mode={res['mode']} {res['passed_count']}/{res['total']}")

# 5) 提交错误解法 → 未通过
code, res = req("POST", "/student/answer/submit", stu, {"question_id": q281["id"], "code": "class Solution:\n    def twoSum(self, nums, target):\n        return [0, 0]\n", "source": "ide"})
assert res["passed"] is False, res
print(f"[4] 错误解法判分：passed={res['passed']} {res['passed_count']}/{res['total']} 首用例={res['cases'][0]}")

# 6) 题单通过率更新
code, problems = req("GET", "/student/problems?course_id=1", stu)
p = next(x for x in problems if x["id"] == q281["id"])
assert p["pass_rate"] == 50.0, p
print(f"[5] 题单通过率：{p['title']} -> {p['pass_rate']}%")

# 7) C 语言题（无测试用例）→ 自由练习模式
code, problems_c = req("GET", "/student/problems?course_id=2", stu)
free_c = next((x for x in problems_c if not x["has_test_cases"]), None)
if free_c:
    code, d = req("GET", f"/student/question/{free_c['id']}", stu)
    print(f"[6] C 语言题判分模式：{free_c['title']} -> {d['judge_mode']}")

# 8) 学生向管理员提问
code, msg = req("POST", "/student/messages", stu, {"question_id": q281["id"], "content": "为什么哈希表要记录下标而不是值？"})
assert code == 200, (code, msg)
mid = msg["id"]
print(f"[7] 学生留言成功 id={mid} status={msg['status']}")

# 9) 管理员查看并回复
adm = login("admin@example.com", "admin123")
code, msgs = req("GET", "/admin/messages?status=pending", adm)
assert code == 200 and any(m["id"] == mid for m in msgs), (code, msgs)
code, rep = req("POST", f"/admin/messages/{mid}/reply", adm, {"reply": "因为题目要求返回两个数的下标，需要靠下标定位另一个数。"})
assert code == 200 and rep["status"] == "replied", (code, rep)
print(f"[8] 管理员回复成功 status={rep['status']}")

# 10) 学生看到回复
code, mine = req("GET", "/student/messages", stu)
m = next(x for x in mine if x["id"] == mid)
assert m["status"] == "replied" and m["admin_reply"], m
print(f"[9] 学生看到回复：{m['admin_reply'][:30]}...")

# 清理测试留言
from app.db.session import SessionLocal
from app.models.message import Message

db = SessionLocal()
db.query(Message).filter(Message.id == mid).delete(synchronize_session=False)
db.commit()
db.close()
print("[10] 已清理测试留言，端到端验证全部通过")
