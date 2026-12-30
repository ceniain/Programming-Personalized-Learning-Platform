"""V1.5 端到端验证（针对运行中的后端 127.0.0.1:8000）：C++ 运行 / 通过率 / 自定义 stdin / AI 分析 / 批量删课 / 路径模板。"""
import json
import urllib.error
import urllib.request
import uuid

BASE = "http://127.0.0.1:8000/api/v1"


def req(method, path, token=None, body=None, timeout=90):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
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


stu = login("demo@example.com", "123456")
adm = login("admin@example.com", "admin123")

# ---------- 1) C 方向题：language=cpp、starter 为可编译骨架、无完整答案 ----------
code, problems = req("GET", "/student/problems?course_id=2", stu)
assert code == 200, (code, problems)
cprobs = problems
assert len(cprobs) >= 31, len(cprobs)
assert all(p["language"] == "cpp" for p in cprobs), {p["id"]: p["language"] for p in cprobs}
print(f"[1] C 方向编程题 {len(cprobs)} 道，语言均为 cpp")

qid = next(p["id"] for p in cprobs if "合并两个有序数组" in p["title"])
code, detail = req("GET", f"/student/question/{qid}", stu)
assert code == 200 and detail["language"] == "cpp" and detail["judge_mode"] == "free", detail
starter = detail["starter_code"]
assert "TODO" in starter and "PASS" not in starter and "assert" not in starter, starter
print(f"[2] 题目 {qid} starter 已剥离答案，仅保留签名骨架")

# 提交未实现的 starter → 自由练习、不判错、不报编译错误
code, res = req("POST", "/student/answer/submit", stu, {"question_id": qid, "code": starter, "source": "ide"})
assert code == 200, (code, res)
assert res["passed"] is None and res["mode"] == "free" and res["compile_error"] is False, res
print(f"[3] 提交 C++ 骨架：mode={res['mode']} passed={res['passed']} compile_error={res['compile_error']}")

# 提交正确 C++ 实现 → 同样可编译运行，自由练习不判错
sol = starter.replace("// TODO: 在此实现你的代码", "/* 已实现 */")
sol = sol.replace(
    "void merge(vector<int>& nums1, int m, const vector<int>& nums2, int n) {\n    /* 已实现 */\n}",
    "void merge(vector<int>& nums1, int m, const vector<int>& nums2, int n) {\n"
    "    int i = m - 1, j = n - 1, k = m + n - 1;\n"
    "    while (j >= 0) nums1[k--] = (i >= 0 && nums1[i] > nums2[j]) ? nums1[i--] : nums2[j--];\n"
    "}\n",
)
code, res = req("POST", "/student/answer/submit", stu, {"question_id": qid, "code": sol, "source": "ide"})
assert code == 200 and res["compile_error"] is False and res["mode"] == "free", res
print("[4] C++ 正确实现可正常编译运行")

# ---------- 2) 通过率：按用户维度，通过即 100% ----------
code, py_problems = req("GET", "/student/problems?course_id=1", stu)
assert code == 200
two_sum = next(p for p in py_problems if "两数之和" in p["title"] and p["has_test_cases"])
assert two_sum["pass_rate"] == 100.0 and two_sum["passed_by_me"] is True, two_sum
print(f"[5] 通过率按用户维度：{two_sum['title']} pass_rate={two_sum['pass_rate']}% passed_by_me={two_sum['passed_by_me']}")

# ---------- 3) 自定义 stdin：/code/run ----------
py_code = "x = int(input())\nprint(x * 2)\n"
code, res = req("POST", "/code/run", stu, {"language": "python", "code": py_code, "stdin": "21\n"})
assert code == 200 and res["mode"] == "free" and res["passed"] is None and res["stdout"].strip() == "42", res
cpp_code = "#include <bits/stdc++.h>\nusing namespace std;\nint main(){ int a,b; cin>>a>>b; cout<<a*b<<endl; return 0; }"
code, res = req("POST", "/code/run", stu, {"language": "cpp", "code": cpp_code, "stdin": "6 7\n"})
assert code == 200 and res["stdout"].strip() == "42", res
c_code = '#include <stdio.h>\nint main(){ int a,b; scanf("%d %d",&a,&b); printf("%d\\n", a+b); return 0; }'
code, res = req("POST", "/code/run", stu, {"language": "c", "code": c_code, "stdin": "20 22\n"})
assert code == 200 and res["stdout"].strip() == "42", res
print("[6] 自定义 stdin：Python / C / C++ 输出均符合预期（42）")

# ---------- 4) AI 分析错误接口 ----------
code, res = req(
    "POST",
    "/code/analyze",
    stu,
    {
        "language": "python",
        "code": "print(1/0)",
        "stderr": "ZeroDivisionError: division by zero",
        "stdout": "",
    },
)
assert code == 200 and isinstance(res.get("feedback"), str) and res["feedback"].strip(), (code, res)
print(f"[7] AI 分析错误接口返回 {len(res['feedback'])} 字：{res['feedback'][:60]}...")

# ---------- 5) 管理员批量删除课程 ----------
code, courses = req("GET", "/admin/courses", adm)
assert code == 200
core = next(c for c in courses if c["code"] == "python")
ids = []
for i in range(2):
    code, c = req("POST", "/admin/courses", adm, {"name": f"V15批删验证{i}", "code": f"v15_{uuid.uuid4().hex[:6]}", "language": "cpp"})
    assert code == 200, (code, c)
    cid = c["id"]
    code, kp = req("POST", "/admin/kp", adm, {"course_id": cid, "name": "KP1"})
    assert code == 200
    code, _ = req("POST", "/admin/questions", adm, {"course_id": cid, "kp_id": kp["id"], "type": "code", "stem": "print(1)", "language": "python"})
    assert code == 200
    ids.append(cid)

code, res = req("POST", "/admin/courses/batch-delete", adm, {"ids": [core["id"], *ids, 99999999]})
assert code == 200, (code, res)
assert len(res["deleted"]) == 2 and len(res["skipped"]) == 2, res
code, left = req("GET", "/admin/courses", adm)
left_ids = {c["id"] for c in left}
assert core["id"] in left_ids and not (set(ids) & left_ids)
print(f"[8] 批量删除课程：删除 {len(res['deleted'])} 门，跳过 {len(res['skipped'])} 门（核心课程 + 不存在）")

# ---------- 6) 路径模板数据完整性（4 门核心课模板均包含全部知识点） ----------
for c in [x for x in left if x["code"] in ("python", "c", "ds", "net")]:
    code, kps = req("GET", f"/admin/kp?course_id={c['id']}", adm)
    code2, tpl = req("GET", f"/admin/template?course_id={c['id']}", adm)
    assert code == 200 and code2 == 200
    assert set(kp["id"] for kp in kps) == set(tpl["node_sequence"]), (c["name"], len(kps), len(tpl["node_sequence"]))
    print(f"[9] 路径模板「{c['name']}」：{len(kps)} 个知识点全部在模板中（页面改为显式提示 + 主区域展示顺序）")

print("\nV1.5 全部验证通过")
