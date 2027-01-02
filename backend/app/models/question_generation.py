"""智能出题：生成记录与候选题版本快照（生命周期状态显式区分）。"""

from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, SmallInteger, String, Text

from app.db.session import Base

# 候选题生命周期状态
CANDIDATE_GENERATED = "generated"  # 生成成功
CANDIDATE_VALIDATED = "validated"  # 自动校验通过（待人工审核）
CANDIDATE_REJECTED = "rejected"  # 自动校验拒绝
CANDIDATE_APPROVED = "approved"  # 人工审核通过
CANDIDATE_REVIEW_REJECTED = "review_rejected"  # 人工审核拒绝
CANDIDATE_PUBLISHED = "published"  # 已对学生发布


class QuestionGeneration(Base):
    """一次智能出题请求的过程记录（trace、请求参数、发布结果）。"""

    __tablename__ = "ai_question_generations"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    mode = Column(String(16), nullable=False)  # request / example / weak
    course_id = Column(BigInteger, nullable=True)
    kp_id = Column(BigInteger, nullable=True)
    request_json = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, default="failed")  # generated / failed
    trace_json = Column(Text, nullable=True)
    question_ids_json = Column(Text, nullable=True)  # 发布后回填的正式题目 ID 列表
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class QuestionCandidate(Base):
    """候选题不可变版本快照：生成内容、校验报告、审核记录与发布关联。"""

    __tablename__ = "ai_question_candidates"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    generation_id = Column(BigInteger, ForeignKey("ai_question_generations.id"), nullable=False, index=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    course_id = Column(BigInteger, nullable=False)
    kp_id = Column(BigInteger, nullable=True)
    question_type = Column(String(16), nullable=False)  # quiz / concept / code
    language = Column(String(16), nullable=True)
    difficulty = Column(SmallInteger, nullable=True)
    payload_json = Column(Text, nullable=False)  # 题目内容快照
    status = Column(String(16), nullable=False, default=CANDIDATE_GENERATED, index=True)
    version = Column(Integer, nullable=False, default=1)
    root_id = Column(BigInteger, nullable=True)  # 同一题目的版本链根候选 ID
    parent_candidate_id = Column(BigInteger, nullable=True)
    validation_json = Column(Text, nullable=True)  # 自动校验报告
    review_json = Column(Text, nullable=True)  # 审核人/时间/备注或拒绝原因
    question_id = Column(BigInteger, nullable=True)  # 发布后关联 questions.id
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)
    published_at = Column(DateTime, nullable=True)
