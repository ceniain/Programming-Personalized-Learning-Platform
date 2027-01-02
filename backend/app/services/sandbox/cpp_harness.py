"""C++ 正式判分（LeetCode 模式）：根据题目签名与测试用例自动生成 C++ 评测脚手架。

流程：
1. build_cpp_starter：从 Python 预置代码（函数名/参数名）与测试用例值推断 C++ 类型，生成 C++ 骨架代码；
2. run_cpp_judge：把学生 C++ 代码与自动生成的 main 评测代码拼接，g++ 编译运行，
   每个用例输出一行 `@@CASE@@序号@@JSON结果`，再由 Python 侧做结构化比较（含原地修改 / 无序比较）。
"""

import json
import re
import tempfile
from pathlib import Path

from app.services.sandbox import guard
from app.services.sandbox._judge_runner import _canon, _deep_equal


def _uses_listnode(starter: str) -> bool:
    return bool(starter) and ("ListNode" in starter or ".next" in starter)


def _uses_treenode(starter: str) -> bool:
    return bool(starter) and ("TreeNode" in starter or ".left" in starter or ".right" in starter)


def _parse_python_signature(py_starter: str, entry: str | None) -> tuple[str, list[str]] | None:
    if not py_starter:
        return None
    if not entry:
        m = re.search(r"class\s+Solution\b.*?def\s+(\w+)\s*\(", py_starter, re.S)
        if m:
            entry = m.group(1)
        else:
            m = re.search(r"^def\s+(\w+)\s*\(", py_starter, re.M)
            if m:
                entry = m.group(1)
    if not entry:
        return None
    m = re.search(rf"def\s+{re.escape(entry)}\s*\(([^)]*)\)", py_starter)
    if not m:
        return None
    raw = [p.strip().split("=")[0].strip() for p in m.group(1).split(",")]
    params = [p for p in raw if p and p != "self"]
    return entry, params


def _strip_cpp_comments(code: str) -> str:
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    return re.sub(r"//[^\n]*", "", code)


def _split_cpp_params(raw: str) -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    for ch in raw:
        if ch in "<([{":
            depth += 1
        elif ch in ">)]}":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        parts.append("".join(cur))
    return parts


def _normalize_cpp_type(decl: str) -> str:
    t = re.sub(r"\b(const|volatile|struct|class|static|inline)\b", " ", decl)
    t = t.replace("&", " ").replace("*", " ")
    t = re.sub(r"\bstd::", "", t)
    return " ".join(t.split())


def _parse_cpp_param(raw: str) -> dict | None:
    p = " ".join(raw.strip().split())
    if not p or p == "void" or p == "...":
        return None
    p = p.split("=")[0].strip()
    is_array = bool(re.search(r"\[\s*\]\s*$", p))
    p = re.sub(r"\[\s*\]\s*$", "", p).strip()
    m = re.match(r"^(.*?)([A-Za-z_]\w*)$", p)
    if m and m.group(1).strip():
        decl = m.group(1).strip()
    else:
        decl = p
    base = _normalize_cpp_type(decl)
    if not base:
        return None
    return {
        "base": base,
        "pointer": ("*" in decl) or is_array,
        "ref": "&" in decl,
    }


def _parse_cpp_signature(starter: str | None, entry: str | None = None) -> dict | None:
    """解析原生 C++ 预置代码中的函数签名（class Solution 方法或顶层函数）。"""
    if not starter:
        return None
    code = _strip_cpp_comments(starter)
    # 1) class Solution { public: Ret name(params) { ... } };
    cls_pat = re.compile(
        r"class\s+Solution\s*\{.*?\bpublic\s*:\s*(?:static\s+|inline\s+)?"
        r"([A-Za-z_][\w:<>,*&\t ]*?)[ \t]+(\w+)[ \t]*\(([^)]*)\)[ \t]*(?:const[ \t]*)?\{",
        re.S,
    )
    candidates: list[dict] = []
    for m in cls_pat.finditer(code):
        params = [p for p in (_parse_cpp_param(x) for x in _split_cpp_params(m.group(3))) if p]
        candidates.append(
            {
                "name": m.group(2),
                "params": params,
                "is_class": True,
                "ret": " ".join(m.group(1).split()),
            }
        )
    # 2) 顶层函数：Ret name(params) { ... }（跳过 main 与预处理指令）
    stripped = "\n".join(line for line in code.splitlines() if not line.strip().startswith("#"))
    fn_pat = re.compile(
        r"(?m)^[ \t]*(?:(?:static|inline)\s+)*"
        r"([A-Za-z_][\w:<>,*&\t ]*?)[ \t]+(\w+)[ \t]*\(([^)]*)\)[ \t]*(?:const[ \t]*)?\{"
    )
    for m in fn_pat.finditer(stripped):
        name = m.group(2)
        if name in ("main", "if", "for", "while", "switch", "catch"):
            continue
        params = [p for p in (_parse_cpp_param(x) for x in _split_cpp_params(m.group(3))) if p]
        candidates.append(
            {
                "name": name,
                "params": params,
                "is_class": False,
                "ret": " ".join(m.group(1).split()),
            }
        )
    if not candidates:
        return None
    if entry:
        for c in candidates:
            if c["name"] == entry:
                return c
    return candidates[0]


