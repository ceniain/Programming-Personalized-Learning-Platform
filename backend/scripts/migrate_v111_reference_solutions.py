"""V1.11 迁移：questions 增加 reference_solutions_json 列（幂等）。"""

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
            cur.execute("SHOW COLUMNS FROM questions LIKE 'reference_solutions_json'")
            if cur.fetchone():
                print("reference_solutions_json already exists")
            else:
                cur.execute("ALTER TABLE questions ADD COLUMN reference_solutions_json TEXT NULL")
                conn.commit()
                print("added reference_solutions_json column")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
