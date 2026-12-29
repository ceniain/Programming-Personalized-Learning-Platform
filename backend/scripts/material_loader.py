"""从 .uploads 的讲义与题库 docx 中提取教材文档与结构化题目。

仅用于演示数据初始化（seed_demo.py）与资料导入，不参与运行时请求。
"""

from __future__ import annotations

import re
from pathlib import Path

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

UPLOADS_DIR = Path(__file__).resolve().parent.parent.parent / ".uploads"

# 课程编码 -> (讲义文件名, 知识库文档标题)
LECTURES = {
    "python": ("Python程序设计教程.docx", "Python 程序设计教程"),
    "c": ("C语言程序设计.docx", "C 语言程序设计讲义"),
    "ds": ("数据结构（C语言描述）复习讲义 (2).docx", "数据结构（C 语言描述）复习讲义"),
    "net": ("计算机网络系统讲义 (1).docx", "计算机网络系统讲义"),
}

BANK_FILES = {
    "python": "Python程序设计练习题集（含参考答案与解析）.docx",
    "c": "C语言程序设计题库（含答案解析与参考代码）.docx",
    "ds": "数据结构（C语言描述）复习讲义 (2).docx",
    "net": "计算机网络综合测试卷（含参考答案与评分标准） (1).docx",
}


def _iter_blocks(doc):
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            yield "p", Paragraph(child, doc)
        elif child.tag.endswith("}tbl"):
            yield "tbl", Table(child, doc)


def _table_text(table) -> str:
    rows = []
    for row in table.rows:
        cells = [c.text.strip() for c in row.cells]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows).strip()


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


# ==================== 知识点映射（按课程） ====================

def _match_rules(text: str, rules: list[tuple[str, list[str]]], default: str) -> str:
    for kp, keywords in rules:
        if any(k in text for k in keywords):
            return kp
    return default


PYTHON_KP_RULES = [
    ("面向对象", ["面向对象", "类变量", "实例变量", "魔术方法", "__str__", "__repr__", "继承", "self."]),
    ("模块与包", ["__name__", "模块", "import"]),
    ("异常处理", ["异常", "try", "except", "raise"]),
    ("文件操作", ["文件", "open(", "with ", "encoding"]),
    ("函数", ["函数", "默认参数", "闭包", "作用域", "lambda", "参数", "递归", "局部", "全局"]),
    ("字典", ["字典", "dict", "集合", "set", "可哈希", "哈希", "键"]),
    ("字符串", ["字符串", "切片", "成员运算", "in ", "str"]),
    ("列表", ["列表", "推导式", "拷贝", "元组", "解包", "引用", "sorted", "排序", "list"]),
    ("循环语句", ["循环", "遍历", "for ", "while", "range", "生成器", "yield", "迭代"]),
    ("条件语句", ["条件", "if ", "else", "elif"]),
    ("运算符与表达式", ["浮点", "运算", "位运算", "整数", "=="]),
]

C_SECTION_KP = [
    ("数据类型", "基本语法与数据类型"),
    ("运算符", "运算符与表达式"),
    ("控制", "控制流"),
    ("流程", "控制流"),
    ("函数", "函数"),
    ("数组", "数组"),
    ("指针", "指针"),
    ("字符串", "字符串"),
    ("结构体", "结构体"),
    ("内存", "动态内存管理"),
    ("文件", "文件操作"),
    ("预处理", "预处理与位运算"),
    ("位运算", "预处理与位运算"),
]

C_KP_RULES = [
    ("动态内存管理", ["malloc", "free", "动态内存", "内存泄漏", "野指针", "calloc", "realloc", "堆上"]),
    ("文件操作", ["文件", "fopen", "fclose", "fread", "fwrite", "fprintf", "fscanf"]),
    ("预处理与位运算", ["预处理", "#define", "宏", "位运算", "按位", "移位", "<<", ">>", "补码", "位操作"]),
    ("结构体", ["结构体", "struct", "联合", "union", "typedef", "->"]),
    ("指针", ["指针", "地址", "解引用"]),
    ("字符串", ["字符串", "strlen", "strcpy", "strcmp", "strcat", "\\0", "字符数组"]),
    ("数组", ["数组", "下标", "二维"]),
    ("函数", ["函数", "递归", "形参", "实参", "static", "返回值"]),
    ("控制流", ["switch", "case", "break", "continue", "循环", "while", "goto", "分支", "if"]),
    ("运算符与表达式", ["运算符", "表达式", "自增", "自减", "优先级", "类型转换", "++", "--", "sizeof"]),
    ("基本语法与数据类型", ["数据类型", "变量", "常量", "标识符", "int", "char", "float", "double", "printf", "scanf", "进制"]),
]

