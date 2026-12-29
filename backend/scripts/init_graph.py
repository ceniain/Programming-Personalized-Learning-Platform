"""初始化四门课程与知识图谱（幂等：课程已存在则跳过）。"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import SessionLocal
from app.models.course import Course, KnowledgePoint, KnowledgeRelation, PathTemplate

COURSES = [
    {"name": "Python 程序设计", "code": "python", "language": "python", "description": "Python 语法、数据结构与文件操作"},
    {"name": "C 语言程序设计", "code": "c", "language": "c", "description": "C 语法、指针与内存管理"},
    {"name": "数据结构", "code": "ds", "language": "c", "description": "线性表、栈队列、树、图、排序与查找"},
    {"name": "计算机网络", "code": "net", "language": "none", "description": "OSI、TCP/IP、应用层协议与网络安全"},
]

# 知识点按拓扑序排列，edges 为前置依赖 (前置, 后继)
GRAPH = {
    "python": {
        "kps": ["变量与数据类型", "运算符与表达式", "条件语句", "循环语句", "函数", "列表", "字典", "字符串", "文件操作", "异常处理", "面向对象", "模块与包"],
        "edges": [
            ("变量与数据类型", "运算符与表达式"),
            ("运算符与表达式", "条件语句"),
            ("条件语句", "循环语句"),
            ("变量与数据类型", "函数"),
            ("循环语句", "函数"),
            ("变量与数据类型", "列表"),
            ("循环语句", "列表"),
            ("列表", "字典"),
            ("列表", "字符串"),
            ("函数", "文件操作"),
            ("条件语句", "异常处理"),
            ("函数", "异常处理"),
            ("函数", "面向对象"),
            ("面向对象", "模块与包"),
            ("函数", "模块与包"),
        ],
    },
    "c": {
        "kps": ["基本语法与数据类型", "运算符与表达式", "控制流", "函数", "数组", "指针", "字符串", "结构体", "动态内存管理", "文件操作", "预处理与位运算"],
        "edges": [
            ("基本语法与数据类型", "运算符与表达式"),
            ("运算符与表达式", "控制流"),
            ("控制流", "函数"),
            ("函数", "数组"),
            ("数组", "指针"),
            ("指针", "字符串"),
            ("指针", "结构体"),
            ("数组", "结构体"),
            ("指针", "动态内存管理"),
            ("结构体", "动态内存管理"),
            ("结构体", "文件操作"),
            ("动态内存管理", "文件操作"),
            ("基本语法与数据类型", "预处理与位运算"),
        ],
    },
    "ds": {
        "kps": ["线性表", "栈与队列", "串", "树", "图", "排序", "查找"],
        "edges": [
            ("线性表", "栈与队列"),
            ("线性表", "串"),
            ("线性表", "树"),
            ("树", "图"),
            ("栈与队列", "图"),
            ("线性表", "排序"),
            ("树", "查找"),
            ("排序", "查找"),
        ],
    },
    "net": {
        "kps": ["OSI 参考模型", "TCP/IP 协议栈", "物理层", "数据链路层", "网络层", "传输层", "应用层协议", "网络安全入门"],
        "edges": [
            ("OSI 参考模型", "TCP/IP 协议栈"),
            ("OSI 参考模型", "物理层"),
            ("物理层", "数据链路层"),
            ("数据链路层", "网络层"),
            ("网络层", "传输层"),
            ("传输层", "应用层协议"),
            ("应用层协议", "网络安全入门"),
            ("TCP/IP 协议栈", "网络层"),
        ],
    },
}


# 知识点讲解摘要（节点学习页展示，也用于知识图谱悬浮提示）
SUMMARIES = {
    "python": {
        "变量与数据类型": "变量无需声明类型，直接赋值即可创建；基本类型包括 int、float、str、bool，可用 type() 查看类型、用 int()/str() 等完成转换。",
        "运算符与表达式": "算术运算符 + - * / // % **（// 为整除、** 为幂），以及比较运算符、逻辑运算符 and/or/not 与赋值表达式。",
        "条件语句": "if / elif / else 按条件分支执行，通过缩进划分代码块；还支持条件表达式 值1 if 条件 else 值2。",
        "循环语句": "for 遍历可迭代对象、while 条件循环；break 跳出整个循环、continue 跳过本次迭代，常配合 range() 使用。",
        "函数": "用 def 关键字定义函数，支持默认参数、关键字参数、*args/**kwargs 可变参数与 lambda 匿名函数。",
        "列表": "有序、可变的容器 []，支持索引、切片、append、sort、insert 等操作；列表推导式 [表达式 for 变量 in 可迭代对象 if 条件] 可简洁构造列表。",
        "字典": "键值对容器 {键: 值}，通过键访问值，常用方法有 keys()、values()、items()、get()。",
        "字符串": "不可变字符序列，常用方法 find/replace/split/join/strip/upper，f-string 用于格式化输出。",
        "文件操作": "open(路径, 模式, encoding) 打开文件，模式 r 只读、w 写入、a 追加，推荐用 with 语句自动关闭文件。",
        "异常处理": "try / except / else / finally 结构捕获并处理异常，raise 主动抛出异常，可自定义异常类。",
        "面向对象": "类与实例、__init__ 构造方法、实例属性与类属性、继承与方法重写、__str__/__repr__ 等魔术方法。",
        "模块与包": "import 导入模块、from...import、__name__ == '__main__' 判断入口、包结构与常用标准库（math、random、datetime、collections）。",
    },
    "c": {
        "基本语法与数据类型": "C 程序从 main 函数开始执行；基本类型 char、int、float、double，sizeof 求字节数，printf/scanf 需包含 stdio.h。",
        "运算符与表达式": "算术、关系、逻辑、位运算，自增自减 ++/--，强制类型转换 (int)x 与三目运算符 ?:。",
        "控制流": "if/else、switch/case（每个分支通常以 break 结束）、for、while、do...while，break 与 continue 控制循环。",
        "函数": "函数声明与定义，参数默认值传递，递归函数必须有终止条件，static 局部变量生命周期为整个程序。",
        "数组": "连续内存存储同类型元素，下标从 0 开始，数组名退化为首元素指针，*(p + i) 等价于 a[i]。",
        "指针": "指针保存变量地址，& 取地址、* 解引用，可作为函数参数实现传址调用；malloc 与 free 必须配对使用，防止内存泄漏与野指针。",
        "字符串": "以 '\\0' 结尾的字符数组，string.h 提供 strlen、strcpy、strcmp、strcat 等函数。",
        "结构体": "struct 定义复合类型，成员用 . 访问、结构体指针用 -> 访问，typedef 可为结构体起别名。",
        "动态内存管理": "malloc/calloc/realloc 申请堆内存、free 释放，配对使用避免内存泄漏；区分栈与堆，防止悬空指针与野指针。",
        "文件操作": "fopen 打开文件、fread/fwrite/fprintf/fscanf 读写、fclose 关闭文件。",
        "预处理与位运算": "#define 宏、#include、条件编译 #ifdef；位运算 & | ^ ~ << >> 与位掩码操作。",
    },
    "ds": {
        "线性表": "顺序表随机访问 O(1)、插入删除 O(n)；链表插入删除 O(1)、查找 O(n)，包括单链表、双向链表和循环链表。",
        "栈与队列": "栈后进先出（LIFO），队列先进先出（FIFO）；循环队列用取模解决假溢出；栈用于括号匹配、表达式求值与递归。",
        "串": "串是字符序列，存储有定长顺序存储、堆分配与块链存储；模式匹配有朴素算法（O(nm)）与 KMP 算法（O(n+m)），KMP 借助 next/nextval 数组避免回溯。",
        "树": "二叉树每个结点最多两个子树；遍历方式有前序、中序、后序和层次遍历；二叉搜索树中序遍历得到升序序列。",
        "图": "邻接矩阵与邻接表两种存储；DFS 借助栈或递归，BFS 借助队列；最小生成树 Prim/Kruskal，最短路径 Dijkstra/Floyd。",
        "排序": "冒泡排序、插入排序 O(n²)；快速排序平均 O(n log n)、最坏 O(n²)；归并排序稳定 O(n log n)；堆排序 O(n log n)。",
        "查找": "顺序查找 O(n)，折半查找要求有序、O(log n)，哈希表平均 O(1)，冲突处理有开放定址法、链地址法、再哈希法。",
    },
    "net": {
        "OSI 参考模型": "自下而上七层：物理层、数据链路层、网络层、传输层、会话层、表示层、应用层，每层为上一层提供服务。",
        "TCP/IP 协议栈": "四层结构：应用层、传输层、网际层（IP）、网络接口层；ARP 将 IP 地址解析为 MAC 地址，子网掩码划分网络号。",
        "物理层": "传输介质（双绞线、光纤、无线）、奈奎斯特定理与香农公式、编码与调制、信道复用（FDM/TDM/WDM/CDM）。",
        "数据链路层": "成帧、差错检测（CRC/校验和）、流量控制与可靠传输（停止等待、滑动窗口）、MAC 地址与以太网、交换机自学习、VLAN。",
        "网络层": "IP 协议与 IPv4 地址分类、子网划分与 CIDR、ARP、ICMP、路由协议（RIP/OSPF/BGP）、NAT 与路由器转发。",
        "传输层": "TCP 与 UDP 特性对比、三次握手与四次挥手、可靠传输机制、流量控制（滑动窗口）与拥塞控制（慢启动、拥塞避免、快重传、快恢复）。",
        "应用层协议": "HTTP 基于 TCP（80 端口，GET/POST 等方法，状态码 200/301/404/500）；DNS 负责域名解析（53 端口）；HTTPS 加入 TLS 加密（443 端口）。",
        "网络安全入门": "对称加密 AES 与非对称加密 RSA，数字签名保证完整性与不可否认；常见攻击有 SQL 注入、XSS、CSRF、DDoS 及对应防护手段。",
    },
}


def init_graph() -> None:
    db = SessionLocal()
    try:
        for c in COURSES:
            course = db.query(Course).filter(Course.code == c["code"]).first()
            if course is not None:
                # 已存在课程：补齐缺失的知识点摘要
                for name, summary in SUMMARIES.get(c["code"], {}).items():
                    kp = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id, KnowledgePoint.name == name).first()
                    if kp is not None and not kp.summary:
                        kp.summary = summary
                db.commit()
                print(f"[跳过] 课程已存在: {c['name']}")
                continue

            course = Course(name=c["name"], code=c["code"], description=c["description"], language=c["language"])
            db.add(course)
            db.flush()

            spec = GRAPH[c["code"]]
            kp_by_name = {}
            for name in spec["kps"]:
                kp = KnowledgePoint(
                    course_id=course.id,
                    name=name,
                    difficulty=1,
                    summary=SUMMARIES.get(c["code"], {}).get(name, ""),
                )
                db.add(kp)
                db.flush()
                kp_by_name[name] = kp.id

            for from_name, to_name in spec["edges"]:
                rel = KnowledgeRelation(
                    from_kp_id=kp_by_name[from_name],
                    to_kp_id=kp_by_name[to_name],
                    relation_type="prereq",
                )
                db.add(rel)

            # 路径模板：按拓扑序的 kp_id 数组
            ordered_ids = [kp_by_name[n] for n in spec["kps"]]
            template = PathTemplate(
                course_id=course.id,
                name=f"{c['name']} 标准路径",
                node_sequence_json=json.dumps(ordered_ids),
            )
            db.add(template)
            print(f"[完成] 课程 {c['name']}: 知识点 {len(spec['kps'])} 个，边 {len(spec['edges'])} 条")

        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    init_graph()
