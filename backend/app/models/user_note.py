"""学生知识点笔记表：每个学生对每个知识点至多一条笔记。"""

from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Text, UniqueConstraint

from app.db.session import Base


class UserNote(Base):
    __tablename__ = "user_notes"
    __table_args__ = (UniqueConstraint("user_id", "kp_id", name="uq_user_note"),)

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    kp_id = Column(BigInteger, ForeignKey("knowledge_points.id"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)
