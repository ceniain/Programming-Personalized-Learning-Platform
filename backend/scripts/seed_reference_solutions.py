"""V1.11：为 Python Hot100 编程题写入参考代码（含多种解法示例），并逐一验证通过测试用例。

数据来源：fix_hot100_python.DATA（题目 id 与参考实现），可重复执行（幂等）。
"""
from __future__ import annotations

import json

from app.db.session import SessionLocal
from app.models.question import Question
from app.services.sandbox import executor
from scripts.fix_hot100_python import DATA

# 部分题目补充第二种解法，演示「多种解法」
ALTERNATIVES: dict[int, list[dict]] = {
    275: [
        {
            "title": "解法二：合并后排序",
            "language": "python",
            "code": "class Solution:\n    def merge(self, nums1, m, nums2, n):\n        nums1[:] = sorted(nums1[:m] + nums2)\n",
            "explanation": "把 nums2 拼到 nums1 有效部分后整体排序并原地写回，时间复杂度 O((m+n)log(m+n))，代码最短。",
        }
    ],
    298: [
        {
            "title": "解法二：递归二分",
            "language": "python",
            "code": (
                "class Solution:\n"
                "    def search(self, nums, target):\n"
                "        def bs(l, r):\n"
                "            if l > r:\n"
                "                return -1\n"
                "            mid = (l + r) // 2\n"
                "            if nums[mid] == target:\n"
                "                return mid\n"
                "            return bs(mid + 1, r) if nums[mid] < target else bs(l, mid - 1)\n"
                "        return bs(0, len(nums) - 1)\n"
            ),
            "explanation": "递归写法，与迭代二分等价，注意递归边界 l > r 返回 -1。",
        }
    ],
}


def main():
    db = SessionLocal()
    ok = 0
    failed = []
    try:
        for qid, item in DATA.items():
            q = db.get(Question, qid)
            if q is None or q.type != "code":
                print(f"[skip] 题目 {qid} 不存在或不是编程题")
                continue
            entry = executor.derive_entry(item["starter"])
            solutions = [
                {
                    "title": "解法一：参考实现",
                    "language": "python",
                    "code": item["ref"].strip(),
                    "explanation": "标准解法，与题目测试用例完全匹配。",
                },
                *ALTERNATIVES.get(qid, []),
            ]
            # 校验每种解法都能通过全部测试用例
            bad = False
            for s in solutions:
                res = executor.run_code("python", s["code"], item["cases"], entry=entry)
                if not res.get("passed"):
                    failed.append((qid, s["title"], res.get("cases")))
                    print(f"[FAIL] {qid} {s['title']} 未通过用例")
                    bad = True
            if bad:
                continue
            q.reference_solutions_json = json.dumps(solutions, ensure_ascii=False)
            db.add(q)
            ok += 1
            print(f"[OK] {qid} solutions={len(solutions)}")
        db.commit()
    finally:
        db.close()
    print(f"\n已写入参考代码 {ok} 道题，失败 {len(failed)} 项")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
