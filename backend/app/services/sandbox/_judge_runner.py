"""Python 正式判分运行器（LeetCode 模式）。

流程：加载用户代码 → 自动构造输入（args 模式 / call 表达式）→ 调用函数 → 结构化比较。
由 executor 以子进程方式执行，参数：runner.py <cases.json> <solution.py>。
结果以 JSON 写到 stdout（用户代码自身的 stdout/stderr 会被捕获，不污染结果）。
"""
import contextlib
import io
import json
import sys
import traceback


def _deep_equal(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-6
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_deep_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a.keys()) == set(b.keys()) and all(_deep_equal(a[k], b[k]) for k in a)
    return a == b


def _canon(x):
    """无序比较：递归排序嵌套列表。"""
    if isinstance(x, list):
        return sorted((_canon(v) for v in x), key=lambda v: json.dumps(v, sort_keys=True, ensure_ascii=False, default=str))
    if isinstance(x, dict):
        return {k: _canon(v) for k, v in x.items()}
    return x


def _emit(results, stdout, stderr):
    payload = {"results": results, "stdout": stdout, "stderr": stderr}
    sys.__stdout__.write(json.dumps(payload, ensure_ascii=False, default=str))
    sys.__stdout__.flush()


def main():
    cfg_path, sol_path = sys.argv[1], sys.argv[2]
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    with open(sol_path, encoding="utf-8") as f:
        code = f.read()

    cases = cfg.get("cases") or []
    entry_name = cfg.get("entry") or None

    results = [{"index": i, "passed": False, "got": None, "expected": c.get("expected"), "error": None} for i, c in enumerate(cases)]

    ns = {"__name__": "solution"}

    class ListNode:
        def __init__(self, val=0, next=None):
            self.val = val
            self.next = next

    class TreeNode:
        def __init__(self, val=0, left=None, right=None):
            self.val = val
            self.left = left
            self.right = right

    def build_list(vals):
        cls = ns.get("ListNode") or ListNode
        dummy = cls(0)
        cur = dummy
        for v in vals:
            node = cls(v)
            cur.next = node
            cur = node
        return dummy.next

    def to_list(head):
        out, guard = [], 0
        while head is not None and guard < 100000:
            out.append(head.val)
            head = head.next
            guard += 1
        return out

    def build_tree(vals):
        if not vals:
            return None
        cls = ns.get("TreeNode") or TreeNode
        root = cls(vals[0])
        queue = [root]
        i = 1
        while queue and i < len(vals):
            node = queue.pop(0)
            if i < len(vals) and vals[i] is not None:
                node.left = cls(vals[i])
                queue.append(node.left)
            i += 1
            if i < len(vals) and vals[i] is not None:
                node.right = cls(vals[i])
                queue.append(node.right)
            i += 1
        return root

    def to_tree(root):
        if root is None:
            return []
        out, queue = [], [root]
        while queue:
            node = queue.pop(0)
            if node is None:
                out.append(None)
                continue
            out.append(node.val)
            queue.append(node.left)
            queue.append(node.right)
        while out and out[-1] is None:
            out.pop()
        return out

    helpers = {"build_list": build_list, "to_list": to_list, "build_tree": build_tree, "to_tree": to_tree}

    # 执行用户代码（捕获其输出）
    user_out, user_err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(user_out), contextlib.redirect_stderr(user_err):
            exec(compile(code, "solution.py", "exec"), ns)
    except Exception:
        err = traceback.format_exc(limit=4)
        for r in results:
            r["error"] = err
            r["passed"] = False
        _emit(results, user_out.getvalue(), user_err.getvalue())
        return

    def _resolve_callable():
        if entry_name:
            if callable(ns.get(entry_name)):
                return ns[entry_name], None
            sol_cls = ns.get("Solution")
            if isinstance(sol_cls, type):
                fn = getattr(sol_cls(), entry_name, None)
                if callable(fn):
                    return fn, None
        sol_cls = ns.get("Solution")
        if isinstance(sol_cls, type):
            sol = sol_cls()
            for name in dir(sol):
                if name.startswith("_"):
                    continue
                fn = getattr(sol, name)
                if callable(fn):
                    return fn, None
        for name, obj in ns.items():
            if name.startswith("_") or name in helpers or isinstance(obj, type):
                continue
            if callable(obj):
                return obj, None
        return None, "未找到可调用的函数或 Solution 方法，请检查函数名是否与题目要求一致"

    def _coerce_arg(v):
        if isinstance(v, list):
            if "ListNode" in code or ".next" in code:
                return build_list(v)
            if "TreeNode" in code or ".left" in code or ".right" in code:
                return build_tree(v)
        return v

    def _coerce_result(r):
        if r is None or isinstance(r, (bool, int, float, str)):
            return r
        if isinstance(r, (list, tuple)):
            return [_coerce_result(x) for x in r]
        if hasattr(r, "val") and hasattr(r, "left") and hasattr(r, "right"):
            return to_tree(r)
        if hasattr(r, "val") and hasattr(r, "next"):
            return to_list(r)
        if isinstance(r, dict):
            return {str(k): _coerce_result(v) for k, v in r.items()}
        return str(r)

    for idx, case in enumerate(cases):
        r = results[idx]
        buf_out, buf_err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
                if "args" in case:
                    fn, err = _resolve_callable()
                    if fn is None:
                        r["error"] = err
                        continue
                    args = [_coerce_arg(a) for a in (case.get("args") or [])]
                    ret = fn(*args)
                    mutate = case.get("mutate")
                    if mutate is not None:
                        ret = args[int(mutate)]
                    got = _coerce_result(ret)
                else:
                    expr = case.get("call")
                    if expr is None:
                        expr = str(case.get("input", ""))[5:].strip()  # 去掉 "call:"
                    env = dict(ns)
                    env.update(helpers)
                    ret = eval(expr, {"__builtins__": __builtins__}, env)
                    got = _coerce_result(ret)
            expected = case.get("expected")
            # 链表题返回空链表时是 None，与用例里的 [] 等价
            if got is None and expected == [] and ("ListNode" in code or ".next" in code):
                got = []
            if case.get("unordered"):
                ok = _deep_equal(_canon(got), _canon(expected))
            else:
                ok = _deep_equal(got, expected)
            r["passed"] = bool(ok)
            r["got"] = got
        except Exception as e:
            r["error"] = f"{type(e).__name__}: {e}"
            r["passed"] = False

    _emit(results, user_out.getvalue(), user_err.getvalue())


if __name__ == "__main__":
    main()
