from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, Integer, SmallInteger, String, Text

from app.db.session import Base


class User(Base):
    """用户表：学生与管理员同表，role 区分。"""

    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    email = Column(String(128), nullable=False, unique=True, index=True)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(16), nullable=False, default="student")  # 'student' | 'admin'
    nickname = Column(String(64), nullable=True)
    avatar_url = Column(String(255), nullable=True)  # preset:<id> 或 file:<filename>
    bio = Column(String(100), nullable=True)  # 个人签名
    preferences_json = Column(Text, nullable=True)  # 用户偏好（P2）
    status = Column(SmallInteger, nullable=False, default=1)  # 1 启用 / 0 禁用
    token_version = Column(Integer, nullable=False, default=0, server_default="0")  # 令牌版本，变更后旧令牌失效
    created_at = Column(DateTime, nullable=False, default=datetime.now)
