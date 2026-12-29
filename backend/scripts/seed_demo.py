"""重置并填充演示数据：四门课程教材文档、题库、演示学生账号。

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

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "app" / "uploads"

DEMO_STUDENT_EMAIL = "demo@example.com"
DEMO_STUDENT_PASSWORD = "123456"

# ==================== 课程教材文档（Markdown） ====================

COURSE_DOCS = {
    "python": (
        "Python 程序设计基础讲义",
        """# Python 程序设计基础讲义

## 一、变量与数据类型
Python 变量无需声明类型，直接赋值即可创建，例如 x = 1、name = "Tom"。基本数据类型包括整型 int、浮点型 float、字符串 str、布尔型 bool。可以用 type(x) 查看变量类型，用 int()、float()、str() 进行类型转换。

## 二、运算符与表达式
Python 支持算术运算符 +、-、*、/、//、%、**，其中 // 表示整除，** 表示幂运算，例如 7 // 2 的结果是 3，2 ** 3 的结果是 8。比较运算符返回布尔值。逻辑运算符为 and、or、not，注意 Python 中没有 xor 运算符。

## 三、条件语句
条件语句使用 if、elif、else，通过缩进划分代码块，通常缩进 4 个空格。条件表达式可以写成 值1 if 条件 else 值2。

## 四、循环语句
for 循环用于遍历可迭代对象，例如 for i in range(1, 5) 会依次得到 1、2、3、4。while 循环在条件为真时重复执行。break 用于跳出整个循环，continue 用于跳过本次循环进入下一次迭代，pass 是空语句占位符。

## 五、函数
Python 使用 def 关键字定义函数，例如 def add(a, b): return a + b。函数支持默认参数、关键字参数以及可变参数 *args 和 **kwargs。lambda 用于定义匿名函数。

## 六、列表与列表推导式
列表使用方括号 [] 定义，是有序、可变的数据类型，支持索引、切片、append、extend、sort、insert 等方法。列表推导式是一种简洁创建列表的语法，形式为 [表达式 for 变量 in 可迭代对象 if 条件]，例如 [x*2 for x in range(3)] 的结果是 [0, 2, 4]，[x*2 for x in range(10) if x % 2 == 0] 只保留偶数。

## 七、字典与元组
字典使用花括号 {键: 值} 定义，通过键访问值，常用方法有 keys()、values()、items()、get()。元组使用圆括号 () 定义，是不可变的数据类型，可以作为字典的键。

## 八、字符串
字符串是不可变的，常用方法有 find、replace、split、join、strip、upper 等。例如 "hello".upper() 的结果是 "HELLO"。f-string 用 f"{name}" 的形式格式化字符串。

## 九、文件操作
使用 open(路径, 模式, encoding="utf-8") 打开文件，模式 r 表示只读、w 表示写入、a 表示追加。推荐使用 with open(...) as f: 语句块，离开代码块时文件会自动关闭。

## 十、异常处理
异常处理使用 try / except / else / finally 结构，例如 try: ... except ValueError as e: ...。raise 用于主动抛出异常，也可以自定义继承自 Exception 的异常类。
""",
    ),
    "c": (
        "C 语言程序设计基础讲义",
        """# C 语言程序设计基础讲义

## 一、基本语法与数据类型
C 程序从 main 函数开始执行。基本数据类型包括 char、int、float、double，可以用 sizeof 运算符求类型或变量的字节数，在常见 32/64 位编译器下 sizeof(int) 通常为 4。使用 printf 和 scanf 需要包含 stdio.h 头文件。

## 二、运算符与表达式
C 语言支持算术运算符、关系运算符、逻辑运算符和位运算符。自增自减运算符为 ++ 和 --，强制类型转换写作 (int)x，三目运算符为 条件 ? 表达式1 : 表达式2。

## 三、控制流
分支语句包括 if/else 和 switch/case，switch 的每个 case 分支通常以 break 结束；循环语句包括 for、while 和 do...while。break 跳出循环，continue 跳过本次循环。

## 四、函数
函数由声明和定义组成，C 语言函数参数默认是值传递。递归函数必须有终止条件。static 局部变量的生命周期为整个程序运行期间。

## 五、数组
数组下标从 0 开始，int a[5] 的合法下标范围是 0 到 4。数组名在多数表达式中会退化为指向首元素的指针，因此 *(p + i) 等价于 a[i]。字符串以字符 '\\0' 作为结束标志。