DS_KP_RULES = [
    ("串", ["串", "KMP", "next 数组", "nextval", "朴素匹配", "模式匹配"]),
    ("排序", ["排序", "堆", "归并", "基数", "希尔", "冒泡", "稳定性", "选择排序", "插入排序"]),
    ("查找", ["查找", "散列", "哈希", "B 树", "B+ 树", "折半", "分块", "ASL", "装填因子", "索引"]),
    ("图", ["图", "邻接", "DFS", "BFS", "Prim", "Kruskal", "Dijkstra", "Floyd", "拓扑", "关键路径", "最小生成树", "最短路径", "并查集", "顶点"]),
    ("树", ["树", "AVL", "哈夫曼", "遍历", "结点", "叶子", "森林", "线索", "平衡因子", "BST", "完全二叉树", "左孩子", "右孩子"]),
    ("栈与队列", ["栈", "队列", "后缀表达式", "括号", "递归", "迷宫", "双端队列"]),
    ("线性表", ["线性表", "顺序表", "链表", "存储密度", "静态链表", "头结点"]),
]

NET_KP_RULES = [
    ("应用层协议", ["HTTP", "HTTPS", "DNS", "FTP", "SMTP", "应用层", "域名", "Cookie", "Session", "URL"]),
    ("传输层", ["TCP", "UDP", "握手", "挥手", "TIME_WAIT", "拥塞", "流量控制", "滑动窗口", "端口", "字节流", "停止等待", "可靠传输", "MSL", "RTT", "慢启动"]),
    ("网络层", ["IP 地址", "IP协议", "IP 协议", "IPv4", "IPv6", "子网", "路由", "ARP", "DHCP", "NAT", "ICMP", "OSPF", "RIP", "BGP", "网络层", "分组转发", "私有地址", "最长前缀", "CIDR", "掩码", "虚电路", "数据报", "路由器"]),
    ("数据链路层", ["数据链路层", "交换机", "MAC", "CRC", "帧", "以太网", "VLAN", "成帧", "差错", "广播域", "集线器"]),
    ("物理层", ["物理层", "奈奎斯特", "香农", "复用", "双绞线", "光纤", "码元", "波特", "信噪比", "带宽", "调制", "传输介质"]),
    ("网络安全入门", ["安全", "加密", "签名", "防火墙", "攻击", "病毒", "入侵", "认证", "数字证书", "RSA", "AES"]),
    ("OSI 参考模型", ["OSI", "体系结构", "七层", "协议三要素", "协议数据单元", "PDU", "交换方式", "电路交换", "报文交换", "分组交换", "性能指标"]),
    ("TCP/IP 协议栈", ["TCP/IP", "协议栈", "网际层", "网络接口层"]),
]


def _python_kp(text: str) -> str:
    return _match_rules(text, PYTHON_KP_RULES, "变量与数据类型")


def _c_kp_from_section(section: str) -> str | None:
    for key, kp in C_SECTION_KP:
        if key in section:
            return kp
    return None


def _c_kp(text: str, section: str = "") -> str:
    kp = _c_kp_from_section(section)
    if kp:
        return kp
    return _match_rules(text, C_KP_RULES, "基本语法与数据类型")


def _c_code_kp(title: str, req: str) -> str:
    rules = [
        ("动态内存管理", ["链表", "malloc", "动态"]),
        ("文件操作", ["文件"]),
        ("结构体", ["结构体"]),
        ("字符串", ["字符串", "回文", "atoi", "单词", "字符"]),
        ("指针", ["指针"]),
        ("数组", ["数组", "矩阵", "括号", "约瑟夫", "排序", "查找", "逆序"]),
        ("函数", ["递归", "阶乘", "公约数", "公倍数", "斐波那契"]),
        ("控制流", ["闰年", "等级", "素数"]),
    ]
    return _match_rules(title + " " + req, rules, "控制流")


def _ds_kp(text: str) -> str:
    return _match_rules(text, DS_KP_RULES, "线性表")


def _net_kp(text: str) -> str:
    return _match_rules(text, NET_KP_RULES, "OSI 参考模型")


