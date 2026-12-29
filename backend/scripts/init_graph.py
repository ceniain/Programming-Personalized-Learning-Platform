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
        "kps": ["变量与数据类型", "运算符与表达式", "条件语句", "循环语句", "函数", "列表", "字典", "字符串", "文件操作", "异常处理"],
        "edges": [
            ("变量与数据类型", "运算符与表达式"),
            ("运算符与表达式", "条件语句"),
            ("条件语句", "循环语句"),
            ("变量与数据类型", "函数"),
            ("循环语句", "函数"),
            ("变量与数据类型", "列表"),
            ("列表", "字典"),
            ("列表", "字符串"),
            ("函数", "文件操作"),
            ("条件语句", "异常处理"),
        ],
    },
    "c": {
        "kps": ["基本语法与数据类型", "运算符与表达式", "控制流", "函数", "数组", "指针", "字符串", "结构体", "文件操作"],
        "edges": [
            ("基本语法与数据类型", "运算符与表达式"),
            ("运算符与表达式", "控制流"),
            ("控制流", "函数"),
            ("函数", "数组"),
            ("数组", "指针"),
            ("指针", "字符串"),
            ("指针", "结构体"),
            ("数组", "结构体"),
            ("结构体", "文件操作"),
        ],
    },
    "ds": {
        "kps": ["线性表", "栈与队列", "树", "图", "排序", "查找"],
        "edges": [
            ("线性表", "栈与队列"),
            ("线性表", "树"),
            ("树", "图"),
            ("线性表", "排序"),
            ("树", "查找"),
            ("排序", "查找"),
        ],
    },
    "net": {
        "kps": ["OSI 参考模型", "TCP/IP 协议栈", "应用层协议", "网络安全入门"],
        "edges": [
            ("OSI 参考模型", "TCP/IP 协议栈"),
            ("TCP/IP 协议栈", "应用层协议"),
            ("应用层协议", "网络安全入门"),
        ],
    },
}


def init_graph() -> None:
    db = SessionLocal()
    try:
        for c in COURSES:
            course = db.query(Course).filter(Course.code == c["code"]).first()
            if course is not None:
                print(f"[跳过] 课程已存在: {c['name']}")
                continue

            course = Course(name=c["name"], code=c["code"], description=c["description"], language=c["language"])
            db.add(course)
            db.flush()

            spec = GRAPH[c["code"]]
            kp_by_name = {}
            for name in spec["kps"]:
                kp = KnowledgePoint(course_id=course.id, name=name, difficulty=1)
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
