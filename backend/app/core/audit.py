"""审计日志写入：记录管理员敏感操作与登录/限流等安全事件。"""
import json

from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.user import User


def write_audit(
    db: Session,
    *,
    actor_id: int | None,
    action: str,
    target_type: str | None = None,
    target_id: int | None = None,
    detail: dict | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
) -> None:
    """写入一条审计记录（兼容旧数据库 token_version 未刷新情况，失败不阻塞业务）。"""
    try:
        db.add(
            AuditLog(
                actor_id=actor_id,
                action=action,
                target_type=target_type,
                target_id=target_id,
                detail=json.dumps(detail or {}, ensure_ascii=False),
                ip=ip,
                user_agent=(user_agent or "")[:255] or None,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