# ==================== 各题库解析 ====================

def _item(qtype: str, stem: str, kp: str, **kw) -> dict:
    return {
        "type": qtype,
        "stem": stem.strip(),
        "kp": kp,
        "options": kw.get("options"),
        "answer": kw.get("answer"),
        "explanation": kw.get("explanation", ""),
        "language": kw.get("language"),
        "starter_code": kw.get("starter_code"),
        "test_cases": kw.get("test_cases"),
        "difficulty": kw.get("difficulty", 2),
    }


def parse_python_bank(path: Path) -> list[dict]:
    """Python 练习题集：22 道单选（含代码片段与答案解析表）。编程题无机器可测样例，不入库。"""
    doc = docx.Document(str(path))
    blocks = list(_iter_blocks(doc))
    mode = "choice"
    current: dict | None = None
    answers: dict[int, tuple[str, str]] = {}
    raw_questions: list[dict] = []

    for kind, b in blocks:
        if kind == "p":
            text = b.text.strip()
            if not text:
                continue
            style = b.style.name
            if style.startswith("Heading"):
                if "参考答案" in text:
                    if current:
                        raw_questions.append(current)
                        current = None
                    mode = "answers"
                elif "编程题" in text:
                    mode = "skip"
                continue
            if mode == "answers":
                m = re.match(r"^\|\s*(\d+)\s*\|\s*([A-D])\s*\|\s*(.+?)\s*\|?$", text)
                if m:
                    answers[int(m.group(1))] = (m.group(2), m.group(3).strip())
                continue
            if mode != "choice":
                continue
            m = re.match(r"^(\d+)[．.]\s*(.+)$", text, re.S)
            if m and not text.startswith(("A．", "B．", "C．", "D．")):
                if current:
                    raw_questions.append(current)
                current = {"no": int(m.group(1)), "title": _norm(m.group(2)), "stem_parts": [], "options": {}}
                continue
            m = re.match(r"^([A-D])[．.]\s*(.+)$", text, re.S)
            if m and current and m.group(1) not in current["options"]:
                current["options"][m.group(1)] = m.group(2).strip()
                continue
            if current:
                current["stem_parts"].append(text)
        else:
            if mode != "choice" or current is None:
                continue
            txt = _table_text(b)
            if txt:
                current["stem_parts"].append("```python\n" + txt + "\n```")
    if current:
        raw_questions.append(current)

    items = []
    for q in raw_questions:
        no = q["no"]
        if no not in answers or len(q["options"]) < 4:
            continue
        answer, explanation = answers[no]
        stem = f"【{q['title']}】\n" + "\n".join(q["stem_parts"]) if q["stem_parts"] else f"【{q['title']}】"
        items.append(
            _item(
                "concept",
                stem,
                _python_kp(q["title"] + " " + " ".join(q["stem_parts"])),
                options=[q["options"][k] for k in "ABCD"],
                answer=answer,
                explanation=explanation,
                difficulty=2,
            )
        )
    return items


