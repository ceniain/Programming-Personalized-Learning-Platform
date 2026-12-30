"""扩充 38 个真实知识点的 summary 到 150-300 字（定义+特点+示例+考点）。"""
from __future__ import annotations
from sqlalchemy import text
from app.db.session import SessionLocal

SUMMARIES = {
    # ===== Python =====
    "变量与数据类型": "变量是程序中存储数据的命名容器，Python 是动态类型语言，无需声明类型即可赋值。内置数据类型包括：int（整数，如 42）、float（浮点，如 3.14）、str（字符串，用单/双引号包裹）、bool（布尔，True/False）、list（可变列表）、dict（键值对字典）、tuple（不可变元组）、set（无序集合）。使用 type(x) 查看类型，isinstance(x, int) 做类型检查。常见考点：①可变类型（list/dict/set）与不可变类型（int/str/tuple）的区别；②动态类型 vs 静态类型；③隐式类型转换陷阱（如 1 + \"2\" 报错）。",
    "运算符与表达式": "Python 运算符分为算术（+ - * / // % **）、比较（== != > < >= <=）、逻辑（and or not）、赋值（= += -= *=）、成员（in/not in）、身份（is/is not）六大类。表达式由操作数与运算符按优先级组合而成。关键规则：①除法 / 永远返回 float，整除 // 才返回 int；②幂运算 ** 右结合（2**3**2 = 512）；③逻辑运算短路求值（A and B，A 为假直接返回 A）；④is 比较对象身份（id 相同），== 比较值相等。常见考点：运算符优先级（括号 > 幂 > 乘除 > 加减 > 比较 > 逻辑）、复合赋值、位运算基础。",
    "条件语句": "条件语句通过 if / elif / else 实现分支逻辑，Python 用缩进（4 空格）标识代码块，无需大括号。基本结构：if 条件: ... elif 条件: ... else: ...。关键特性：①支持嵌套 if；②可使用三元表达式 a if cond else b；③可链式比较 0 < x < 10（等价于 0<x and x<10）；④assert 语句用于调试时断言条件成立。常见考点：缩进错误（IndentationError）、elif 与多个 if 的区别、三元表达式、布尔上下文（None/0/空容器都为 False）。",
    "循环语句": "Python 提供 for 与 while 两种循环。for 用于遍历可迭代对象（range/list/str/dict），while 用于条件循环。关键控制流：break 立即跳出循环、continue 跳过本次迭代、else 子句在循环正常结束（非 break）时执行。常用 idiom：range(n) 生成 0~n-1、enumerate(seq) 同时取索引与值、zip(a, b) 并行遍历。常见考点：①避免无限循环（while 必须有出口）；②for...else 的 else 何时执行；③嵌套循环的 break 只跳出最内层；④列表推导式 [x*x for x in range(10)]。",
    "函数": "函数是组织好的可复用代码块，用 def 关键字定义：def 函数名(参数): ... return 返回值。关键特性：①支持默认参数 def f(a, b=10)；②可变位置参数 *args（收集为元组）；③可变关键字参数 **kwargs（收集为字典）；④关键字传参 f(b=1, a=2)；⑤lambda 匿名函数。变量作用域：局部变量优先，global 声明可修改全局变量，nonlocal 用于嵌套函数修改外层变量。常见考点：参数传递机制（Python 是传对象引用）、默认参数为可变对象的陷阱、闭包与装饰器概念。",
    "列表": "list 是 Python 最常用的可变有序序列，用方括号 [] 表示。核心操作：append(x) 末尾追加、insert(i, x) 指定位置插入、pop() 弹出末尾、remove(x) 删除首个匹配、index(x) 查找位置、count(x) 统计次数、sort() 原地排序、reverse() 反转。切片语法 list[start:stop:step] 强大灵活，如 list[::-1] 反转。常见考点：①可变 vs 不可变（list 是可变的）；②浅拷贝 vs 深拷贝（list.copy() / list[:] 是浅拷贝）；③列表推导式；④嵌套列表的扁平化处理。",
    "字典": "dict 是键值对映射容器，用花括号 {k: v} 表示，键必须是不可变类型（str/int/tuple），值任意。核心操作：d[k] 取值、d.get(k, default) 安全取值、d.keys() / d.values() / d.items() 三大家族、d.update(other) 合并、d.pop(k) 删除键。遍历惯用 for k, v in d.items()。常见考点：①键唯一性（重复键会被覆盖）；②in 运算符查键而非值；③字典推导式 {k: v for ...}；④Python 3.7+ 字典保持插入顺序；⑤collections.defaultdict 简化计数。",
    "字符串": "str 是不可变字符序列，用单引号或双引号包裹。核心操作：len(s) 长度、s.split(sep) 分割、'sep'.join(list) 拼接、s.strip() 去首尾空白、s.upper() / lower() 大小写、s.replace(old, new) 替换、s.find(sub) 查找。f-string 是推荐的格式化方式：f\"名字={name} 年龄={age}\"。常见考点：①不可变性（s[0]='x' 会报错）；②转义字符 \\n \\t \\\\；③原始字符串 r'...'；④Unicode 与编码（encode/decode）；⑤字符串切片与列表切片语法相同。",
    "文件操作": "文件操作用 open(path, mode) 函数，mode 有 r（读）、w（写，覆盖）、a（追加）、b（二进制）、+（读写）。推荐用 with 语句自动关闭：with open('f.txt') as f: ...。读取方式：read() 全读、readline() 逐行、readlines() 行列表。常见考点：①绝对路径 vs 相对路径；②编码指定 open('f', encoding='utf-8')；③大文件逐行处理避免内存溢出；④csv/json 模块处理结构化文件；⑤os.path 模块操作路径（join/abspath/exists）。",
    "异常处理": "异常处理用 try / except / else / finally 结构捕获运行时错误，避免程序崩溃。常见内置异常：ZeroDivisionError、ValueError、TypeError、IndexError、KeyError、FileNotFoundError。关键规则：①except 可捕获多个异常 (A, B)；②else 子句在 try 无异常时执行；③finally 无论是否异常都执行（常用于资源清理）；④raise 主动抛出异常。常见考点：①避免裸 except（会捕获 KeyboardInterrupt）；②自定义异常类继承 Exception；③异常链 raise NewError from e；④上下文管理器 with 的原理。",
    "面向对象": "面向对象编程（OOP）用 class 关键字定义类，对象是类的实例。核心概念：①__init__ 构造方法初始化实例属性；②self 指向实例本身；③实例方法 / 类方法 @classmethod / 静态方法 @staticmethod；④继承 class Dog(Animal) 复用父类；⑤多态（子类重写父类方法）；⑥封装（私有属性 __name）。常见考点：①MRO（方法解析顺序）；②super() 调用父类；③魔术方法 __str__ / __repr__ / __len__；④组合优于继承的设计原则。",
    "模块与包": "模块（.py 文件）与包（含 __init__.py 的目录）是 Python 代码组织的基本单位。导入方式：import module、from module import func、from package.module import class。包结构：大项目分多个子包（如 app/api/v1）。常见考点：①sys.path 查找顺序；②__name__ == '__main__' 的作用（模块自测）；③相对导入 vs 绝对导入；④第三方包 pip install；⑤虚拟环境 venv 隔离依赖。",
    # ===== C 语言 =====
    "基本语法与数据类型": "C 是编译型静态类型语言，程序从 main() 函数开始执行。基本数据类型：int（整型，4 字节）、float（单精度浮点）、double（双精度）、char（字符，1 字节）、void（无类型）。变量必须先声明后使用：int a = 10;。输入输出用 scanf(\"%d\", &a) 与 printf(\"%d\", a)。常见考点：①标识符命名规则（字母/数字/下划线，不能数字开头）；②关键字（if/for/while 等）；③数据类型隐式转换（int + float → float）；④printf 的格式符 %d %f %c %s %p。",
    "运算符与表达式": "C 运算符与 Python 类似但有差异：①自增自减 ++a / a++（前置先加后用，后置先用后加）；②位运算 & | ~ ^ << >>（直接操作二进制位）；③三目运算符 cond ? a : b；④逗号运算符 exp1, exp2（返回 exp2）。常见考点：①运算符优先级（单目 > 算术 > 关系 > 逻辑 > 三目 > 赋值 > 逗号）；②sizeof 求类型字节数；③++ 与 -- 作为左值的陷阱；④短路求值与副作用。",
    "控制流": "C 控制流包括 if / else、switch / case、for、while、do-while、break、continue、goto。switch 注意：①每个 case 后必须 break（否则穿透）；②case 只能是常量表达式；③default 可选但推荐。do-while 与 while 的区别：循环体至少执行一次。常见考点：①嵌套循环的执行次数；②break 只跳出最近一层；③goto 的滥用风险；④switch 的穿透问题（fall-through）。",
    "函数": "C 函数结构：返回类型 函数名(参数列表) { 函数体 return 返回值; }。关键特性：①函数必须先声明（原型）后调用；②参数传递是值传递（形参是实参的副本，无法修改实参）；③递归（函数调用自己）；④static 局部变量保持值。常见考点：①值传递 vs 引用传递（C 用指针模拟引用）；②递归的栈溢出；③全局变量与局部变量的作用域；④头文件 .h 与实现 .c 的分离。",
    "数组": "数组是相同类型元素的连续内存块，声明 int arr[10];。关键特性：①下标从 0 开始，arr[0] ~ arr[9]；②数组名是首元素地址（常量指针，不能自增）；③二维数组 int m[3][4] 按行存储；④sizeof(arr) 返回总字节数（仅在声明处有效，传到函数后退化为指针）。常见考点：①越界访问（UB，未定义行为）；②数组与指针的关系（arr[i] == *(arr+i)）；③字符串数组 char s[10] 以 '\\0' 结尾；④memcpy / memset 操作数组。",
    "指针": "指针是存储内存地址的变量，int *p = &a;。核心概念：①& 取地址、* 解引用；②指针与数组关系 arr[i] == *(arr+i)；③多级指针 int **pp；④函数指针 void (*fp)(int)。常见考点：①野指针（未初始化）与空指针 NULL；②指针算术（p+1 移动 sizeof(type) 字节）；③const 指针的多种读法；④悬空指针（free 后继续用）。",
    "字符串": "C 没有原生字符串类型，用 char 数组表示，以 '\\0' 结尾。标准库 <string.h> 提供：strlen 长度、strcpy 复制、strcat 拼接、strcmp 比较、strstr 查找。常见考点：①'\\0' 是字符串结束标志；②char s[] = \"hello\" 长度 6（含 '\\0'）；③缓冲区溢出（strcpy 越界）；④安全函数 strncpy / strncat；⑤scanf 读字符串要限制宽度。",
    "结构体": "struct 是用户自定义复合类型：typedef struct { int x; int y; } Point;。关键特性：①结构体可嵌套；②-> 运算符访问指针成员（p->x 等价 (*p).x）；③结构体对齐（padding）；④位域 struct { unsigned int a:1; }。常见考点：①结构体大小计算（对齐规则）；②结构体传参的开销（推荐用指针）；③typedef 简化类型名；④联合体 union 共享内存。",
    "动态内存管理": "C 手动管理堆内存：malloc(n) 分配 n 字节、free(p) 释放、calloc(n, size) 清零分配、realloc(p, new_size) 调整大小。关键规则：①malloc 失败返回 NULL；②free(p) 后 p 变野指针，应置 NULL；③malloc 与 free 必须配对；④内存泄漏（忘记 free）。常见考点：①堆 vs 栈的区别；②realloc 移动内存的副作用；③野指针与悬空指针；④内存调试工具 valgrind。",
    "文件操作": "C 文件操作用 FILE* 指针，fopen / fclose / fread / fwrite / fprintf / fscanf。模式：r 读、w 写、a 追加、rb/wb 二进制。定位函数 fseek / ftell / rewind。常见考点：①文本模式 vs 二进制模式（Windows 换行符差异）；②fopen 失败处理（NULL 检查）；③EOF 的使用；④缓冲区刷新 fflush。",
    "预处理与位运算": "预处理在编译前由 cpp 处理：#include 引入头文件、#define 宏定义、#ifdef 条件编译。位运算直接操作二进制位：&（与）、|（或）、~（取反）、^（异或）、<<（左移）、>>（右移）。常见考点：①宏的副作用（#define SQR(x) x*x 在 SQR(1+2) 时出错）；②头文件保护 #ifndef；③位掩码操作（置位/清位/测试位）；④条件编译跨平台。",
    # ===== 数据结构 =====
    "线性表": "线性表是 n 个数据元素的有限序列，分顺序表（数组实现）与链表（指针实现）。顺序表：随机访问 O(1)，插入删除 O(n)；链表：插入删除 O(1)（已知位置），随机访问 O(n)。单链表节点 struct Node { int data; struct Node *next; }。常见考点：①顺序表与链表的优劣对比；②单链表反转；③快慢指针找中点；④环检测（Floyd 算法）；⑤双向链表与循环链表。",
    "栈与队列": "栈（Stack）是 LIFO（后进先出）结构，push/pop 都在栈顶；队列（Queue）是 FIFO（先进先出）结构，enqueue 在队尾、dequeue 在队头。实现方式：顺序（数组）或链式（链表）。常见考点：①用栈实现队列 / 用队列实现栈；②括号匹配（栈的经典应用）；③表达式求值（中缀转后缀）；④单调栈（每日温度问题）；⑤循环队列（解决假溢出）。",
    "串": "串（String）是字符序列，基本操作有子串定位（模式匹配）。经典算法：①BF 暴力匹配 O(mn)；②KMP 算法 O(m+n)，核心是 next 数组（前缀函数）。常见考点：①next 数组的计算；②KMP 的失配回退；③字符串反转；④回文判断；⑤字典树 Trie 的应用。",
    "树": "树是层次结构，二叉树每个节点最多两个子节点。遍历方式：前序（根左右）、中序（左根右）、后序（左右根）、层序（BFS）。二叉搜索树（BST）：左子树 < 根 < 右子树。AVL 树与红黑树是平衡 BST。常见考点：①前序+中序重建二叉树；②树的高度计算（递归）；③BST 的插入删除；④堆（完全二叉树）的应用；⑤哈夫曼编码。",
    "图": "图由顶点集 V 与边集 E 组成，分有向/无向、带权/无权。存储方式：邻接矩阵 O(V²) 空间、邻接表 O(V+E) 空间。经典算法：①DFS/BFS 遍历；②Dijkstra 最短路径（贪心）；③Floyd-Warshall 全源最短路径（DP）；④Kruskal/Prim 最小生成树；⑤拓扑排序。常见考点：①图的存储选择；②Dijkstra 不能处理负权；③拓扑排序检测环；④连通分量。",
    "排序": "排序算法按复杂度分类：O(n²)（冒泡/选择/插入）、O(n log n)（快排/归并/堆排）、O(n)（基数/计数）。快排：分治 partition，平均 O(n log n)，最坏 O(n²)；归并：分治合并，稳定排序；堆排：利用堆结构原地排序。常见考点：①稳定性（相等元素相对顺序）；②快排的 pivot 选择；③外部排序（大文件）；④排序算法的时间空间对比表。",
    "查找": "查找算法分：①顺序查找 O(n)；②二分查找 O(log n)（仅有序数组）；③哈希查找 O(1)（冲突处理：链地址/开放寻址）；④二叉搜索树 O(log n)。常见考点：①二分查找的边界条件（左闭右闭 vs 左闭右开）；②哈希冲突的解决；③平衡树的作用；④跳跃表（SkipList）。",
    # ===== 计算机网络 =====
    "OSI 参考模型": "OSI 七层模型（自下而上）：物理层、数据链路层、网络层、传输层、会话层、表示层、应用层。记忆口诀：物数网传会表应。每层职责：①物理层传比特流；②数据链路层成帧差错检测；③网络层路由选择（IP）；④传输层端到端可靠传输（TCP/UDP）；⑤应用层协议（HTTP/FTP）。常见考点：①各层典型设备（集线器/交换机/路由器）；②封装与解封装；③PDU（协议数据单元）。",
    "TCP/IP 协议栈": "TCP/IP 四层模型：网络接口层、网际层（IP）、传输层（TCP/UDP）、应用层。与 OSI 对应关系：网络接口层 ≈ 物理+数据链路层。IP 协议负责主机间寻址与路由；TCP 提供可靠面向连接服务；UDP 提供不可靠无连接服务。常见考点：①TCP 与 UDP 对比（可靠/面向字节/流量控制 vs 不可靠/面向报文）；②IP 地址分类（A/B/C/D/E）；③子网划分；④CIDR 表示法（如 192.168.1.0/24）。",
    "物理层": "物理层负责在物理介质上传送比特流（0/1）。传输介质：①有线（双绞线/同轴电缆/光纤）；②无线（无线电/微波/红外）。关键概念：带宽（Hz）、速率（bps）、信噪比、奈奎斯特定理与香农定理。常见考点：①编码方式（NRZ/曼彻斯特）；②多路复用（FDM/TDM/CDM）；③串行 vs 并行传输；④同步 vs 异步传输。",
    "数据链路层": "数据链路层将比特封装为帧（Frame），提供相邻节点间的可靠传输。核心功能：成帧、差错检测（CRC）、介质访问控制（CSMA/CD）。以太网（Ethernet）是最典型的数据链路层协议。MAC 地址（48 位）标识网卡。常见考点：①CSMA/CD（以太网冲突检测）；②交换机的工作原理（自学习 MAC 地址表）；③VLAN 划分；④PPP 协议（拨号上网）。",
    "网络层": "网络层负责跨网络的主机通信，核心协议是 IP。关键概念：①IP 地址（逻辑地址）与 MAC 地址（物理地址）的区别；②ARP 协议（IP → MAC）；③ICMP（ping/traceroute）；④路由协议（RIP/OSPF/BGP）；⑤NAT（网络地址转换）。常见考点：①IPv4 与 IPv6 对比；②子网掩码计算；③最长前缀匹配；④路由表的构成。",
    "传输层": "传输层提供端到端进程间通信。TCP：面向连接、可靠、字节流、全双工；UDP：无连接、不可靠、数据报。TCP 核心机制：①三次握手建立连接；②四次挥手释放连接；③滑动窗口流量控制；④拥塞控制（慢启动/拥塞避免）。常见考点：①为什么三次握手（两次不安全）；②为什么四次挥手（TIME_WAIT）；③端口号（0~65535，知名端口 0~1023）；④TCP 粘包问题。",
    "应用层协议": "应用层直接为用户应用提供网络服务。典型协议：HTTP/HTTPS（Web）、FTP（文件传输）、SMTP（发邮件）、POP3/IMAP（收邮件）、DNS（域名解析）、SSH（远程登录）。HTTP 是无状态协议，用 Cookie/Session 维持状态。常见考点：①HTTP 请求方法（GET/POST/PUT/DELETE）；②HTTP 状态码（200/301/404/500）；③HTTPS = HTTP + TLS/SSL；④DNS 递归查询与迭代查询。",
    "网络安全入门": "网络安全核心三要素：机密性（防窃听）、完整性（防篡改）、可用性（防拒绝服务）。攻击类型：被动攻击（窃听/流量分析）、主动攻击（篡改/伪造/DoS）。防御手段：加密（对称 AES/非对称 RSA）、数字签名、防火墙、入侵检测。常见考点：①对称加密 vs 非对称加密；②数字证书（CA）；③中间人攻击；④SQL 注入与 XSS（Web 安全）；⑤DDoS 防御。",
}


def main() -> None:
    db = SessionLocal()
    try:
        updated = 0
        for name, summary in SUMMARIES.items():
            result = db.execute(
                text("UPDATE knowledge_points SET summary = :s WHERE name = :n"),
                {"s": summary, "n": name},
            )
            if result.rowcount:
                updated += 1
        db.commit()
        print(f"已更新 {updated}/{len(SUMMARIES)} 个知识点 summary")

        # 验证长度
        rows = db.execute(text("SELECT name, LENGTH(summary) FROM knowledge_points ORDER BY course_id, id")).all()
        lengths = [r[1] for r in rows]
        print(f"summary 长度：min={min(lengths)} max={max(lengths)} avg={sum(lengths)//len(lengths)}")
        for r in rows[:5]:
            print(f"  {r[0]}: {r[1]} 字")
    finally:
        db.close()


if __name__ == "__main__":
    main()
