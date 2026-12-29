from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, UniqueConstraint

from app.db.session import Base


class UserCourseEnrollment(Base):
    """学生选择的学习方向（多对多），学生只对已选方向生成测评与路径。"""

    __tablename__ = "user_course_enrollments"
    __table_args__ = (UniqueConstraint("user_id", "course_id", name="uq_user_course"),)

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False)
    enrolled_at = Column(DateTime, default=datetime.now)
