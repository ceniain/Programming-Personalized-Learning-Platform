"""V1.13 迁移：code_runs 增加学习行为分析字段（幂等）。"""

import pymysql

from app.core.config import settings

COLUMNS = [
    ("stdin", "TEXT NULL"),
    ("error_type", "VARCHAR(16) NULL"),
    ("run_seq", "SMALLINT NULL DEFAULT 1"),
    ("diff_span", "FLOAT NULL"),
    ("elapsed_sec", "FLOAT NULL"),
    ("behavior_type", "VARCHAR(16) NULL"),
]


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
            for name, ddl in COLUMNS:
                cur.execute(f"SHOW COLUMNS FROM code_runs LIKE '{name}'")
                if cur.fetchone():
                    print(f"{name} already exists")
                else:
                    cur.execute(f"ALTER TABLE code_runs ADD COLUMN {name} {ddl}")
                    conn.commit()
                    print(f"added {name} column")
            print("code_runs behavior columns ready")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
