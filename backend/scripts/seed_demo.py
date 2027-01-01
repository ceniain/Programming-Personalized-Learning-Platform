"""重置并填充演示数据：从 .uploads 的讲义/题库 docx 导入四门课程教材、题库与演示学生账号。

注意：会清空当前数据库与向量库中的全部业务数据，仅用于演示/答辩环境初始化。
用法：python scripts/seed_demo.py
"""

import json
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import app.models  # noqa: F401  确保所有模型注册
from app.core.security import hash_password
from app.db.session import Base, SessionLocal, engine
from app.models.course import Course, KnowledgePoint
from app.models.kb import KbDocument
from app.models.question import Question
from app.models.user import User
from app.services.kb_service import process_document
from app.services.rag import store
from init_admin import init_admin
from init_graph import init_graph
from material_loader import LECTURES, load_bank

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "app" / "uploads"
UPLOADS_DIR = Path(__file__).resolve().parent.parent.parent / ".uploads"

DEMO_STUDENT_EMAIL = "demo@example.com"
DEMO_STUDENT_PASSWORD = "Demo12345"

# ==================== 入学测评题库（每门课程 12 题，概念题由 .uploads 题库提取） ====================

QUIZ_BANK = {
    "python": [
        ("Python 中定义函数使用的关键字是？", ["def", "func", "function", "lambda"], "A", "Python 使用 def 定义函数。"),
        ("下列哪个是 Python 的不可变数据类型？", ["list", "dict", "tuple", "set"], "C", "元组 tuple 不可变。"),
        ("表达式 7 // 2 的结果是？", ["3.5", "3", "4", "1"], "B", "// 表示整除，7 // 2 = 3。"),
        ("列表推导式 [x*2 for x in range(3)] 的结果是？", ["[0, 2, 4]", "[2, 4, 6]", "[0, 1, 2]", "[1, 2, 3]"], "A", "range(3) 生成 0、1、2，分别乘以 2。"),
        ("用于捕获异常的语句结构是？", ["try...except", "if...else", "switch...case", "catch...finally"], "A", "Python 使用 try...except 捕获异常。"),
        ("下列哪个方法可以向列表末尾添加元素？", ["append", "add", "push", "insert"], "A", "list.append() 在末尾追加元素。"),
        ("f-string 中引用变量 name 的正确写法是？", ['"{name}"', 'f"{name}"', '"${name}"', '"%{name}"'], "B", 'f-string 写作 f"{name}"。'),
        ("range(1, 5) 生成的整数序列是？", ["1,2,3,4,5", "1,2,3,4", "0,1,2,3,4", "1,2,3"], "B", "range 左闭右开。"),
        ("字典中获取所有键的方法是？", ["keys()", "values()", "items()", "get()"], "A", "dict.keys() 返回所有键。"),
        ("下列哪个不是 Python 的逻辑运算符？", ["and", "or", "not", "xor"], "D", "Python 逻辑运算符是 and、or、not。"),
        ('以只读方式打开文件 "a.txt" 的正确调用是？', ['open("a.txt", "r")', 'open("a.txt", "w")', 'open("a.txt", "a")', 'open("a.txt", "x")'], "A", "r 表示只读模式。"),
        ('字符串 "hello".upper() 的结果是？', ["HELLO", "hello", "Hello", "hELLO"], "A", "upper() 转为大写。"),
    ],
    "c": [
        ("C 程序的入口函数是？", ["start", "main", "init", "run"], "B", "C 程序从 main 函数开始执行。"),
        ("下列哪个是 C 语言的整型关键字？", ["integer", "int", "num", "float"], "B", "整型关键字是 int。"),
        ("在常见 32/64 位编译器下 sizeof(int) 的结果通常是？", ["1", "2", "4", "8"], "C", "int 通常占 4 字节。"),
        ("数组 int a[5] 的合法下标范围是？", ["0~4", "1~5", "0~5", "1~4"], "A", "数组下标从 0 开始，最大为 4。"),
        ("取变量地址使用的运算符是？", ["*", "&", "->", "."], "B", "& 用于取地址，* 用于解引用。"),
        ("C 语言字符串的结束标志是？", ["'\\n'", "'\\0'", "EOF", "空格"], "B", "字符串以 '\\0' 结尾。"),
        ("释放 malloc 分配的内存应使用哪个函数？", ["free", "delete", "release", "close"], "A", "malloc 与 free 配对使用。"),
        ("switch 语句中通常用于结束分支的关键字是？", ["break", "continue", "return", "exit"], "A", "case 分支末尾通常加 break。"),
        ("访问结构体指针指向成员使用的运算符是？", [".", "->", "::", "#"], "B", "结构体指针用 -> 访问成员。"),
        ("下列哪个头文件提供 printf 函数？", ["string.h", "stdio.h", "stdlib.h", "math.h"], "B", "printf 声明在 stdio.h 中。"),
        ("指针变量存储的是？", ["变量的值", "变量的地址", "变量的类型", "变量的名称"], "B", "指针保存的是地址。"),
        ("C 语言中打开文件的函数是？", ["fopen", "openfile", "fileopen", "openf"], "A", "fopen 用于打开文件。"),
    ],
    "ds": [
        ("栈的特点是？", ["先进先出", "后进先出", "随机存取", "双端进出"], "B", "栈是 LIFO 后进先出。"),
        ("队列的特点是？", ["后进先出", "先进先出", "随机存取", "无序"], "B", "队列是 FIFO 先进先出。"),
        ("顺序表随机访问一个元素的时间复杂度是？", ["O(1)", "O(n)", "O(log n)", "O(n²)"], "A", "顺序表支持 O(1) 随机访问。"),
        ("单链表查找指定元素的时间复杂度是？", ["O(1)", "O(n)", "O(log n)", "O(n log n)"], "B", "链表查找需要遍历。"),
        ("下列哪项不属于二叉树的遍历方式？", ["前序遍历", "中序遍历", "后序遍历", "随机序遍历"], "D", "二叉树遍历有前序、中序、后序和层次遍历。"),
        ("二叉搜索树的中序遍历结果是？", ["无序", "升序", "降序", "随机"], "B", "二叉搜索树中序遍历得到升序序列。"),
        ("广度优先搜索（BFS）通常借助的数据结构是？", ["栈", "队列", "堆", "哈希表"], "B", "BFS 借助队列实现。"),
        ("折半查找要求线性表必须？", ["无序", "有序", "链式存储", "元素为整数"], "B", "折半查找要求表有序。"),
        ("快速排序的平均时间复杂度是？", ["O(n)", "O(n log n)", "O(n²)", "O(log n)"], "B", "快速排序平均 O(n log n)。"),
        ("下列哪项不是哈希表解决冲突的方法？", ["开放定址法", "链地址法", "再哈希法", "冒泡法"], "D", "冒泡法是排序算法。"),
        ("循环队列主要解决的问题是？", ["栈溢出", "假溢出", "内存泄漏", "死锁"], "B", "循环队列解决顺序队列假溢出。"),
        ("图的常用存储方式有？", ["邻接矩阵和邻接表", "哈希表", "堆", "B+ 树"], "A", "图常用邻接矩阵和邻接表存储。"),
    ],
    "net": [
        ("OSI 参考模型共有几层？", ["4", "5", "6", "7"], "D", "OSI 模型共七层。"),
        ("OSI 模型中负责路由选择的是？", ["物理层", "数据链路层", "网络层", "传输层"], "C", "网络层负责路由选择。"),
        ("TCP 建立连接需要几次握手？", ["2", "3", "4", "5"], "B", "TCP 三次握手建立连接。"),
        ("TCP 释放连接需要几次挥手？", ["2", "3", "4", "5"], "C", "TCP 四次挥手释放连接。"),
        ("下列哪个是无连接的传输层协议？", ["TCP", "UDP", "HTTP", "IP"], "B", "UDP 是无连接的传输层协议。"),
        ("DNS 的默认端口号是？", ["80", "53", "443", "21"], "B", "DNS 默认端口 53。"),
        ("HTTPS 的默认端口号是？", ["80", "8080", "443", "22"], "C", "HTTPS 默认端口 443。"),
        ("HTTP 状态码 404 表示？", ["请求成功", "重定向", "未找到资源", "服务器错误"], "C", "404 表示资源未找到。"),
        ("将 IP 地址解析为 MAC 地址的协议是？", ["ARP", "DNS", "DHCP", "ICMP"], "A", "ARP 完成 IP 到 MAC 的解析。"),
        ("TCP 三次握手中客户端发送的第一个报文是？", ["ACK", "SYN", "FIN", "RST"], "B", "客户端首先发送 SYN 报文。"),
        ("下列属于应用层协议的是？", ["IP", "TCP", "HTTP", "Ethernet"], "C", "HTTP 是应用层协议。"),
        ("对称加密算法的典型代表是？", ["RSA", "AES", "MD5", "SHA-256"], "B", "AES 是对称加密算法。"),
    ],
}