def parse_c_bank(path: Path) -> list[dict]:
    """C 语言题库：63 道单选（按模块分组，答案解析在表格中）+ 24 道编程题（含输入输出样例与参考代码）。"""
    doc = docx.Document(str(path))
    blocks = list(_iter_blocks(doc))
    items: list[dict] = []
    section = ""
    mode = "choice"
    current: dict | None = None
    code_state: dict | None = None
    expect: str | None = None

    def finish_code(state: dict) -> dict | None:
        if not state or not state.get("req"):
            return None
        inp = (state.get("input") or "").strip()
        out = (state.get("output") or "").strip()
        cases = [{"input": inp + "\n", "expected": out}] if inp and out else None
        level = state.get("level", "")
        diff = 2 if "基础" in level else 4 if "综合" in level else 3
        ref = state.get("ref") or ""
        return _item(
            "code",
            f"【{level}】{state['title']}\n{state['req']}",
            _c_code_kp(state["title"], state["req"]),
            language="c",
            starter_code="#include <stdio.h>\n\nint main() {\n    \n    return 0;\n}\n",
            test_cases=cases,
            explanation=("参考代码：\n```c\n" + ref + "\n```") if ref else "",
            difficulty=diff,
        )

    for kind, b in blocks:
        if kind == "p":
            text = b.text.strip()
            if not text:
                continue
            style = b.style.name
            if style.startswith("Heading") or text.startswith(("第一部分", "第二部分")):
                if "第二部分" in text:
                    current = None
                    mode = "code"
                    continue
                if mode == "choice" and style.startswith("Heading"):
                    section = text
                continue
            if mode == "choice":
                m = re.match(r"^(\d+)\.\s*(.+)$", text, re.S)
                if m:
                    current = {"no": int(m.group(1)), "stem_parts": [_norm(m.group(2))], "options": {}, "section": section}
                    continue
                m = re.match(r"^([A-D])[.．]\s*(.+)$", text, re.S)
                if m and current and m.group(1) not in current["options"]:
                    current["options"][m.group(1)] = m.group(2).strip()
                    continue
                if current and not current["options"]:
                    current["stem_parts"].append(text)
            else:
                m = re.match(r"^P(\d+)\s+【(.+?)】\s*(.+)$", text)
                if m:
                    done = finish_code(code_state) if code_state else None
                    if done:
                        items.append(done)
                    code_state = {"no": int(m.group(1)), "level": m.group(2).strip(), "title": m.group(3).strip(), "req": "", "input": "", "output": "", "ref": ""}
                    expect = None
                    continue
                if text == "题目要求":
                    expect = "requirement"
                    continue
                if text == "输入示例":
                    expect = "input"
                    continue
                if text == "输出示例":
                    expect = "output"
                    continue
                if text.startswith("参考代码"):
                    expect = "code"
                    continue
                if code_state and expect == "requirement":
                    code_state["req"] = text
                    expect = None
        else:
            txt = _table_text(b)
            if not txt:
                continue
            if mode == "choice":
                if current is not None and txt.startswith("答案解析"):
                    m = re.search(r"答案[：:]\s*([A-D])", txt)
                    if m and len(current["options"]) >= 4:
                        answer = m.group(1)
                        body = txt.replace("答案解析", "", 1).strip()
                        explanation = re.split(r"[。.．]", body, maxsplit=1)
                        exp = explanation[1].strip() if len(explanation) > 1 else body
                        stem = "\n".join(current["stem_parts"])
                        items.append(
                            _item(
                                "concept",
                                stem,
                                _c_kp(stem, current.get("section", "")),
                                options=[current["options"][k] for k in "ABCD"],
                                answer=answer,
                                explanation=exp,
                                difficulty=2,
                            )
                        )
                    current = None
                elif current is not None:
                    current["stem_parts"].append("```c\n" + txt + "\n```")
            elif code_state is not None and expect in ("input", "output", "code"):
                key = "ref" if expect == "code" else expect
                code_state[key] = txt
                expect = None

    done = finish_code(code_state) if code_state else None
    if done:
        items.append(done)
    return items


def parse_ds_bank(path: Path) -> list[dict]:
    """数据结构讲义第八章：25 道选择题（答案与解析在 8.3 节）。"""
    doc = docx.Document(str(path))
    blocks = list(_iter_blocks(doc))
    mode = "skip"
    current: dict | None = None
    raw: list[dict] = []
    answers: dict[int, tuple[str, str]] = {}

    for kind, b in blocks:
        if kind != "p":
            continue
        text = b.text.strip()
        if not text:
            continue
        style = b.style.name
        if style.startswith("Heading"):
            if "8.1" in text and "选择题" in text:
                mode = "choice"
            elif "8.2" in text:
                mode = "skip"
                if current:
                    raw.append(current)
                    current = None
            elif "8.3" in text:
                mode = "answers"
                if current:
                    raw.append(current)
                    current = None
            elif "8.4" in text:
                mode = "skip"
            continue
        if mode == "choice":
            m = re.match(r"^(\d+)\.\s*(.+)$", text)
            if m and not re.match(r"^[A-D][.．]", text):
                if current:
                    raw.append(current)
                current = {"no": int(m.group(1)), "stem": m.group(2).strip(), "options": {}}
                continue
            m = re.match(r"^([A-D])[.．]\s*(.+)$", text)
            if m and current and m.group(1) not in current["options"]:
                current["options"][m.group(1)] = m.group(2).strip()
        elif mode == "answers":
            m = re.match(r"^(\d+)\.\s*答案\s*([A-D])[。.．]?\s*(.+)$", text)
            if m:
                answers[int(m.group(1))] = (m.group(2), m.group(3).strip())

    items = []
    for q in raw:
        if q["no"] not in answers or len(q["options"]) < 4:
            continue
        answer, explanation = answers[q["no"]]
        items.append(
            _item(
                "concept",
                q["stem"],
                _ds_kp(q["stem"]),
                options=[q["options"][k] for k in "ABCD"],
                answer=answer,
                explanation=explanation,
                difficulty=2,
            )
        )
    return items


