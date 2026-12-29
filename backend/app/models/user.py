from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, SmallInteger, String

from app.db.session import Base


class User(Base):
    """用户表：学生与管理员同表，role 区分。"""

    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    email = Column(String(128), nullable=False, unique=True, index=True)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(16), nullable=False, default="student")  # 'student' | 'admin'
    nickname = Column(String(64), nullable=True)
    status = Column(SmallInteger, nullable=False, default=1)  # 1 启用 / 0 禁用
    created_at = Column(DateTime, nullable=False, default=datetime.now)
