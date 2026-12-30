"""清理管理员后台测试产生的脏课程数据（用原生 SQL 按外键依赖顺序删）。"""
from __future__ import annotations
from sqlalchemy import text
from app.db.session import SessionLocal

REAL_CODES = ("python", "c", "ds", "net")

# 按外键依赖从叶子到根的删除顺序（表名全部为复数）
DELETE_SQLS = [
    "DELETE FROM user_course_enrollments WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t)",
    "DELETE FROM path_nodes WHERE path_id IN (SELECT id FROM learning_paths WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t))",
    "DELETE FROM learning_paths WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t)",
    "DELETE FROM path_template WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t)",
    "DELETE FROM kb_chunks WHERE doc_id IN (SELECT id FROM kb_documents WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t))",
    "DELETE FROM kb_documents WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t)",
    "DELETE FROM questions WHERE kp_id IN (SELECT id FROM knowledge_points WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t))",
    "DELETE FROM questions WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t)",
    "DELETE FROM knowledge_relations WHERE from_kp_id IN (SELECT id FROM knowledge_points WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t)) OR to_kp_id IN (SELECT id FROM knowledge_points WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t))",
    "DELETE FROM knowledge_points WHERE course_id NOT IN (SELECT id FROM (SELECT id FROM courses WHERE code IN :codes) AS t)",
    "DELETE FROM courses WHERE code NOT IN :codes",
]


def main() -> None:
    db = SessionLocal()
    try:
        rows = db.execute(text("SELECT id, code, name FROM courses WHERE code NOT IN :codes"), {"codes": REAL_CODES}).all()
        print(f"待删除脏课程 {len(rows)} 个：")
        for r in rows:
            print(f"  - id={r[0]} code={r[1]} name={r[2]}")

        for sql in DELETE_SQLS:
            result = db.execute(text(sql), {"codes": REAL_CODES})
            if result.rowcount:
                print(f"  执行: {sql[:60]}... → 删除 {result.rowcount} 行")

        db.commit()

        remaining = db.execute(text("SELECT id, code, name FROM courses ORDER BY id")).all()
        print(f"\n清理后剩余 courses 数: {len(remaining)}")
        for r in remaining:
            print(f"  - id={r[0]} code={r[1]} name={r[2]}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
