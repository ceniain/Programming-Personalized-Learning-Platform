"""修复 Python Hot100 编程题（id 275~298）：
1) starter_code 恢复为「函数签名 + pass」的 LeetCode 风格；
2) test_cases_json 改为正式判分用例（args + expected / mutate / unordered）；
3) 用参考实现逐一验证全部用例通过，且预置代码本身不能通过（确保学生需要自己实现）。

可重复执行（幂等）。
"""
from __future__ import annotations
import json

from app.db.session import SessionLocal
from app.models.course import Course
from app.models.question import Question
from app.services.sandbox import executor

LIST_NODE = '''# Definition for singly-linked list.
class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next

'''
TREE_NODE = '''# Definition for a binary tree node.
class TreeNode:
    def __init__(self, val=0, left=None, right=None):
        self.val = val
        self.left = left
        self.right = right

'''

DATA: dict[int, dict] = {
    275: {
        "starter": 'class Solution:\n    def merge(self, nums1, m, nums2, n):\n        """将 nums2 合并到 nums1 中（原地修改 nums1）"""\n        pass\n',
        "cases": [
            {"args": [[1, 2, 3, 0, 0, 0], 3, [2, 5, 6], 3], "expected": [1, 2, 2, 3, 5, 6], "mutate": 0},
            {"args": [[1], 1, [], 0], "expected": [1], "mutate": 0},
            {"args": [[0], 0, [1], 1], "expected": [1], "mutate": 0},
        ],
        "ref": '''class Solution:
    def merge(self, nums1, m, nums2, n):
        i, j, k = m - 1, n - 1, m + n - 1
        while i >= 0 and j >= 0:
            if nums1[i] > nums2[j]:
                nums1[k] = nums1[i]
                i -= 1
            else:
                nums1[k] = nums2[j]
                j -= 1
            k -= 1
        while j >= 0:
            nums1[k] = nums2[j]
            j -= 1
            k -= 1
''',
    },
    276: {
        "starter": 'class Solution:\n    def moveZeroes(self, nums):\n        """原地把所有 0 移动到数组末尾，保持非零元素相对顺序"""\n        pass\n',
        "cases": [
            {"args": [[0, 1, 0, 3, 12]], "expected": [1, 3, 12, 0, 0], "mutate": 0},
            {"args": [[0]], "expected": [0], "mutate": 0},
        ],
        "ref": '''class Solution:
    def moveZeroes(self, nums):
        slow = 0
        for fast in range(len(nums)):
            if nums[fast] != 0:
                nums[slow], nums[fast] = nums[fast], nums[slow]
                slow += 1
''',
    },
    277: {
        "starter": 'class Solution:\n    def maxArea(self, height):\n        """返回容器能容纳的最大水量"""\n        pass\n',
        "cases": [
            {"args": [[1, 8, 6, 2, 5, 4, 8, 3, 7]], "expected": 49},
            {"args": [[1, 1]], "expected": 1},
        ],
        "ref": '''class Solution:
    def maxArea(self, height):
        l, r, ans = 0, len(height) - 1, 0
        while l < r:
            ans = max(ans, min(height[l], height[r]) * (r - l))
            if height[l] < height[r]:
                l += 1
            else:
                r -= 1
        return ans
''',
    },
    278: {
        "starter": 'class Solution:\n    def threeSum(self, nums):\n        """返回所有和为 0 且不重复的三元组"""\n        pass\n',
        "cases": [
            {"args": [[-1, 0, 1, 2, -1, -4]], "expected": [[-1, -1, 2], [-1, 0, 1]], "unordered": True},
            {"args": [[0, 1, 1]], "expected": [], "unordered": True},
            {"args": [[0, 0, 0]], "expected": [[0, 0, 0]], "unordered": True},
        ],
        "ref": '''class Solution:
    def threeSum(self, nums):
        nums.sort()
        res = []
        n = len(nums)
        for i in range(n - 2):
            if nums[i] > 0:
                break
            if i > 0 and nums[i] == nums[i - 1]:
                continue
            l, r = i + 1, n - 1
            while l < r:
                s = nums[i] + nums[l] + nums[r]
                if s < 0:
                    l += 1
                elif s > 0:
                    r -= 1
                else:
                    res.append([nums[i], nums[l], nums[r]])
                    while l < r and nums[l] == nums[l + 1]:
                        l += 1
                    while l < r and nums[r] == nums[r - 1]:
                        r -= 1
                    l += 1
                    r -= 1
        return res
''',
    },
    279: {
        "starter": 'class Solution:\n    def sortColors(self, nums):\n        """原地对 0、1、2 排序"""\n        pass\n',
        "cases": [
            {"args": [[2, 0, 2, 1, 1, 0]], "expected": [0, 0, 1, 1, 2, 2], "mutate": 0},
            {"args": [[2, 0, 1]], "expected": [0, 1, 2], "mutate": 0},
        ],
        "ref": '''class Solution:
    def sortColors(self, nums):
        p0, p2, i = 0, len(nums) - 1, 0
        while i <= p2:
            if nums[i] == 0:
                nums[p0], nums[i] = nums[i], nums[p0]
                p0 += 1
                i += 1
            elif nums[i] == 2:
                nums[i], nums[p2] = nums[p2], nums[i]
                p2 -= 1
            else:
                i += 1
''',
    },
    280: {
        "starter": 'class Solution:\n    def lengthOfLongestSubstring(self, s):\n        """返回不含重复字符的最长子串长度"""\n        pass\n',
        "cases": [
            {"args": ["abcabcbb"], "expected": 3},
            {"args": ["bbbbb"], "expected": 1},
            {"args": ["pwwkew"], "expected": 3},
            {"args": [""], "expected": 0},
        ],
        "ref": '''class Solution:
    def lengthOfLongestSubstring(self, s):
        last = {}
        left = ans = 0
        for i, ch in enumerate(s):
            if ch in last and last[ch] >= left:
                left = last[ch] + 1
            last[ch] = i
            ans = max(ans, i - left + 1)
        return ans
''',
    },
    281: {
        "starter": 'class Solution:\n    def twoSum(self, nums, target):\n        """返回和为目标值的两个元素的下标"""\n        pass\n',
        "cases": [
            {"args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
            {"args": [[3, 2, 4], 6], "expected": [1, 2]},
            {"args": [[3, 3], 6], "expected": [0, 1]},
        ],
        "ref": '''class Solution:
    def twoSum(self, nums, target):
        seen = {}
        for i, x in enumerate(nums):
            if target - x in seen:
                return [seen[target - x], i]
            seen[x] = i
        return []
''',
    },
    282: {
        "starter": 'class Solution:\n    def groupAnagrams(self, strs):\n        """把互为字母异位词的字符串分到同一组"""\n        pass\n',
        "cases": [
            {"args": [["eat", "tea", "tan", "ate", "nat", "bat"]], "expected": [["bat"], ["nat", "tan"], ["ate", "eat", "tea"]], "unordered": True},
            {"args": [[""]], "expected": [[""]], "unordered": True},
            {"args": [["a"]], "expected": [["a"]], "unordered": True},
        ],
        "ref": '''class Solution:
    def groupAnagrams(self, strs):
        groups = {}
        for s in strs:
            key = "".join(sorted(s))
            groups.setdefault(key, []).append(s)
        return list(groups.values())
''',
    },
    283: {
        "starter": LIST_NODE + 'class Solution:\n    def reverseList(self, head):\n        """反转单链表并返回新的头节点"""\n        pass\n',
        "cases": [
            {"args": [[1, 2, 3, 4, 5]], "expected": [5, 4, 3, 2, 1]},
            {"args": [[1, 2]], "expected": [2, 1]},
            {"args": [[]], "expected": []},
        ],
        "ref": LIST_NODE + '''class Solution:
    def reverseList(self, head):
        prev = None
        while head:
            nxt = head.next
            head.next = prev
            prev = head
            head = nxt
        return prev
''',
    },
    284: {
        "starter": LIST_NODE + 'class Solution:\n    def mergeTwoLists(self, list1, list2):\n        """合并两个升序链表并返回合并后的链表头节点"""\n        pass\n',
        "cases": [
            {"args": [[1, 2, 4], [1, 3, 4]], "expected": [1, 1, 2, 3, 4, 4]},
            {"args": [[], []], "expected": []},
            {"args": [[], [0]], "expected": [0]},
        ],
        "ref": LIST_NODE + '''class Solution:
    def mergeTwoLists(self, list1, list2):
        dummy = ListNode(0)
        cur = dummy
        while list1 and list2:
            if list1.val <= list2.val:
                cur.next = list1
                list1 = list1.next
            else:
                cur.next = list2
                list2 = list2.next
            cur = cur.next
        cur.next = list1 or list2
        return dummy.next
''',
    },
    285: {
        "starter": 'class Solution:\n    def isValid(self, s):\n        """判断括号字符串是否有效"""\n        pass\n',
        "cases": [
            {"args": ["()"], "expected": True},
            {"args": ["()[]{}"], "expected": True},
            {"args": ["(]"], "expected": False},
            {"args": ["([)]"], "expected": False},
            {"args": ["{[]}"], "expected": True},
        ],
        "ref": '''class Solution:
    def isValid(self, s):
        pairs = {")": "(", "]": "[", "}": "{"}
        stack = []
        for ch in s:
            if ch in pairs:
                if not stack or stack[-1] != pairs[ch]:
                    return False
                stack.pop()
            else:
                stack.append(ch)
        return not stack
''',
    },
    286: {
        "starter": 'class Solution:\n    def dailyTemperatures(self, temperatures):\n        """返回每天需要等待几天才会出现更高温度"""\n        pass\n',
        "cases": [
            {"args": [[73, 74, 75, 71, 69, 72, 76, 73]], "expected": [1, 1, 4, 2, 1, 1, 0, 0]},
            {"args": [[30, 40, 50, 60]], "expected": [1, 1, 1, 0]},
            {"args": [[30, 60, 90]], "expected": [1, 1, 0]},
        ],
        "ref": '''class Solution:
    def dailyTemperatures(self, temperatures):
        n = len(temperatures)
        res = [0] * n
        stack = []
        for i, t in enumerate(temperatures):
            while stack and temperatures[stack[-1]] < t:
                j = stack.pop()
                res[j] = i - j
            stack.append(i)
        return res
''',
    },
    287: {
        "starter": 'class Solution:\n    def maxSlidingWindow(self, nums, k):\n        """返回每个滑动窗口中的最大值"""\n        pass\n',
        "cases": [
            {"args": [[1, 3, -1, -3, 5, 3, 6, 7], 3], "expected": [3, 3, 5, 5, 6, 7]},
            {"args": [[1], 1], "expected": [1]},
        ],
        "ref": '''from collections import deque
class Solution:
    def maxSlidingWindow(self, nums, k):
        dq = deque()
        res = []
        for i, x in enumerate(nums):
            while dq and nums[dq[-1]] <= x:
                dq.pop()
            dq.append(i)
            if dq[0] <= i - k:
                dq.popleft()
            if i >= k - 1:
                res.append(nums[dq[0]])
        return res
''',
    },
    288: {
        "starter": TREE_NODE + 'class Solution:\n    def maxDepth(self, root):\n        """返回二叉树的最大深度"""\n        pass\n',
        "cases": [
            {"args": [[3, 9, 20, None, None, 15, 7]], "expected": 3},
            {"args": [[1, None, 2]], "expected": 2},
            {"args": [[]], "expected": 0},
        ],
        "ref": TREE_NODE + '''class Solution:
    def maxDepth(self, root):
        if not root:
            return 0
        return 1 + max(self.maxDepth(root.left), self.maxDepth(root.right))
''',
    },
    289: {
        "starter": TREE_NODE + 'class Solution:\n    def levelOrder(self, root):\n        """返回按层序遍历的节点值"""\n        pass\n',
        "cases": [
            {"args": [[3, 9, 20, None, None, 15, 7]], "expected": [[3], [9, 20], [15, 7]]},
            {"args": [[1]], "expected": [[1]]},
            {"args": [[]], "expected": []},
        ],
        "ref": TREE_NODE + '''from collections import deque
class Solution:
    def levelOrder(self, root):
        if not root:
            return []
        res = []
        q = deque([root])
        while q:
            level = []
            for _ in range(len(q)):
                node = q.popleft()
                level.append(node.val)
                if node.left:
                    q.append(node.left)
                if node.right:
                    q.append(node.right)
            res.append(level)
        return res
''',
    },
    290: {
        "starter": 'class Solution:\n    def numIslands(self, grid):\n        """返回岛屿数量（\'1\' 为陆地，\'0\' 为水）"""\n        pass\n',
        "cases": [
            {"args": [[["1", "1", "1", "1", "0"], ["1", "1", "0", "1", "0"], ["1", "1", "0", "0", "0"], ["0", "0", "0", "0", "0"]]], "expected": 1},
            {"args": [[["1", "1", "0", "0", "0"], ["1", "1", "0", "0", "0"], ["0", "0", "1", "0", "0"], ["0", "0", "0", "1", "1"]]], "expected": 3},
        ],
        "ref": '''class Solution:
    def numIslands(self, grid):
        if not grid:
            return 0
        rows, cols = len(grid), len(grid[0])

        def dfs(r, c):
            if r < 0 or r >= rows or c < 0 or c >= cols or grid[r][c] != "1":
                return
            grid[r][c] = "0"
            dfs(r + 1, c)
            dfs(r - 1, c)
            dfs(r, c + 1)
            dfs(r, c - 1)

        count = 0
        for r in range(rows):
            for c in range(cols):
                if grid[r][c] == "1":
                    count += 1
                    dfs(r, c)
        return count
''',
    },
    291: {
        "starter": 'class Solution:\n    def permute(self, nums):\n        """返回数组的所有全排列"""\n        pass\n',
        "cases": [
            {"args": [[1, 2, 3]], "expected": [[1, 2, 3], [1, 3, 2], [2, 1, 3], [2, 3, 1], [3, 1, 2], [3, 2, 1]], "unordered": True},
            {"args": [[0, 1]], "expected": [[0, 1], [1, 0]], "unordered": True},
            {"args": [[1]], "expected": [[1]], "unordered": True},
        ],
        "ref": '''class Solution:
    def permute(self, nums):
        res = []

        def backtrack(path, used):
            if len(path) == len(nums):
                res.append(path[:])
                return
            for i, x in enumerate(nums):
                if used[i]:
                    continue
                used[i] = True
                path.append(x)
                backtrack(path, used)
                path.pop()
                used[i] = False

        backtrack([], [False] * len(nums))
        return res
''',
    },
    292: {
        "starter": 'class Solution:\n    def subsets(self, nums):\n        """返回数组的所有子集"""\n        pass\n',
        "cases": [
            {"args": [[1, 2, 3]], "expected": [[], [1], [2], [1, 2], [3], [1, 3], [2, 3], [1, 2, 3]], "unordered": True},
            {"args": [[0]], "expected": [[], [0]], "unordered": True},
        ],
        "ref": '''class Solution:
    def subsets(self, nums):
        res = []

        def backtrack(start, path):
            res.append(path[:])
            for i in range(start, len(nums)):
                path.append(nums[i])
                backtrack(i + 1, path)
                path.pop()

        backtrack(0, [])
        return res
''',
    },
    293: {
        "starter": 'class Solution:\n    def maxSubArray(self, nums):\n        """返回和最大的连续子数组的和"""\n        pass\n',
        "cases": [
            {"args": [[-2, 1, -3, 4, -1, 2, 1, -5, 4]], "expected": 6},
            {"args": [[1]], "expected": 1},
            {"args": [[5, 4, -1, 7, 8]], "expected": 23},
        ],
        "ref": '''class Solution:
    def maxSubArray(self, nums):
        cur = ans = nums[0]
        for x in nums[1:]:
            cur = max(x, cur + x)
            ans = max(ans, cur)
        return ans
''',
    },
    294: {
        "starter": 'class Solution:\n    def climbStairs(self, n):\n        """每次可爬 1 或 2 级台阶，返回爬到 n 级的方法数"""\n        pass\n',
        "cases": [
            {"args": [2], "expected": 2},
            {"args": [3], "expected": 3},
            {"args": [1], "expected": 1},
        ],
        "ref": '''class Solution:
    def climbStairs(self, n):
        a, b = 1, 1
        for _ in range(n):
            a, b = b, a + b
        return a
''',
    },
    295: {
        "starter": 'class Solution:\n    def coinChange(self, coins, amount):\n        """返回凑出 amount 所需的最少硬币数，无法凑出返回 -1"""\n        pass\n',
        "cases": [
            {"args": [[1, 2, 5], 11], "expected": 3},
            {"args": [[2], 3], "expected": -1},
            {"args": [[1], 0], "expected": 0},
        ],
        "ref": '''class Solution:
    def coinChange(self, coins, amount):
        inf = amount + 1
        dp = [inf] * (amount + 1)
        dp[0] = 0
        for i in range(1, amount + 1):
            for c in coins:
                if c <= i:
                    dp[i] = min(dp[i], dp[i - c] + 1)
        return dp[amount] if dp[amount] <= amount else -1
''',
    },
    296: {
        "starter": 'class Solution:\n    def sortArray(self, nums):\n        """升序排序数组"""\n        pass\n',
        "cases": [
            {"args": [[5, 2, 3, 1]], "expected": [1, 2, 3, 5]},
            {"args": [[5, 1, 1, 2, 0, 0]], "expected": [0, 0, 1, 1, 2, 5]},
        ],
        "ref": '''class Solution:
    def sortArray(self, nums):
        return sorted(nums)
''',
    },
    297: {
        "starter": 'class Solution:\n    def singleNumber(self, nums):\n        """数组中除一个数字外其余都出现两次，返回只出现一次的数字"""\n        pass\n',
        "cases": [
            {"args": [[2, 2, 1]], "expected": 1},
            {"args": [[4, 1, 2, 1, 2]], "expected": 4},
            {"args": [[1]], "expected": 1},
        ],
        "ref": '''class Solution:
    def singleNumber(self, nums):
        ans = 0
        for x in nums:
            ans ^= x
        return ans
''',
    },
    298: {
        "starter": 'class Solution:\n    def search(self, nums, target):\n        """在升序数组中查找 target，返回下标，不存在返回 -1"""\n        pass\n',
        "cases": [
            {"args": [[-1, 0, 3, 5, 9, 12], 9], "expected": 4},
            {"args": [[-1, 0, 3, 5, 9, 12], 2], "expected": -1},
            {"args": [[5], 5], "expected": 0},
        ],
        "ref": '''class Solution:
    def search(self, nums, target):
        l, r = 0, len(nums) - 1
        while l <= r:
            mid = (l + r) // 2
            if nums[mid] == target:
                return mid
            if nums[mid] < target:
                l = mid + 1
            else:
                r = mid - 1
        return -1
''',
    },
}


def main():
    db = SessionLocal()
    course = db.query(Course).filter(Course.code == "python").first()
    if course is None:
        print("python 课程不存在")
        return

    failed = []
    for qid, item in DATA.items():
        q = db.get(Question, qid)
        if q is None or q.type != "code":
            print(f"[skip] 题目 {qid} 不存在或不是编程题")
            continue
        entry = executor.derive_entry(item["starter"])
        ref_res = executor.run_code("python", item["ref"], item["cases"], entry=entry)
        starter_res = executor.run_code("python", item["starter"], item["cases"], entry=entry)
        if not ref_res.get("passed"):
            failed.append((qid, "参考实现未全部通过", ref_res))
            print(f"[FAIL] {qid} 参考实现未通过：{ref_res.get('cases')}")
            continue
        if starter_res.get("passed"):
            failed.append((qid, "预置代码竟然通过", starter_res))
            print(f"[FAIL] {qid} 预置代码不应通过")
            continue
        q.starter_code = item["starter"]
        q.test_cases_json = json.dumps(item["cases"], ensure_ascii=False)
        db.add(q)
        print(f"[OK] {qid} entry={entry} cases={len(item['cases'])}")

    db.commit()
    db.close()
    if failed:
        raise SystemExit(f"有 {len(failed)} 道题验证失败")
    print(f"\n全部 {len(DATA)} 道 Python Hot100 题已更新并通过参考实现验证")


if __name__ == "__main__":
    main()
