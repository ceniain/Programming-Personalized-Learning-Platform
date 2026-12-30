from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Text

from app.db.session import Base


class TempPlan(Base):
    """对话式临时学习计划（V1.12）：由 Planner 根据考试目标/时间约束生成，可导入覆盖学习路径。"""

    __tablename__ = "temp_plans"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False)
    title = Column(String(128), nullable=False)
    days = Column(Integer, default=7)
    daily_minutes = Column(Integer, default=60)
    plan_json = Column(Text, nullable=True)  # {summary, items:[{day, kp_id, kp_name, minutes, task, mastery, reason}]}
    status = Column(String(16), default="draft")  # draft / imported
    created_at = Column(DateTime, default=datetime.now)