## 六、指针
指针变量存储的是变量的地址。使用 & 运算符取地址，使用 * 运算符解引用。指针可以作为函数参数实现传址调用。使用 malloc 动态分配的内存必须用 free 释放，malloc 与 free 需要配对使用，避免内存泄漏和野指针。

## 七、字符串
string.h 头文件提供了 strlen、strcpy、strcmp、strcat 等字符串函数。C 语言字符串以 '\\0' 结尾，因此字符数组长度至少要比字符串长度多 1。

## 八、结构体
结构体使用 struct 关键字定义复合类型，例如 struct Student { char name[20]; int age; };。访问结构体成员使用点运算符 .，访问结构体指针指向的成员使用箭头运算符 ->。typedef 可以为结构体起别名。

## 九、文件操作
使用 fopen 打开文件，例如 FILE *fp = fopen("a.txt", "r");，读写函数包括 fread、fwrite、fprintf、fscanf，操作完成后必须调用 fclose 关闭文件。
""",
    ),
    "ds": (
        "数据结构基础讲义",
        """# 数据结构基础讲义

## 一、线性表
顺序表使用连续内存存储元素，支持随机访问，时间复杂度为 O(1)，插入和删除需要移动元素，时间复杂度为 O(n)。链表通过指针连接结点，插入和删除的时间复杂度为 O(1)，查找需要遍历，时间复杂度为 O(n)。常见链表有单链表、双向链表和循环链表。

## 二、栈与队列
栈是后进先出（LIFO）的线性表，入栈和出栈都在栈顶进行；队列是先进先出（FIFO）的线性表，队尾入队、队头出队。循环队列通过取模运算解决顺序队列的假溢出问题。栈常用于括号匹配、表达式求值和函数递归调用。

## 三、树与二叉树
二叉树每个结点最多有两个子树。二叉树的遍历方式包括：前序遍历（根-左-右）、中序遍历（左-根-右）、后序遍历（左-右-根）和层次遍历（借助队列）。二叉搜索树左子树键值小于根结点、右子树键值大于根结点，其中序遍历得到升序序列。

## 四、图
图常用的存储结构有邻接矩阵和邻接表。深度优先搜索（DFS）借助栈或递归实现，广度优先搜索（BFS）借助队列实现。最小生成树算法有 Prim 算法和 Kruskal 算法，最短路径算法有 Dijkstra 算法和 Floyd 算法。

## 五、排序
冒泡排序和插入排序的时间复杂度为 O(n²)。快速排序通过选取基准元素分区后递归，平均时间复杂度为 O(n log n)，最坏情况为 O(n²)。归并排序是稳定排序，时间复杂度为 O(n log n)，需要 O(n) 的辅助空间。堆排序的时间复杂度为 O(n log n)。

## 六、查找
顺序查找的时间复杂度为 O(n)。折半查找要求线性表必须有序，时间复杂度为 O(log n)。哈希表通过哈希函数把关键字映射到存储位置，平均查找时间复杂度为 O(1)，解决冲突的常用方法有开放定址法、链地址法和再哈希法。
""",
    ),
    "net": (
        "计算机网络基础讲义",
        """# 计算机网络基础讲义

## 一、OSI 参考模型
OSI 参考模型自下而上分为七层：物理层、数据链路层、网络层、传输层、会话层、表示层、应用层。每一层为上一层提供服务。其中网络层负责路由选择与分组转发。

## 二、TCP/IP 协议栈
TCP/IP 协议栈分为四层：应用层、传输层、网际层（IP 层）和网络接口层，其中网际层负责路由选择。ARP 协议用于将 IP 地址解析为 MAC 地址，IP 地址与子网掩码用于划分网络号和主机号。

## 三、TCP 与 UDP
TCP 是面向连接的可靠传输协议，提供流量控制与拥塞控制。TCP 建立连接需要三次握手：客户端发送 SYN，服务端回复 SYN+ACK，客户端再发送 ACK；释放连接需要四次挥手；主动关闭方会进入 TIME_WAIT 状态并等待 2MSL。UDP 是无连接的传输层协议，不保证可靠交付，开销小，适合实时音视频和 DNS 查询。

