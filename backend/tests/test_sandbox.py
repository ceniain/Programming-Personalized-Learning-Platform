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
    # 无测试用例 → 自由练习：不判对错（passed=None）
    assert r["mode"] == "free"
    assert r["passed"] is None


def test_python_error():
    r = executor.run_code("python", "print(1/0)")
    assert r["stderr"]
    # 自由练习：运行报错也仍不算“判错”
    assert r["passed"] is None


def test_python_testcases():
    code = "x = int(input())\nprint(x * 2)"
    r = executor.run_code("python", code, [{"input": "5\n", "expected": "10"}])
    assert r["mode"] == "stdin"
    assert r["passed"] is True


# ---------- 沙箱：LeetCode 模式判分（函数签名 + 构造输入 + 调用 + 结构化比较） ----------

def test_leetcode_args_mode():
    code = "class Solution:\n    def twoSum(self, nums, target):\n        seen = {}\n        for i, x in enumerate(nums):\n            if target - x in seen:\n                return [seen[target - x], i]\n            seen[x] = i\n"
    cases = [
        {"args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
        {"args": [[3, 2, 4], 6], "expected": [1, 2]},
        {"args": [[3, 3], 6], "expected": [0, 1]},
    ]
    r = executor.run_code("python", code, cases, entry="twoSum")
    assert r["mode"] == "judge"
    assert r["passed"] is True
    assert r["passed_count"] == 3 and r["total"] == 3


def test_leetcode_args_wrong_answer():
    code = "class Solution:\n    def twoSum(self, nums, target):\n        return [0, 0]\n"
    r = executor.run_code("python", code, [{"args": [[2, 7, 11, 15], 9], "expected": [0, 1]}], entry="twoSum")
    assert r["passed"] is False
    assert r["cases"][0]["got"] == "[0, 0]"


def test_leetcode_mutate_inplace():
    code = "class Solution:\n    def moveZeroes(self, nums):\n        i = 0\n        for x in nums:\n            if x != 0:\n                nums[i] = x\n                i += 1\n        for j in range(i, len(nums)):\n            nums[j] = 0\n"
    cases = [{"args": [[0, 1, 0, 3, 12]], "expected": [1, 3, 12, 0, 0], "mutate": 0}]
    r = executor.run_code("python", code, cases, entry="moveZeroes")
    assert r["passed"] is True


def test_leetcode_linked_list_and_unordered():
    code = "class ListNode:\n    def __init__(self, val=0, next=None):\n        self.val = val\n        self.next = next\nclass Solution:\n    def reverseList(self, head):\n        prev = None\n        while head:\n            nxt = head.next\n            head.next = prev\n            prev = head\n            head = nxt\n        return prev\n"
    r = executor.run_code("python", code, [{"args": [[1, 2, 3, 4, 5]], "expected": [5, 4, 3, 2, 1]}], entry="reverseList")
    assert r["passed"] is True, r

    code2 = "class Solution:\n    def threeSum(self, nums):\n        return [[-1, 0, 1], [-1, -1, 2]]\n"
    cases = [{"args": [[-1, 0, 1, 2, -1, -4]], "expected": [[-1, -1, 2], [-1, 0, 1]], "unordered": True}]
    r2 = executor.run_code("python", code2, cases, entry="threeSum")
    assert r2["passed"] is True, r2


def test_leetcode_call_expression():
    code = "class Solution:\n    def permute(self, nums):\n        return [[1, 2], [2, 1]] if len(nums) == 2 else []\n"
    cases = [{"call": "len(Solution().permute([1, 2]))", "expected": 2}]
    r = executor.run_code("python", code, cases)
    assert r["passed"] is True, r


# ---------- 沙箱：C ----------

def test_c_compile_and_run():
    code = '#include <stdio.h>\nint main(){ printf("hi"); return 0; }'
    r = executor.run_code("c", code)
    assert "hi" in r["stdout"]
    # 无测试用例 → 自由练习，不判对错
    assert r["mode"] == "free"
    assert r["passed"] is None


def test_c_compile_error():
    code = "int main(){ return 0 }"
    r = executor.run_code("c", code)
    assert r["compile_error"] is True
    assert r["passed"] is False


# ---------- 沙箱：C++（g++） ----------

def test_cpp_compile_and_run():
    code = (
        "#include <bits/stdc++.h>\nusing namespace std;\n"
        "int main(){ vector<int> a = {1, 2, 3}; int s = 0; for (int x : a) s += x; cout << s << endl; return 0; }"
    )
    r = executor.run_code("cpp", code)
    assert not r["compile_error"], r.get("stderr")
    assert "6" in r["stdout"]
    assert r["mode"] == "free" and r["passed"] is None


def test_cpp_compile_error():
    code = "#include <bits/stdc++.h>\nusing namespace std;\nint main(){ vector<int> a = ; return 0; }"
    r = executor.run_code("cpp", code)
    assert r["compile_error"] is True
    assert r["passed"] is False and r["stderr"]


def test_cpp_native_pointer_array_judge():
    """AI 生成的 C++ 原生函数签名（int* 数组 + 长度、无头文件）可正确判分。"""
    starter = "int removeDuplicates(int* nums, int numsSize) {\n    // TODO\n}\n"
    code = (
        "int removeDuplicates(int* nums, int numsSize) {\n"
        "    if (numsSize == 0) return 0;\n"
        "    int k = 1;\n"
        "    for (int i = 1; i < numsSize; i++) {\n"
        "        if (nums[i] != nums[k - 1]) { nums[k] = nums[i]; k++; }\n"
        "    }\n"
        "    return k;\n"
        "}\n"
    )
    cases = [
        {"args": [[1, 1, 2], 3], "expected": 2},
        {"args": [[0, 0, 1, 1, 1, 2, 2, 3, 3, 4], 10], "expected": 5},
        {"args": [[], 0], "expected": 0},
        {"args": [[5], 1], "expected": 1},
        {"args": [[1, 2, 3, 4], 4], "expected": 4},
        {"args": [[7, 7, 7, 7], 4], "expected": 1},
    ]
    r = executor.run_code("cpp", code, cases, starter_code=starter)
    assert r["mode"] == "judge"
    assert r["passed"] is True and r["passed_count"] == 6 and r["total"] == 6, r


def test_cpp_native_class_solution_judge():
    starter = (
        "class Solution {\npublic:\n"
        "    vector<int> twoSum(vector<int>& nums, int target) {\n        // TODO\n    }\n};\n"
    )
    code = (
        "class Solution {\npublic:\n"
        "    vector<int> twoSum(vector<int>& nums, int target) {\n"
        "        for (int i = 0; i < (int)nums.size(); i++)\n"
        "            for (int j = i + 1; j < (int)nums.size(); j++)\n"
        "                if (nums[i] + nums[j] == target) return {i, j};\n"
        "        return {};\n"
        "    }\n};\n"
    )
    cases = [
        {"args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
        {"args": [[3, 2, 4], 6], "expected": [1, 2]},
    ]
    r = executor.run_code("cpp", code, cases, starter_code=starter)
    assert r["passed"] is True and r["passed_count"] == 2, r


def test_cpp_native_inplace_mutate_judge():
    starter = "void moveZeroes(vector<int>& nums) {\n    // TODO\n}\n"
    code = (
        "void moveZeroes(vector<int>& nums) {\n"
        "    int i = 0;\n"
        "    for (int x : nums) if (x != 0) nums[i++] = x;\n"
        "    for (int j = i; j < (int)nums.size(); j++) nums[j] = 0;\n"
        "}\n"
    )
    cases = [
        {"args": [[0, 1, 0, 3, 12]], "mutate": 0, "expected": [1, 3, 12, 0, 0]},
        {"args": [[0]], "mutate": 0, "expected": [0]},
    ]
    r = executor.run_code("cpp", code, cases, starter_code=starter)
    assert r["passed"] is True and r["passed_count"] == 2, r


# ---------- 自定义 stdin 输入（自由运行） ----------

def test_python_custom_stdin():
    r = executor.run_code("python", "x = int(input())\nprint(x * 3)", stdin="7\n")
    assert r["mode"] == "free" and r["passed"] is None
    assert r["stdout"].strip() == "21"


def test_c_custom_stdin():
    code = '#include <stdio.h>\nint main(){ int a, b; scanf("%d %d", &a, &b); printf("%d\\n", a + b); return 0; }'
    r = executor.run_code("c", code, stdin="3 4\n")
    assert r["mode"] == "free" and r["passed"] is None
    assert r["stdout"].strip() == "7"


def test_cpp_custom_stdin():
    code = "#include <bits/stdc++.h>\nusing namespace std;\nint main(){ int n; cin >> n; cout << n * 2 << endl; return 0; }"
    r = executor.run_code("cpp", code, stdin="9\n")
    assert r["mode"] == "free" and r["passed"] is None
    assert r["stdout"].strip() == "18"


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
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    if r.status_code != 200:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    token = r.json()["access_token"]

    r = client.post(
        "/api/v1/code/run",
        headers={"Authorization": f"Bearer {token}"},
        json={"language": "python", "code": "print('ok')"},
    )
    assert r.status_code == 200, r.text
    # /code/run 是自由运行，无测试用例时不判对错
    assert r.json()["passed"] is None
    assert r.json()["mode"] == "free"


def test_code_run_api_cpp_with_stdin():
    email = "stage4_student@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    if r.status_code != 200:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    token = r.json()["access_token"]
    code = "#include <bits/stdc++.h>\nusing namespace std;\nint main(){ int n; cin >> n; cout << n + 1 << endl; return 0; }"
    r = client.post(
        "/api/v1/code/run",
        headers={"Authorization": f"Bearer {token}"},
        json={"language": "cpp", "code": code, "stdin": "41\n"},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["mode"] == "free" and d["passed"] is None
    assert d["stdout"].strip() == "42"


def test_code_analyze_api():
    email = "stage4_student@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    if r.status_code != 200:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "abc12345"})
    token = r.json()["access_token"]
    r = client.post(
        "/api/v1/code/analyze",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "language": "python",
            "code": "print(1/0)",
            "stderr": "ZeroDivisionError: division by zero",
            "stdout": "",
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert isinstance(data.get("feedback"), str) and data["feedback"]
    # 走多智能体链路：Router → Coach → Guardian
    assert data.get("agent_chain") == ["Router", "Coach", "Guardian"]
    assert "guard" in data and "sources" in data


# ---------- 沙箱：多语言正式判分（Python 题也可用 C++ 判分） ----------

def test_cpp_formal_judge_python_question():
    """Python 函数型题（args + mutate）使用 C++ 正式判分：自动生成骨架 + 判分通过。"""
    from app.services.sandbox import cpp_harness

    py_starter = "class Solution:\n    def merge(self, nums1, m, nums2, n):\n        pass\n"
    cases = [
        {"args": [[1, 2, 3, 0, 0, 0], 3, [2, 5, 6], 3], "mutate": 0, "expected": [1, 2, 2, 3, 5, 6]},
        {"args": [[1], 1, [], 0], "mutate": 0, "expected": [1]},
    ]
    starter = cpp_harness.build_cpp_starter(py_starter, cases, "merge")
    assert starter and "class Solution" in starter and "void merge(vector<int>& nums1, int m, vector<int>& nums2, int n)" in starter

    cpp_code = (
        "#include <bits/stdc++.h>\nusing namespace std;\n"
        "class Solution {\npublic:\n"
        "    void merge(vector<int>& nums1, int m, vector<int>& nums2, int n) {\n"
        "        int i = m - 1, j = n - 1, k = m + n - 1;\n"
        "        while (j >= 0) nums1[k--] = (i >= 0 && nums1[i] > nums2[j]) ? nums1[i--] : nums2[j--];\n"
        "    }\n};\n"
    )
    r = executor.run_code("cpp", cpp_code, cases, entry="merge", starter_code=py_starter)
    assert r["mode"] == "judge"
    assert r["passed"] is True and r["passed_count"] == 2 and r["total"] == 2

    # 未实现的骨架（TODO 空函数体）整体判为未通过（用例 2 恰好原地结果一致，但整体不能通过）
    r2 = executor.run_code("cpp", starter, cases, entry="merge", starter_code=py_starter)
    assert r2["passed"] is False and r2["passed_count"] < r2["total"]


def test_java_not_supported_message():
    r = executor.run_code("java", "public class Main {}", [{"input": "1", "expected": "1"}])
    assert r["passed"] is False
    assert "Java" in r["stderr"]
    # python3 与 python 等价
    r2 = executor.run_code("python3", "x = int(input())\nprint(x * 2)", [{"input": "5\n", "expected": "10"}])
    assert r2["passed"] is True
    # 其余语言仅提供选项，返回明确提示
    for lang in ("javascript", "typescript", "csharp"):
        r3 = executor.run_code(lang, "console.log(1)")
        assert "暂未接入代码沙箱" in r3["stderr"]

