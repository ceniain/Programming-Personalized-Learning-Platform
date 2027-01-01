"""V1.15 安全迁移：users 表新增 token_version 字段 + 新建 audit_logs 表（幂等）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text

from app.db.session import engine


def column_exists(conn, table: str, column: str) -> bool:
    row = conn.execute(
        text(
            "SELECT COUNT(*) FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND COLUMN_NAME = :c"
        ),
        {"t": table, "c": column},
    ).scalar()
    return int(row or 0) > 0


def main() -> None:
    with engine.begin() as conn:
        if column_exists(conn, "users", "token_version"):
            print("token_version skipped: 已存在")
        else:
            conn.execute(text("ALTER TABLE users ADD COLUMN token_version INT NOT NULL DEFAULT 0"))
            print("token_version added")

        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    actor_id BIGINT NULL,
                    action VARCHAR(64) NOT NULL,
                    target_type VARCHAR(32) NULL,
                    target_id BIGINT NULL,
                    detail TEXT NULL,
                    ip VARCHAR(64) NULL,
                    user_agent VARCHAR(255) NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    INDEX ix_audit_logs_actor_id (actor_id),
                    INDEX ix_audit_logs_action (action),
                    INDEX ix_audit_logs_created_at (created_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )
        print("audit_logs ready")


if __name__ == "__main__":
    main()