## 四、应用层协议
HTTP 协议基于 TCP，默认端口 80，常用请求方法有 GET、POST、PUT、DELETE，常见状态码有 200（成功）、301（重定向）、404（未找到资源）、500（服务器错误）。DNS 负责将域名解析为 IP 地址，默认端口 53。HTTPS 在 HTTP 与 TCP 之间加入 TLS 加密层，默认端口 443。

## 五、网络安全入门
对称加密算法 AES 加密和解密使用同一密钥，非对称加密算法 RSA 使用公钥和私钥。数字签名用于保证数据完整性和不可否认性。常见攻击包括 SQL 注入、XSS、CSRF 和 DDoS 攻击，防护手段包括输入校验、参数化查询、使用 HTTPS 以及接口限流。
""",
    ),
}

# ==================== 入学测评题库（每门课程 12 题） ====================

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

# ==================== 知识点概念题（选择题，按课程+知识点名称） ====================

CONCEPT_BANK = {
    ("python", "函数"): ("Python 中定义函数使用的关键字是？", ["def", "func", "function", "lambda"], "A", "Python 使用 def 定义函数。"),
    ("python", "循环语句"): ("下列哪个语句用于跳过本次循环进入下一次迭代？", ["break", "continue", "pass", "return"], "B", "continue 跳过本次迭代。"),
    ("python", "列表"): ("下列哪个方法可以向列表末尾添加元素？", ["append", "add", "push", "insert"], "A", "append 在列表末尾追加元素。"),
    ("python", "异常处理"): ("Python 中捕获异常使用的语句结构是？", ["try...except", "if...else", "switch...case", "catch...finally"], "A", "try...except 捕获异常。"),
    ("c", "指针"): ("C 语言中指针变量存储的是？", ["变量的值", "变量的地址", "变量的类型", "变量的名称"], "B", "指针保存变量地址。"),
    ("c", "结构体"): ("访问结构体指针指向成员使用的运算符是？", [".", "->", "::", "#"], "B", "-> 用于结构体指针。"),
    ("c", "数组"): ("int a[5] 的合法下标范围是？", ["0~4", "1~5", "0~5", "1~4"], "A", "下标从 0 到 4。"),
    ("ds", "栈与队列"): ("栈和队列的主要区别是？", ["栈先进先出，队列后进先出", "栈后进先出，队列先进先出", "两者都是先进先出", "两者都是后进先出"], "B", "栈 LIFO，队列 FIFO。"),
    ("ds", "树"): ("二叉树中序遍历的顺序是？", ["根-左-右", "左-根-右", "左-右-根", "右-左-根"], "B", "中序遍历为左-根-右。"),
    ("net", "TCP/IP 协议栈"): ("TCP/IP 协议栈中负责路由选择的是？", ["应用层", "传输层", "网际层", "网络接口层"], "C", "网际层（IP 层）负责路由。"),
    ("net", "应用层协议"): ("DNS 协议的主要作用是？", ["将域名解析为 IP 地址", "加密传输数据", "分配 IP 地址", "路由数据包"], "A", "DNS 完成域名到 IP 的解析。"),
}

# ==================== 编程代码题（按课程+知识点名称） ====================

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
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for code, (title, content) in COURSE_DOCS.items():
        course = db.query(Course).filter(Course.code == code).first()
        if course is None:
            print(f"[跳过] 课程不存在: {code}")
            continue
        path = UPLOAD_DIR / f"{uuid4().hex}.md"
        path.write_text(content, encoding="utf-8")
        doc = KbDocument(
            title=title,
            course_id=course.id,
            chapter="基础讲义",
            uploader_id=1,
            file_path=str(path),
            status="pending",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        process_document(db, doc)
        db.refresh(doc)
        print(f"[完成] 教材文档 {title}: {doc.status}")


def seed_questions(db) -> None:
    total = 0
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
            total += 1

    kp_map = {(c.code, k.name): k.id for c in db.query(Course).all() for k in db.query(KnowledgePoint).filter(KnowledgePoint.course_id == c.id).all()}
    course_map = {c.code: c.id for c in db.query(Course).all()}

    for (code, kp_name), (stem, options, answer, explanation) in CONCEPT_BANK.items():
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
        total += 1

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
        total += 1

    db.commit()
    print(f"[完成] 题库已填充：{total} 题（测评题 {len(QUIZ_BANK) * 12} 道 + 概念题 {len(CONCEPT_BANK)} 道 + 编程题 {len(CODE_BANK)} 道）")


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