def _ensure_cpp_headers(code: str) -> str:
    """为生成的 C++ 代码补齐 bits/stdc++.h 与 using namespace std;，避免缺少头文件编译失败。"""
    lines = code.splitlines()
    if not any("bits/stdc++.h" in line for line in lines):
        lines.insert(0, "#include <bits/stdc++.h>")
    if not re.search(r"\busing\s+namespace\s+std\s*;", code):
        last_inc = -1
        for i, line in enumerate(lines):
            if line.strip().startswith("#include"):
                last_inc = i
        if last_inc >= 0:
            lines.insert(last_inc + 1, "using namespace std;")
        else:
            lines.insert(0, "using namespace std;")
    return "\n".join(lines)


def _infer_type(v, starter: str) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "double"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        if not v:
            return "vector<int>"
        if all(isinstance(x, list) for x in v):
            if all(all(isinstance(y, str) and len(y) == 1 for y in x) for x in v):
                return "vector<vector<char>>"
            return f"vector<{_infer_type(v[0], starter)}>"
        if all(isinstance(x, str) for x in v):
            return "vector<string>"
        if all(isinstance(x, bool) for x in v):
            return "vector<bool>"
        return "vector<int>"
    return "int"


def _param_type(values: list, starter: str) -> str:
    non_none = [v for v in values if v is not None]
    if not non_none:
        return "int"
    if _uses_listnode(starter) and any(isinstance(v, list) for v in non_none):
        return "ListNode*"
    if _uses_treenode(starter) and any(isinstance(v, list) for v in non_none):
        return "TreeNode*"
    return _infer_type(non_none[0], starter)


def _return_type(cases: list[dict], starter: str) -> str:
    if cases and all(c.get("mutate") is not None for c in cases):
        return "void"
    exp = next((c.get("expected") for c in cases if c.get("expected") is not None), None)
    if exp is None:
        return "void"
    if _uses_listnode(starter) and isinstance(exp, list):
        return "ListNode*"
    return _infer_type(exp, starter)


def build_cpp_starter(py_starter: str, cases: list[dict] | None, entry: str | None = None) -> str | None:
    """根据 Python 预置代码与测试用例生成对应的 C++ 预置代码（函数签名 + TODO）。"""
    arg_cases = [c for c in (cases or []) if isinstance(c, dict) and "args" in c]
    if not arg_cases:
        return None
    sig = _parse_python_signature(py_starter or "", entry)
    if not sig:
        return None
    name, params = sig
    n_args = max(len(c.get("args") or []) for c in arg_cases)
    if not params or len(params) != n_args:
        params = [f"arg{i}" for i in range(n_args)]

    ret = _return_type(arg_cases, py_starter or "")
    ptypes = []
    for i in range(n_args):
        vals = [c["args"][i] for c in arg_cases if i < len(c.get("args") or [])]
        ptypes.append(_param_type(vals, py_starter or ""))

    def decl(t: str, pname: str) -> str:
        if t.startswith("vector"):
            return f"{t}& {pname}"
        return f"{t} {pname}"

    param_str = ", ".join(decl(t, p) for t, p in zip(ptypes, params))
    lines = ["#include <bits/stdc++.h>", "using namespace std;", ""]
    if _uses_listnode(py_starter or ""):
        lines += [
            "struct ListNode {",
            "    int val;",
            "    ListNode *next;",
            "    ListNode(int x = 0) : val(x), next(NULL) {}",
            "};",
            "",
        ]
    if _uses_treenode(py_starter or ""):
        lines += [
            "struct TreeNode {",
            "    int val;",
            "    TreeNode *left;",
            "    TreeNode *right;",
            "    TreeNode(int x = 0) : val(x), left(NULL), right(NULL) {}",
            "};",
            "",
        ]
    lines += [
        "class Solution {",
        "public:",
        f"    {ret} {name}({param_str}) {{",
        "        // TODO: 在此实现你的代码",
        "    }",
        "};",
        "",
    ]
    return "\n".join(lines)