def _split_net_options(text: str) -> list[str]:
    found = re.findall(r"([A-D])[．.]\s*(.+?)(?=\s*[A-D][．.]|\s*$)", text)
    mapping = {k: v.strip() for k, v in found}
    if len(mapping) < 4:
        return []
    return [mapping[k] for k in "ABCD"]


def parse_net_bank(path: Path) -> list[dict]:
    """计算机网络综合测试卷：25 道单选 + 10 道判断（判断题转成二选一）。其余题型不纳入当前判分体系。"""
    doc = docx.Document(str(path))
    blocks = list(_iter_blocks(doc))
    mode = "skip"
    current: dict | None = None
    raw: list[dict] = []
    answers: dict[int, tuple[str, str]] = {}
    judge_answers: dict[int, tuple[bool, str]] = {}

    for kind, b in blocks:
        if kind != "p":
            continue
        text = b.text.strip()
        if not text:
            continue
        style = b.style.name
        if style.startswith("Heading"):
            if "参考答案" in text:
                mode = "answers"
                if current:
                    raw.append(current)
                    current = None
                continue
            if mode in ("answers", "ans_single", "ans_judge", "ans_other"):
                if "单项选择题" in text:
                    mode = "ans_single"
                elif "判断题" in text:
                    mode = "ans_judge"
                else:
                    mode = "ans_other"
                continue
            if "单项选择题" in text:
                mode = "single"
                continue
            if "多项选择题" in text:
                mode = "skip"
                continue
            if "判断题" in text:
                mode = "judge"
                continue
            if any(k in text for k in ("填空题", "简答题", "附加题")):
                mode = "skip"
                continue
            continue
        if mode == "single":
            m = re.match(r"^(\d+)[．.]\s*(.+)$", text)
            if m:
                if current:
                    raw.append(current)
                current = {"no": int(m.group(1)), "stem": m.group(2).strip(), "options": [], "kind": "choice"}
                continue
            opts = _split_net_options(text)
            if opts and current is not None:
                current["options"] = opts
        elif mode == "judge":
            m = re.match(r"^(\d+)[．.]\s*(.+)$", text)
            if m:
                if current:
                    raw.append(current)
                current = {"no": int(m.group(1)), "stem": m.group(2).strip(), "options": ["√ 正确", "× 错误"], "kind": "judge"}
        elif mode == "ans_single":
            m = re.match(r"^(\d+)[．.]\s*([A-D])[\s　]*【解析】\s*(.+)$", text)
            if m:
                answers[int(m.group(1))] = (m.group(2), m.group(3).strip())
        elif mode == "ans_judge":
            m = re.match(r"^(\d+)[．.]\s*([√×])[\s　]*(.+)$", text)
            if m:
                judge_answers[int(m.group(1))] = (m.group(2) == "√", m.group(3).strip())

    if current:
        raw.append(current)

    items = []
    for q in raw:
        no = q["no"]
        if q["kind"] == "choice":
            if no not in answers or len(q["options"]) < 4:
                continue
            answer, explanation = answers[no]
            items.append(
                _item(
                    "concept",
                    q["stem"],
                    _net_kp(q["stem"]),
                    options=q["options"],
                    answer=answer,
                    explanation=explanation,
                    difficulty=2,
                )
            )
        else:
            if no not in judge_answers:
                continue
            is_true, explanation = judge_answers[no]
            items.append(
                _item(
                    "concept",
                    q["stem"],
                    _net_kp(q["stem"]),
                    options=q["options"],
                    answer="A" if is_true else "B",
                    explanation=explanation,
                    difficulty=1,
                )
            )
    return items


PARSERS = {
    "python": parse_python_bank,
    "c": parse_c_bank,
    "ds": parse_ds_bank,
    "net": parse_net_bank,
}


def load_bank(course_code: str) -> list[dict]:
    path = UPLOADS_DIR / BANK_FILES[course_code]
    if not path.exists():
        print(f"[跳过] 题库文件不存在: {path.name}")
        return []
    return PARSERS[course_code](path)
