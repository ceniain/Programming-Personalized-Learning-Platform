"""修复 C 语言方向编程题：原始 starter_code 实际是 C++ 完整答案 + main 自测。

处理逻辑（幂等）：
1. 把 language='c' 且 starter 含 C++ 特征（using namespace std / bits/stdc++.h）的题目标记为 cpp；
2. 剥离 starter 中的函数/方法实现体，替换为 TODO 注释；删除原 main 自测与测试辅助函数，换成最小 main 骨架；
3. 用 g++ -std=c++11 编译校验新 starter，全部通过后写库。

用法：
    python scripts/fix_c_questions.py            # 仅预演打印
    python scripts/fix_c_questions.py --apply    # 写库
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal
from app.models.question import Question
from app.services.sandbox import executor

MAIN_STUB = (
    "int main() {\n"
    "    // 可在此编写自己的测试代码（使用 cin / cout），然后点击运行查看输出\n"
    "    return 0;\n"
    "}\n"
)

FUNC_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<sig>(?:[\w:<>&*]+[ \t]+)+[\w:~]+\s*\([^;{}]*\))\s*\{",
    re.M,
)


def _skip_literal(text: str, i: int) -> int:
    """跳过从 i 开始的字符串/字符字面量，返回结束后位置。"""
    quote = text[i]
    i += 1
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == quote:
            return i + 1
        i += 1
    return i


def _match_brace(text: str, open_idx: int) -> int:
    """返回与 open_idx 处 '{' 匹配的 '}' 下标（忽略字符串、字符、注释中的括号）。"""
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in "\"'":
            i = _skip_literal(text, i)
            continue
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _strip_func_bodies(text: str) -> str:
    """把 text 中所有匹配 FUNC_RE 的函数体替换为 TODO（从后往前替换保持下标稳定）。"""
    matches = list(FUNC_RE.finditer(text))
    for m in reversed(matches):
        brace_start = m.end() - 1
        brace_end = _match_brace(text, brace_start)
        if brace_end < 0:
            continue
        indent = m.group("indent")
        body = "{\n" + indent + "    // TODO: 在此实现你的代码\n" + indent + "}"
        text = text[:brace_start] + body + text[brace_end + 1 :]
    return text


def _split_top_level(text: str) -> list[str]:
    """按顶层声明/函数切分文本（顶层：预处理指令、using、struct/class 定义、函数定义）。"""
    items: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        # 跳过空白与注释
        while i < n and text[i] in " \t\n\r":
            i += 1
        if i >= n:
            break
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        start = i
        if text[i] == "#":
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
            items.append(text[start:i].strip())
            continue
        depth = 0
        while i < n:
            ch = text[i]
            if ch in "\"'":
                i = _skip_literal(text, i)
                continue
            if text.startswith("//", i):
                j = text.find("\n", i)
                i = n if j < 0 else j + 1
                continue
            if text.startswith("/*", i):
                j = text.find("*/", i + 2)
                i = n if j < 0 else j + 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    i += 1
                    # 吞掉紧跟的 ';'（struct/class 定义结尾）
                    j = i
                    while j < n and text[j] in " \t":
                        j += 1
                    if j < n and text[j] == ";":
                        i = j + 1
                    break
            elif ch == ";" and depth == 0:
                i += 1
                break
            i += 1
        items.append(text[start:i].strip())
    return items


def strip_starter(src: str) -> tuple[str, list[str]]:
    """返回 (新 starter, 剥离的函数签名列表)。"""
    text = src.replace("\r\n", "\n")
    # 1) 去掉 main 自测及其后的专题注释
    m_main = re.search(r"^int\s+main\s*\([^)]*\)\s*\{", text, re.M)
    if m_main:
        text = text[: m_main.start()]
    text = text.rstrip() + "\n"

    items = _split_top_level(text)
    has_class = any(re.match(r"^class\s+\w+", it) for it in items)

    kept: list[str] = []
    sigs: list[str] = []
    for it in items:
        if it.startswith("#") or it.startswith("using ") or it.startswith("typedef ") or it.startswith("struct "):
            kept.append(it)
            continue
        if re.match(r"^class\s+\w+", it):
            # 保留类声明，剥离所有方法实现体
            for m in FUNC_RE.finditer(it):
                sigs.append(m.group("sig").strip())
            kept.append(_strip_func_bodies(it))
            continue
        if "(" in it and it.endswith("}"):
            # 顶层函数：有类时视为测试辅助函数直接丢弃；无类时保留签名、剥离实现体
            for m in FUNC_RE.finditer(it):
                sigs.append(m.group("sig").strip())
            if not has_class:
                kept.append(_strip_func_bodies(it))
            continue
        kept.append(it)

    new_text = "\n\n".join(kept).rstrip() + "\n\n" + MAIN_STUB
    return new_text, sigs


def main() -> None:
    apply = "--apply" in sys.argv
    db = SessionLocal()
    qs = (
        db.query(Question)
        .filter(Question.type == "code", Question.language == "c")
        .order_by(Question.id)
        .all()
    )
    backup: dict[int, str] = {}
    ok_count = 0
    for q in qs:
        src = q.starter_code or ""
        if "using namespace std" not in src and "bits/stdc++.h" not in src:
            print(f"[skip] id={q.id} 不是 C++ 代码")
            continue
        new_src, sigs = strip_starter(src)
        r = executor.run_code("cpp", new_src)
        compiled = not r.get("compile_error") and not r.get("stderr")
        if not compiled:
            print(f"[FAIL] id={q.id} sigs={sigs} 编译失败：{r.get('stderr')[:200]}")
            continue
        ok_count += 1
        print(f"[ok] id={q.id} sigs={sigs} lang c->cpp")
        if apply:
            backup[q.id] = src
            q.language = "cpp"
            q.starter_code = new_src
    print(f"\n共 {len(qs)} 道 C 题，校验通过 {ok_count} 道")
    if apply:
        db.commit()
        out = Path(__file__).with_name("_c_starter_backup.json")
        out.write_text(json.dumps(backup, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写库，原始 starter 备份到 {out}")


if __name__ == "__main__":
    main()