# ---------- 代码生成（C++ 字面量 / 序列化） ----------

def _str_lit(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def _char_lit(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _vec_lit(vals: list) -> str:
    return "{" + ",".join(str(int(x)) for x in vals) + "}"


def _initializer_expr(v, ctype: str) -> str:
    t = ctype.strip()
    if t.startswith("vector<") and t.endswith(">"):
        inner = t[len("vector<") : -1].strip()
        if isinstance(v, str) and inner == "char":
            v = list(v)
        if not isinstance(v, (list, tuple)):
            v = []
        return "{" + ",".join(_initializer_expr(x, inner) for x in v) + "}"
    if t == "string":
        return _str_lit(str(v))
    if t == "char":
        return _char_lit(str(v))
    if t == "bool":
        return "true" if v else "false"
    if t in ("double", "float"):
        return repr(float(v))
    if t in ("int", "long", "long long", "short"):
        return str(int(v))
    return str(v)


def _cpp_expr(v, ctype: str, starter: str) -> str:
    if ctype == "ListNode*":
        return f"build_list({_vec_lit(v or [])})"
    if ctype == "TreeNode*":
        vals = [x if x is not None else 0 for x in (v or [])]
        ok = [1 if x is not None else 0 for x in (v or [])]
        return f"build_tree({_vec_lit(vals)}, {_vec_lit(ok)})"
    if ctype.startswith("vector<"):
        return f"{ctype}{_initializer_expr(v, ctype)}"
    if ctype == "string":
        return _str_lit(str(v))
    if ctype == "char":
        return _char_lit(str(v))
    if ctype == "bool":
        return "true" if v else "false"
    if ctype in ("double", "float"):
        return repr(float(v))
    if ctype in ("int", "long", "long long", "short"):
        return str(int(v))
    return "0"


_HARNESS_COMMON = r"""
static string j_quote(const string& s) {
    string out = "\"";
    for (size_t i = 0; i < s.size(); ++i) {
        char c = s[i];
        if (c == '"' || c == '\\') { out += '\\'; out += c; }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else out += c;
    }
    return out + "\"";
}
static string jval(int v) { return to_string(v); }
static string jval(long long v) { return to_string(v); }
static string jval(bool v) { return v ? "true" : "false"; }
static string jval(char v) { string s; s += '"'; s += v; s += '"'; return s; }
static string jval(double v) { ostringstream o; o << v; return o.str(); }
static string jval(const string& v) { return j_quote(v); }
template <typename T>
static string jval(const vector<T>& v) {
    string s = "[";
    for (size_t i = 0; i < v.size(); ++i) {
        if (i) s += ",";
        s += jval(v[i]);
    }
    return s + "]";
}
"""

_LIST_HELPERS = r"""
static ListNode* build_list(const vector<int>& vals) {
    ListNode dummy(0);
    ListNode* cur = &dummy;
    for (size_t i = 0; i < vals.size(); ++i) {
        cur->next = new ListNode(vals[i]);
        cur = cur->next;
    }
    return dummy.next;
}
static vector<int> list_to_vec(ListNode* head) {
    vector<int> out;
    int guard = 0;
    while (head != NULL && guard < 100000) {
        out.push_back(head->val);
        head = head->next;
        ++guard;
    }
    return out;
}
"""

_TREE_HELPERS = r"""
static TreeNode* build_tree(const vector<int>& vals, const vector<int>& ok) {
    if (vals.empty() || ok.empty() || ok[0] == 0) return NULL;
    TreeNode* root = new TreeNode(vals[0]);
    queue<TreeNode*> q;
    q.push(root);
    size_t i = 1;
    while (!q.empty() && i < vals.size()) {
        TreeNode* node = q.front();
        q.pop();
        if (i < vals.size() && ok[i]) {
            node->left = new TreeNode(vals[i]);
            q.push(node->left);
        }
        ++i;
        if (i < vals.size() && ok[i]) {
            node->right = new TreeNode(vals[i]);
            q.push(node->right);
        }
        ++i;
    }
    return root;
}
"""


def _strip_main(code: str) -> str:
    m = re.search(r"^int\s+main\s*\([^)]*\)\s*\{", code, re.M)
    if not m:
        return code
    return code[: m.start()]


def _build_harness(starter: str, cases: list[dict], entry: str | None) -> tuple[str | None, list[dict], list[str]]:
    """返回 (main 代码, 用例列表, 参数类型列表)。支持原生 C++ 预置代码与 Python 预置代码兜底。"""
    arg_cases = [c for c in cases if isinstance(c, dict) and "args" in c]
    if not arg_cases:
        return None, [], []
    starter = starter or ""
    n_args = max(len(c.get("args") or []) for c in arg_cases)

    native_sig = _parse_cpp_signature(starter, entry)
    py_sig = _parse_python_signature(starter, entry)
    if not native_sig and not py_sig:
        return None, [], []

    use_native_params = bool(native_sig and len(native_sig.get("params") or []) == n_args)
    if native_sig:
        name = native_sig["name"]
        is_class = bool(native_sig.get("is_class"))
        ret_raw = native_sig.get("ret") or ""
        ret = _normalize_cpp_type(ret_raw.replace("*", " ")) or "int"
        if "*" in ret_raw:
            ret = ("ListNode" if "ListNode" in ret_raw else "TreeNode" if "TreeNode" in ret_raw else ret) + "*"
    else:
        name, _py_params = py_sig  # type: ignore[misc]
        is_class = bool(re.search(r"class\s+Solution\b", starter))
        ret = _return_type(arg_cases, starter)

    param_infos: list[dict] = []
    for i in range(n_args):
        vals = [c["args"][i] for c in arg_cases if i < len(c.get("args") or [])]
        if use_native_params:
            spec = native_sig["params"][i]  # type: ignore[index]
            param_infos.append({"base": spec["base"], "pointer": bool(spec.get("pointer"))})
        else:
            ptype = _param_type(vals, starter)
            if ptype in ("ListNode*", "TreeNode*"):
                param_infos.append({"base": ptype[:-1], "pointer": True})
            else:
                param_infos.append({"base": ptype, "pointer": False})

    ptypes = [f"{p['base']}*" if p["pointer"] else p["base"] for p in param_infos]

    parts = ["\n// ===== auto judge harness =====\n", _HARNESS_COMMON]
    uses_list = _uses_listnode(starter) or any(p["base"] == "ListNode" for p in param_infos)
    uses_tree = _uses_treenode(starter) or any(p["base"] == "TreeNode" for p in param_infos)
    if uses_list:
        parts.append(_LIST_HELPERS)
    if uses_tree:
        parts.append(_TREE_HELPERS)
    body = ["int main() {", "    ios::sync_with_stdio(false);"]
    for ci, c in enumerate(arg_cases):
        args = c.get("args") or []
        body.append("    {")
        call_args: list[str] = []
        out_exprs: list[str] = []
        for i in range(n_args):
            val = args[i] if i < len(args) else None
            base = param_infos[i]["base"]
            pointer = param_infos[i]["pointer"]
            if base == "ListNode":
                body.append(f"        auto a{i} = build_list({_vec_lit(val or [])});")
                call_expr = out_expr = f"a{i}"
            elif base == "TreeNode":
                vals = [x if x is not None else 0 for x in (val or [])]
                ok = [1 if x is not None else 0 for x in (val or [])]
                body.append(f"        auto a{i} = build_tree({_vec_lit(vals)}, {_vec_lit(ok)});")
                call_expr = out_expr = f"a{i}"
            elif pointer:
                if val is None:
                    body.append(f"        {base}* buf{i} = NULL;")
                    call_expr = out_expr = f"buf{i}"
                elif base == "char" and isinstance(val, str):
                    body.append(f"        string buf{i} = {_str_lit(val)};")
                    call_expr = f"const_cast<char*>(buf{i}.c_str())"
                    out_expr = f"buf{i}"
                elif isinstance(val, list):
                    vt = base if base in ("int", "long", "long long", "short", "double", "float", "char", "bool") else "int"
                    vec_type = f"vector<{vt}>"
                    body.append(f"        {vec_type} buf{i} = {_cpp_expr(val, vec_type, starter)};")
                    call_expr = f"buf{i}.data()"
                    out_expr = f"buf{i}"
                else:
                    scalar = base if base in ("int", "long", "long long", "short", "double", "float", "char", "bool") else "int"
                    body.append(f"        auto buf{i} = {_cpp_expr(val, scalar, starter)};")
                    call_expr = f"&buf{i}"
                    out_expr = f"buf{i}"
            else:
                body.append(f"        auto a{i} = {_cpp_expr(val, base, starter)};")
                call_expr = out_expr = f"a{i}"
            call_args.append(call_expr)
            out_exprs.append(out_expr)
        invoke = f"{'Solution().' if is_class else ''}{name}({', '.join(call_args)})"
        mutate = c.get("mutate")
        if mutate is not None:
            body.append(f"        {invoke};")
            mi = int(mutate)
            expr = out_exprs[mi] if 0 <= mi < len(out_exprs) else f"a{mi}"
            body.append(f'        cout << "@@CASE@@{ci}@@" << jval({expr}) << "\\n";')
        elif ret == "void":
            body.append(f"        {invoke};")
            body.append(f'        cout << "@@CASE@@{ci}@@null" << "\\n";')
        elif ret == "ListNode*":
            body.append(f"        ListNode* r = {invoke};")
            body.append(f'        cout << "@@CASE@@{ci}@@" << jval(list_to_vec(r)) << "\\n";')
        else:
            body.append(f"        {ret} r = {invoke};")
            body.append(f'        cout << "@@CASE@@{ci}@@" << jval(r) << "\\n";')
        body.append("    }")
    body.append("    return 0;")
    body.append("}")
    parts.append("\n".join(body))
    return "".join(parts), arg_cases, ptypes


def run_cpp_judge(
    code: str,
    cases: list[dict],
    timeout: int,
    entry: str | None,
    py_starter: str | None,
    gpp: str,
) -> dict:
    """C++ 正式判分：返回 {cases, stdout, stderr, duration, compile_error}。"""
    total = len(cases)
    fail_cases = [{"passed": False, "got": None, "expected": _short(c.get("expected")), "error": None} for c in cases]
    result = {"cases": fail_cases, "stdout": "", "stderr": "", "duration": 0.0, "compile_error": False}

    harness, arg_cases, _ = _build_harness(py_starter or "", cases, entry)
    if harness is None:
        for c in result["cases"]:
            c["error"] = "无法从题目预置代码推断 C++ 函数签名，请使用 Python 判分或联系管理员补充测试用例"
        return result

    # 只保留 args 型用例参与 C++ 判分，其余（stdin）标记为不支持
    idx_map = [i for i, c in enumerate(cases) if isinstance(c, dict) and "args" in c]
    for i, c in enumerate(cases):
        if i not in idx_map:
            result["cases"][i]["error"] = "C++ 函数判分仅支持函数参数型（args）测试用例"

    full_code = _ensure_cpp_headers(_strip_main(code)) + "\n" + harness
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "main.cpp"
        exe = Path(tmp) / "main.exe"
        src.write_text(full_code, encoding="utf-8")
        try:
            cp = guard.run_limited([gpp, str(src), "-std=c++11", "-o", str(exe)], timeout=30, limit_resources=False)
        except FileNotFoundError:
            result["compile_error"] = True
            result["stderr"] = f"未找到 C++ 编译器：{gpp}"
            for c in result["cases"]:
                c["error"] = "未找到 C++ 编译器"
            return result
        if cp["timed_out"]:
            result["compile_error"] = True
            result["stderr"] = "编译超时"
            for c in result["cases"]:
                c["error"] = "编译超时"
            return result
        if cp["returncode"] != 0:
            result["compile_error"] = True
            result["stderr"] = cp["stderr"]
            for c in result["cases"]:
                c["error"] = "编译错误，请查看 stderr"
            return result

        r = guard.run_limited([str(exe)], timeout=timeout, cwd=tmp)
        result["duration"] = r["duration"]
        if r["timed_out"]:
            result["stderr"] = r["stderr"] or f"运行超时（超过 {timeout} 秒）"
            for c in result["cases"]:
                c["error"] = "运行超时"
            return result
        result["stderr"] = r["stderr"][:2000]
        out_lines = []
        parsed: dict[int, object] = {}
        for line in r["stdout"].splitlines():
            m = re.match(r"^@@CASE@@(\d+)@@(.*)$", line.strip())
            if m:
                ci = int(m.group(1))
                raw = m.group(2)
                try:
                    parsed[ci] = json.loads(raw)
                except Exception:
                    parsed[ci] = raw
            else:
                out_lines.append(line)
        result["stdout"] = "\n".join(out_lines)[:2000]

        for k, ci in enumerate(idx_map):
            c = cases[ci]
            r = result["cases"][ci]
            if k not in parsed:
                r["error"] = "程序异常退出或未输出该用例结果（可能数组越界 / 空指针）"
                continue
            got = parsed[k]
            expected = c.get("expected")
            ok = _deep_equal(_canon(got), _canon(expected)) if c.get("unordered") else _deep_equal(got, expected)
            r["passed"] = bool(ok)
            r["got"] = _short(got)
    return result


def _short(v) -> str:
    try:
        return json.dumps(v, ensure_ascii=False, default=str)[:300]
    except Exception:
        return str(v)[:300]
