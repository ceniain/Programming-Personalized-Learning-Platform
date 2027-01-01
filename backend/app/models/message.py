"""学生留言表：学生对题目有疑问时向管理员提问，管理员在后台回复。"""
from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, String, Text

from app.db.session import Base


class Message(Base):
    __tablename__ = "messages"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    student_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    question_id = Column(BigInteger, ForeignKey("questions.id"), nullable=True, index=True)
    kind = Column(String(16), nullable=False, default="question")  # question 题目留言 / kb_miss 知识库缺失反馈
    course_id = Column(BigInteger, nullable=True, index=True)  # kb_miss 反馈所属课程
    content = Column(Text, nullable=False)
    admin_reply = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, default="pending")  # pending 待回复 / replied 已回复
    created_at = Column(DateTime, default=datetime.now, index=True)
    replied_at = Column(DateTime, nullable=True)
