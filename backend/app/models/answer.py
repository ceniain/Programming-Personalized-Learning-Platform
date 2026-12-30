"""答题记录表：每次作答（测评/概念题/编程题/错题重练）落库，作为错题本、练习记录、通过率统计的数据基础。"""
from __future__ import annotations
from datetime import datetime
from sqlalchemy import Column, BigInteger, Integer, String, DateTime, ForeignKey, Text, Float
from sqlalchemy.orm import relationship

from app.db.session import Base


class AnswerRecord(Base):
    __tablename__ = "answer_records"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    question_id = Column(BigInteger, ForeignKey("questions.id"), nullable=False, index=True)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False, index=True)
    kp_id = Column(BigInteger, ForeignKey("knowledge_points.id"), nullable=True, index=True)
    question_type = Column(String(20), nullable=False)  # quiz / concept / code
    source = Column(String(20), nullable=False)  # onboarding / node / ide / retry
    student_answer = Column(Text, nullable=True)  # 学生作答内容（代码/选项）
    is_correct = Column(Integer, nullable=True)  # 1 对 / 0 错 / NULL 自由练习（未判分）
    score = Column(Float, nullable=True)  # 编程题通过率 0~1
    mastery_before = Column(Integer, nullable=True)  # 作答前掌握度
    mastery_after = Column(Integer, nullable=True)  # 作答后掌握度
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    user = relationship("User")
    question = relationship("Question")
