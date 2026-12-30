from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, Float, SmallInteger, String, Text

from app.db.session import Base


class QaLog(Base):
    """问答审计日志：提问→检索→回答→校验 的可追溯闭环。"""

    __tablename__ = "qa_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, nullable=True)
    question = Column(Text, nullable=False)
    retrieved_ids = Column(Text, nullable=True)  # JSON 数组：命中的 kb_chunk id
    answer = Column(Text, nullable=True)
    guard_result = Column(String(16), nullable=True)  # passed / regenerated / fallback
    context_meta = Column(Text, nullable=True)  # JSON：本轮注入上下文统计（历史/画像/片段/字数预算/裁剪）
    created_at = Column(DateTime, default=datetime.now)


class CodeRun(Base):
    """代码运行记录：用于画像与错题本。"""

    __tablename__ = "code_runs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, nullable=True)
    exercise_id = Column(BigInteger, nullable=True)
    language = Column(String(16), nullable=True)  # python / c
    code = Column(Text, nullable=False)
    stdout = Column(Text, nullable=True)
    stderr = Column(Text, nullable=True)
    passed = Column(SmallInteger, nullable=True)  # 1 通过 / 0 未通过 / NULL 自由运行
    coach_feedback = Column(Text, nullable=True)
    # V1.13 过程性学习行为字段
    stdin = Column(Text, nullable=True)  # 本次自定义输入
    error_type = Column(String(16), nullable=True)  # syntax / runtime / wrong_answer / passed / free
    run_seq = Column(SmallInteger, nullable=True, default=1)  # 连续运行序号
    diff_span = Column(Float, nullable=True)  # 与上一次运行代码的差异比例 0~1
    elapsed_sec = Column(Float, nullable=True)  # 与上一次运行的间隔秒数
    behavior_type = Column(String(16), nullable=True)  # initial / normal / syntax / logic / concept / blind
    created_at = Column(DateTime, default=datetime.now)
