from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, SmallInteger, String, Text

from app.db.session import Base


class Question(Base):
    """统一题库：quiz 入学测评题 / concept 知识点概念题 / code 编程代码题，按 type 分字段。"""

    __tablename__ = "questions"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    kp_id = Column(BigInteger, ForeignKey("knowledge_points.id"), nullable=True)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False)
    type = Column(String(16), nullable=False)  # quiz / concept / code
    difficulty = Column(SmallInteger, default=1)
    stem = Column(Text, nullable=False)
    options_json = Column(Text, nullable=True)  # 选择题选项
    answer = Column(String(256), nullable=True)  # 选择题存字母，简答题存要点
    language = Column(String(16), nullable=True)  # code 题：python / c
    starter_code = Column(Text, nullable=True)  # code 题
    test_cases_json = Column(Text, nullable=True)  # code 题
    reference_solutions_json = Column(Text, nullable=True)  # code 题：参考代码（可多种解法）JSON [{title, language, code, explanation}]
    concept_rubric = Column(Text, nullable=True)  # concept 简答题判分要点
    explanation = Column(Text, nullable=True)  # 答案解析
    source = Column(String(16), nullable=False, default="bank", server_default="bank")  # bank / ai
    generation_id = Column(BigInteger, nullable=True, index=True)  # AI 出题生成记录 ID
    candidate_id = Column(BigInteger, nullable=True)  # 当前已发布的候选版本 ID
    version = Column(Integer, nullable=False, default=1, server_default="1")  # 已发布版本号
    created_at = Column(DateTime, default=datetime.now)