# ==================== 补充概念题（补齐题库未覆盖的知识点） ====================

EXTRA_CONCEPT = {
    ("python", "变量与数据类型"): [
        ("下列哪种写法可以查看变量 x 的数据类型？", ["type(x)", "typeof(x)", "x.type()", "sizeof(x)"], "A", "Python 用内置函数 type(x) 查看变量类型。"),
        ('执行 x = 5 后再执行 x = "hello"，此时 x 的类型是？', ["int", "str", "float", "bool"], "B", "Python 变量是动态类型，重新赋值后类型随新值变化。"),
    ],
    ("python", "条件语句"): [
        ("下列哪个关键字用于在 if 条件不成立时继续判断下一个条件？", ["elif", "elseif", "else if", "then"], "A", "Python 使用 elif 串联多个条件分支。"),
        ('表达式 "及格" if score >= 60 else "不及格" 属于？', ["条件表达式", "列表推导式", "lambda 表达式", "生成器表达式"], "A", "这是 Python 的条件表达式（三元表达式）写法。"),
    ],
    ("python", "文件操作"): [
        ('下列哪种方式打开文件后能确保离开代码块时自动关闭文件？', ['with open("a.txt", encoding="utf-8") as f:', 'f = open("a.txt")', 'f = file("a.txt")', 'open("a.txt").read()'], "A", "with 语句作为上下文管理器，代码块结束（含异常）时自动关闭文件。"),
        ("以追加方式向文件写入内容，open 的模式应使用？", ["r", "w", "a", "x"], "C", "模式 a 表示追加写入，w 会清空原文件内容。"),
    ],
    ("ds", "排序"): [
        ("下列排序算法中，平均时间复杂度为 O(n log n) 且是稳定排序的是？", ["快速排序", "堆排序", "归并排序", "希尔排序"], "C", "归并排序时间复杂度 O(n log n) 且稳定，需要 O(n) 辅助空间。"),
        ("快速排序在什么情况下时间复杂度退化为 O(n²)？", ["每次分区都较均匀", "序列已经有序且固定取端点元素为基准", "元素全部相同且使用三数取中", "数据量很小"], "B", "固定选端点元素作基准且序列有序时，每次分区极不均衡，递归深度 n，退化为 O(n²)。"),
    ],
    ("net", "TCP/IP 协议栈"): [
        ("TCP/IP 协议栈从下到上依次分为哪四层？", ["物理层、数据链路层、网络层、传输层", "网络接口层、网际层、传输层、应用层", "网络接口层、网络层、会话层、应用层", "物理层、网际层、传输层、应用层"], "B", "TCP/IP 四层模型为网络接口层、网际层（IP）、传输层、应用层。"),
        ("TCP/IP 协议栈中负责路由选择的是哪一层？", ["应用层", "传输层", "网际层", "网络接口层"], "C", "网际层（IP 层）负责路由选择与分组转发。"),
    ],
}

