"""操作审计日志表：记录管理员敏感操作与登录/限流等安全事件。"""
from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, String, Text

from app.db.session import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    actor_id = Column(BigInteger, nullable=True, index=True)
    action = Column(String(64), nullable=False, index=True)
    target_type = Column(String(32), nullable=True)
    target_id = Column(BigInteger, nullable=True)
    detail = Column(Text, nullable=True)  # JSON 文本
    ip = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now, index=True)
