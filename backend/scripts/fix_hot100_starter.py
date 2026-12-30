"""把 Hot100 题的 starter_code 从『完整答案』改成『函数签名 + pass』，并从参考答案的 assert 块解析 test_cases。

策略：
- 仅处理 type='code' 且 starter_code 中包含 'if __name__' 的题
- starter_code: 截到第一个顶层 def 行，保留函数签名行 + docstring（若有），函数体替换为 '    pass'
- test_cases: 从参考答案的 assert 块解析（格式较多样，本脚本只支持最简单的「单函数 + 位置参数调用」）
"""
from __future__ import annotations
import json
import re
from app.db.session import SessionLocal
from app.models.question import Question


def strip_starter(starter_code: str) -> str:
    """保留第一个 def 行 + docstring，函数体替换为 pass。"""
    lines = starter_code.split("\n")
    out = []
    in_def = False
    docstring_done = False
    for line in lines:
        # 遇到第一个顶层 def 行
        if not in_def and re.match(r"^def ", line):
            out.append(line)
            in_def = True
            continue
        if in_def and not docstring_done:
            # 跳过 docstring 行（""" ... """）
            stripped = line.strip()
            if stripped.startswith('"""') or stripped.startswith("'''"):
                # 单行 docstring
                if stripped.count('"""') >= 2 or stripped.count("'''") >= 2:
                    docstring_done = True
                out.append(line)
                continue
            # 缩进的非 docstring 行 → 函数体开始了
            if line.startswith(" ") or line.startswith("\t"):
                # 不复制原函数体，直接插入 pass 并结束
                out.append("    pass")
                docstring_done = True
                continue
            else:
                # 顶层空行/其他 → 函数体前
                out.append(line)
                continue
        if in_def and docstring_done:
            break
    return "\n".join(out).rstrip() + "\n"


def parse_asserts(starter_code: str) -> list[dict]:
    """从 'if __name__ == "__main__":' 块解析 assert 测试用例。
    支持格式：
      assert func_name(args) == expected
      assert func_name(args)  # 隐含 True
    """
    m = re.search(r'if __name__ == .__main__.:\s*\n((?:\s+.+\n?)+)', starter_code)
    if not m:
        return []
    block = m.group(1)
    cases = []
    # 找赋值行 a = [...], b = [...] 等变量
    vars_map: dict[str, str] = {}
    for line in block.split("\n"):
        line = line.strip()
        vm = re.match(r"^(\w+)\s*=\s*(.+)$", line)
        if vm and not line.startswith("assert"):
            vars_map[vm.group(1)] = vm.group(2)
    # 找 assert 行
    for line in block.split("\n"):
        line = line.strip()
        am = re.match(r"^assert\s+(\w+)\((.*?)\)\s*==\s*(.+)$", line)
        if am:
            func_name = am.group(1)
            args_str = am.group(2)
            expected_str = am.group(3)
            # 把变量名替换为实际值
            for v, val in vars_map.items():
                args_str = re.sub(rf"\b{v}\b", val, args_str)
                expected_str = re.sub(rf"\b{v}\b", val, expected_str)
            cases.append({
                "input": f"call: {func_name}({args_str})",
                "expected": expected_str,
            })
    return cases


def main():
    db = SessionLocal()
    questions = db.query(Question).filter(
        Question.type == "code",
        Question.starter_code.like("%if __name__%"),
    ).all()
    print(f"找到 {len(questions)} 道题需要处理")
    updated = 0
    for q in questions:
        new_starter = strip_starter(q.starter_code)
        new_tests = parse_asserts(q.starter_code)
        if new_starter != q.starter_code or new_tests:
            q.starter_code = new_starter
            if new_tests:
                q.test_cases_json = json.dumps(new_tests, ensure_ascii=False)
            db.add(q)
            updated += 1
    db.commit()
    print(f"已更新 {updated} 道题")
    db.close()


if __name__ == "__main__":
    main()
