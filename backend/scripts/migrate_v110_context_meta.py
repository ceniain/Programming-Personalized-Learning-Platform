"""V1.10 迁移：qa_logs 增加 context_meta 列（幂等）。"""

import pymysql

from app.core.config import settings


def parse_db_url(url: str) -> dict:
    # mysql+pymysql://user:pass@host:port/db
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
            cur.execute("SHOW COLUMNS FROM qa_logs LIKE 'context_meta'")
            if cur.fetchone():
                print("context_meta already exists")
            else:
                cur.execute("ALTER TABLE qa_logs ADD COLUMN context_meta TEXT NULL")
                conn.commit()
                print("added context_meta column")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