# ==================== 手写编程代码题（Python 2 道 + C 2 道，带测试用例） ====================

CODE_BANK = {
    ("python", "函数"): (
        "编写函数 add(a, b) 返回两数之和，读取两个整数并输出它们的和。",
        "def add(a, b):\n    pass\n\n",
        [{"input": "1 2\n", "expected": "3"}, {"input": "-1 5\n", "expected": "4"}],
        "读取一行两个整数，调用 add 输出和。",
    ),
    ("python", "列表"): (
        "读取一行用空格分隔的整数，输出它们的和。",
        "nums = list(map(int, input().split()))\n",
        [{"input": "1 2 3\n", "expected": "6"}, {"input": "10 20\n", "expected": "30"}],
        "用 sum(nums) 求和并输出。",
    ),
    ("c", "函数"): (
        "编写程序，读取两个整数并输出它们的和。",
        "#include <stdio.h>\n\nint main() {\n    \n    return 0;\n}\n",
        [{"input": "1 2\n", "expected": "3"}, {"input": "-1 5\n", "expected": "4"}],
        "使用 scanf 读取两个整数，printf 输出和。",
    ),
    ("c", "数组"): (
        "读取 5 个整数，输出其中的最大值。",
        "#include <stdio.h>\n\nint main() {\n    int a[5];\n    \n    return 0;\n}\n",
        [{"input": "3 9 2 7 5\n", "expected": "9"}, {"input": "1 2 3 4 5\n", "expected": "5"}],
        "遍历数组找出最大值并输出。",
    ),
}


def reset_database() -> None:
    """清空数据库表与向量库集合。"""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    col = store.get_collection()
    ids = col.get().get("ids") or []
    if ids:
        col.delete(ids=ids)
    print(f"[完成] 数据库已重建，向量库已清空（{len(ids)} 条旧向量）")


