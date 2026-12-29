from datetime import datetime, date

from sqlalchemy import BigInteger, Column, Date, DateTime, Float, ForeignKey, Integer, SmallInteger, String, Text

from app.db.session import Base


class Profile(Base):
    """掌握度画像：一人一份，mastery_json 语义为 BKT 掌握概率 P(L)×100。"""

    __tablename__ = "profiles"

    user_id = Column(BigInteger, ForeignKey("users.id"), primary_key=True)
    mastery_json = Column(Text, nullable=True)  # {kp_id: 0~100}
    bkt_params_json = Column(Text, nullable=True)  # {kp_id: {P_L0,P_T,P_S,P_G}}
    streak_days = Column(Integer, default=0)
    updated_at = Column(DateTime, default=datetime.now)


class LearningPath(Base):
    """学习路径：每门课程一条。"""

    __tablename__ = "learning_paths"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False)
    current_node_id = Column(BigInteger, nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class PathNode(Base):
    """路径节点：含 SM-2 间隔重复三量。"""

    __tablename__ = "path_nodes"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    path_id = Column(BigInteger, ForeignKey("learning_paths.id"), nullable=False)
    kp_id = Column(BigInteger, ForeignKey("knowledge_points.id"), nullable=False)
    status = Column(String(16), nullable=False, default="pending")  # pending/learning/mastered/review
    sort = Column(Integer, default=0)
    ease_factor = Column(Float, default=2.5)  # SM-2 难度因子（下限 1.3）
    interval_days = Column(Integer, default=0)  # SM-2 当前复习间隔
    next_review_at = Column(Date, nullable=True)  # SM-2 下次复习日期


class OnboardingQuiz(Base):
    """入学测评记录。"""

    __tablename__ = "onboarding_quiz"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False)
    total_score = Column(Integer, default=0)
    dimension_scores_json = Column(Text, nullable=True)  # {kp_id: 得分}
    created_at = Column(DateTime, default=datetime.now)
