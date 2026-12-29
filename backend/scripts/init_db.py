"""初始化数据库：创建数据库（若不存在）并建表。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pymysql
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.db.session import Base, engine

import app.models  # noqa: F401  确保模型注册到 Base.metadata


def create_database_if_not_exists() -> None:
    url = make_url(settings.DATABASE_URL)
    db_name = url.database
    conn = pymysql.connect(
        host=url.host,
        port=url.port or 3306,
        user=url.username,
        password=url.password,
        charset="utf8mb4",
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    create_database_if_not_exists()
    Base.metadata.create_all(bind=engine)
    print("数据库与数据表创建完成。")