def seed_documents(db) -> None:
    """把 .uploads 中四门课程的讲义 docx 复制进上传目录并走 RAG 入库流程。"""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    admin = db.query(User).filter(User.role == "admin").first()
    uploader_id = admin.id if admin else 1
    for code, (filename, title) in LECTURES.items():
        course = db.query(Course).filter(Course.code == code).first()
        if course is None:
            print(f"[跳过] 课程不存在: {code}")
            continue
        src = UPLOADS_DIR / filename
        if not src.exists():
            print(f"[跳过] 讲义文件不存在: {src}")
            continue
        dst = UPLOAD_DIR / f"{uuid4().hex}{src.suffix}"
        dst.write_bytes(src.read_bytes())
        doc = KbDocument(
            title=title,
            course_id=course.id,
            chapter="教材讲义",
            uploader_id=uploader_id,
            file_path=str(dst),
            status="pending",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        process_document(db, doc)
        db.refresh(doc)
        print(f"[完成] 教材文档 {title}: {doc.status}")


def seed_questions(db) -> None:
    quiz_count = 0
    for code, items in QUIZ_BANK.items():
        course = db.query(Course).filter(Course.code == code).first()
        if course is None:
            continue
        for stem, options, answer, explanation in items:
            db.add(
                Question(
                    course_id=course.id,
                    kp_id=None,
                    type="quiz",
                    difficulty=1,
                    stem=stem,
                    options_json=json.dumps(options, ensure_ascii=False),
                    answer=answer,
                    explanation=explanation,
                )
            )
            quiz_count += 1

    kp_map = {
        (c.code, k.name): k.id
        for c in db.query(Course).all()
        for k in db.query(KnowledgePoint).filter(KnowledgePoint.course_id == c.id).all()
    }
    course_map = {c.code: c.id for c in db.query(Course).all()}

    concept_count = 0
    code_count = 0
    for code in ("python", "c", "ds", "net"):
        for item in load_bank(code):
            kp_id = kp_map.get((code, item["kp"]))
            if kp_id is None:
                print(f"[警告] 知识点未匹配，跳过: {code}/{item['kp']}")
                continue
            if item["type"] == "concept":
                db.add(
                    Question(
                        course_id=course_map[code],
                        kp_id=kp_id,
                        type="concept",
                        difficulty=item["difficulty"],
                        stem=item["stem"],
                        options_json=json.dumps(item["options"], ensure_ascii=False),
                        answer=item["answer"],
                        explanation=item["explanation"],
                    )
                )
                concept_count += 1
            else:
                db.add(
                    Question(
                        course_id=course_map[code],
                        kp_id=kp_id,
                        type="code",
                        difficulty=item["difficulty"],
                        stem=item["stem"],
                        language=item["language"],
                        starter_code=item["starter_code"],
                        test_cases_json=json.dumps(item["test_cases"], ensure_ascii=False) if item["test_cases"] else None,
                        explanation=item["explanation"],
                    )
                )
                code_count += 1

    for (code, kp_name), rows in EXTRA_CONCEPT.items():
        for stem, options, answer, explanation in rows:
            db.add(
                Question(
                    course_id=course_map[code],
                    kp_id=kp_map.get((code, kp_name)),
                    type="concept",
                    difficulty=1,
                    stem=stem,
                    options_json=json.dumps(options, ensure_ascii=False),
                    answer=answer,
                    explanation=explanation,
                )
            )
            concept_count += 1

    for (code, kp_name), (stem, starter, cases, explanation) in CODE_BANK.items():
        db.add(
            Question(
                course_id=course_map[code],
                kp_id=kp_map.get((code, kp_name)),
                type="code",
                difficulty=1,
                stem=stem,
                language="python" if code == "python" else "c",
                starter_code=starter,
                test_cases_json=json.dumps(cases, ensure_ascii=False),
                explanation=explanation,
            )
        )
        code_count += 1

    db.commit()
    print(f"[完成] 题库已填充：{quiz_count + concept_count + code_count} 题（测评题 {quiz_count} 道 + 概念题 {concept_count} 道 + 编程题 {code_count} 道）")


def seed_demo_student(db) -> None:
    user = db.query(User).filter(User.email == DEMO_STUDENT_EMAIL).first()
    if user is None:
        db.add(
            User(
                email=DEMO_STUDENT_EMAIL,
                password_hash=hash_password(DEMO_STUDENT_PASSWORD),
                role="student",
                nickname="演示学生",
                status=1,
            )
        )
        db.commit()
    print(f"[完成] 演示学生账号：{DEMO_STUDENT_EMAIL} / {DEMO_STUDENT_PASSWORD}")


if __name__ == "__main__":
    reset_database()
    init_graph()
    init_admin()
    db = SessionLocal()
    try:
        seed_documents(db)
        seed_questions(db)
        seed_demo_student(db)
    finally:
        db.close()
    print("演示数据初始化完成。")
