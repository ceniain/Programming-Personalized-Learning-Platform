"""从 Hot100 题库 docx 中提取编程题（每题含描述/示例/思路/测试用例/参考代码），入库为 code 类型 question。

支持文件：
- Python高频算法题库（Hot100精选）.docx → python 课程
- C++高频算法题库（Hot100精选）.docx → c 课程
"""
from __future__ import annotations
import json
import re
from pathlib import Path
import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.db.session import SessionLocal
from app.models.course import Course, KnowledgePoint
from app.models.question import Question

UPLOADS = Path(__file__).resolve().parent.parent.parent / ".uploads"

# Hot100 专题 → 知识点名称映射（按课程）
PYTHON_TOPIC_TO_KP = {
    "数组": "列表", "双指针": "列表", "滑动窗口": "字符串", "哈希表": "字典",
    "链表": "列表", "栈": "列表", "队列": "列表", "二叉树": "函数",
    "图": "字典", "回溯": "函数", "动态规划": "函数", "排序查找": "列表",
    "位运算": "运算符与表达式", "二分查找": "循环语句",
}
C_TOPIC_TO_KP = {
    "数组": "数组", "双指针": "数组", "滑动窗口": "字符串", "哈希表": "结构体",
    "链表": "指针", "栈": "指针", "队列": "指针", "二叉树": "结构体",
    "图": "指针", "回溯": "指针", "动态规划": "指针", "排序查找": "数组",
    "位运算": "预处理与位运算", "二分查找": "控制流",
}

DIFFICULTY_TO_LEVEL = {"简单": 1, "中等": 3, "困难": 5}

# 匹配题目标题：1. 【简单】两数之和（LeetCode 1）
QUESTION_HEAD = re.compile(r"^(\d+)\.\s*【(简单|中等|困难)】(.+?)(?:（LeetCode\s*\d+）)?$")
SECTION_HEADS = {"题目描述", "示例", "解题思路", "测试用例", "参考代码（含 main 自测）（含 main 自测）", "参考代码（含 main 自测）"}


def iter_blocks(doc):
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            yield "p", Paragraph(child, doc)
        elif child.tag.endswith("}tbl"):
            yield "tbl", Table(child, doc)


def table_to_examples(table: Table) -> str:
    """把示例/测试用例表格转成 '输入: ... 输出: ...' 文本。"""
    lines = []
    for row in table.rows:
        cells = [c.text.strip() for c in row.cells]
        if any(cells):
            lines.append(" | ".join(cells))
    return "\n".join(lines)


def parse_hot100(doc, course_code: str) -> list[dict]:
    """解析 Hot100 docx 为题目列表。"""
    blocks = list(iter_blocks(doc))
    # 找到所有题目起始 index（按段落）
    q_starts = []
    for i, (kind, block) in enumerate(blocks):
        if kind == "p":
            m = QUESTION_HEAD.match(block.text.strip())
            if m:
                q_starts.append((i, m))

    questions = []
    for idx, (start_i, m) in enumerate(q_starts):
        end_i = q_starts[idx + 1][0] if idx + 1 < len(q_starts) else len(blocks)
        num, diff_str, title = m.group(1), m.group(2), m.group(3).strip()
        diff_level = DIFFICULTY_TO_LEVEL.get(diff_str, 2)

        # 解析该题范围内的段落与表格
        sections = {"题目描述": [], "示例": [], "解题思路": [], "测试用例": [], "参考代码": []}
        current_section = None
        for j in range(start_i + 1, end_i):
            kind, block = blocks[j]
            if kind == "p":
                text = block.text.strip()
                if not text:
                    continue
                if text in SECTION_HEADS:
                    current_section = "参考代码" if "参考代码" in text else text
                    continue
                if current_section:
                    sections[current_section].append(text)
            elif kind == "tbl":
                # 表格归到当前 section（示例/测试用例/参考代码都是单格表格）
                if current_section in ("示例", "测试用例", "参考代码"):
                    sections[current_section].append(table_to_examples(block))

        description = "\n".join(sections["题目描述"])
        examples = "\n".join(sections["示例"])
        idea = "\n".join(sections["解题思路"])
        test_cases_text = "\n".join(sections["测试用例"])
        ref_code = "\n".join(sections["参考代码"])

        if not description or not ref_code:
            continue

        # 构造 test_cases_json：从示例表格提取
        # Hot100 示例格式通常是 "输入: nums=[2,7,11,15], target=9 | 输出: [0,1]"
        test_cases = []
        for line in test_cases_text.split("\n"):
            line = line.strip()
            if not line:
                continue
            # 简单尝试提取 input/output
            m_in = re.search(r"输入[:：]\s*(.+?)(?:\s*\|\s*输出[:：]|$)", line)
            m_out = re.search(r"输出[:：]\s*(.+?)$", line)
            if m_in and m_out:
                test_cases.append({"input": m_in.group(1).strip(), "expected": m_out.group(1).strip()})

        questions.append({
            "title": title,
            "difficulty": diff_level,
            "difficulty_str": diff_str,
            "description": description,
            "examples": examples,
            "idea": idea,
            "test_cases": test_cases,
            "ref_code": ref_code,
        })
    return questions


def import_file(filename: str, course_code: str, topic_map: dict) -> int:
    doc = docx.Document(UPLOADS / filename)
    questions = parse_hot100(doc, course_code)
    print(f"\n解析 {filename}: 提取 {len(questions)} 道编程题")

    db = SessionLocal()
    try:
        course = db.query(Course).filter(Course.code == course_code).first()
        if not course:
            print(f"  课程 {course_code} 不存在，跳过")
            return 0

        # 找一个合适的 kp（按专题默认映射到一个 kp，这里简单挂到课程第一个 kp）
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id).all()
        if not kps:
            print(f"  课程 {course_code} 无知识点，跳过")
            return 0
        default_kp = kps[0]

        imported = 0
        for q in questions:
            # 检查是否已存在（按标题）
            existing = db.query(Question).filter(
                Question.course_id == course.id,
                Question.type == "code",
                Question.stem.like(f"%{q['title']}%"),
            ).first()
            if existing:
                continue

            stem = f"【{q['difficulty_str']}】{q['title']}\n\n{q['description']}\n\n示例：\n{q['examples']}\n\n思路：{q['idea']}"
            tc_json = json.dumps(q["test_cases"], ensure_ascii=False) if q["test_cases"] else "[]"
            question = Question(
                course_id=course.id,
                kp_id=default_kp.id,
                type="code",
                stem=stem,
                options_json=json.dumps({}),
                answer="",
                explanation=q["idea"],
                difficulty=q["difficulty"],
                test_cases_json=tc_json,
                starter_code=q["ref_code"],
                language=course.language,
            )
            db.add(question)
            imported += 1
        db.commit()
        print(f"  实际导入 {imported} 道（跳过已存在 {len(questions) - imported} 道）")
        return imported
    finally:
        db.close()


if __name__ == "__main__":
    n1 = import_file("Python高频算法题库（Hot100精选）.docx", "python", PYTHON_TOPIC_TO_KP)
    n2 = import_file("C++高频算法题库（Hot100精选）.docx", "c", C_TOPIC_TO_KP)
    print(f"\n总计导入 {n1 + n2} 道 Hot100 编程题")
