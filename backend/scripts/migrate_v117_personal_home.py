"""V1.17 迁移：users 表增加个人主页字段（avatar_url / bio / preferences_json）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text

from app.db.session import engine


def main() -> None:
    with engine.begin() as conn:
        cols = {row[0] for row in conn.execute(text("SHOW COLUMNS FROM users"))}
        columns = {
            "avatar_url": "VARCHAR(255) NULL",
            "bio": "VARCHAR(100) NULL",
            "preferences_json": "TEXT NULL",
        }
        for col, ddl in columns.items():
            if col not in cols:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {col} {ddl}"))
                print(f"{col} added")
    print("users profile columns ready")


if __name__ == "__main__":
    main()
