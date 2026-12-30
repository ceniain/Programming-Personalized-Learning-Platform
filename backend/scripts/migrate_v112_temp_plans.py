"""V1.12 迁移：创建 temp_plans 表（幂等）。"""

import pymysql

from app.core.config import settings


def parse_db_url(url: str) -> dict:
    body = url.split("://", 1)[1]
    auth, rest = body.split("@", 1)
    user, pwd = auth.split(":", 1)
    hostport, dbname = rest.split("/", 1)
    host, port = hostport.split(":", 1)
    return {"user": user, "password": pwd, "host": host, "port": int(port), "database": dbname.split("?")[0]}


def main():
    cfg = parse_db_url(settings.DATABASE_URL)
    conn = pymysql.connect(**cfg, charset="utf8mb4")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS temp_plans (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    course_id BIGINT NOT NULL,
                    title VARCHAR(128) NOT NULL,
                    days INT DEFAULT 7,
                    daily_minutes INT DEFAULT 60,
                    plan_json TEXT NULL,
                    status VARCHAR(16) DEFAULT 'draft',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            conn.commit()
            print("temp_plans table ready")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
