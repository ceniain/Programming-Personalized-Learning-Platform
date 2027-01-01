"""V1.16 迁移：messages 表增加 kind（留言类型）与 course_id（知识库缺失反馈所属课程）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text

from app.db.session import engine


def main() -> None:
    with engine.begin() as conn:
        cols = {row[0] for row in conn.execute(text("SHOW COLUMNS FROM messages"))}
        if "kind" not in cols:
            conn.execute(text("ALTER TABLE messages ADD COLUMN kind VARCHAR(16) NOT NULL DEFAULT 'question'"))
            print("kind added")
        if "course_id" not in cols:
            conn.execute(text("ALTER TABLE messages ADD COLUMN course_id BIGINT NULL"))
            print("course_id added")
    print("messages table ready")


if __name__ == "__main__":
    main()
