from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, SmallInteger, String, Text, UniqueConstraint

from app.db.session import Base


class Course(Base):
    """课程方向主数据：四门方向 + 后续可扩展。"""

    __tablename__ = "courses"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(64), nullable=False)
    code = Column(String(32), nullable=False, unique=True)  # python / c / ds / net
    description = Column(String(256), nullable=True)
    language = Column(String(16), nullable=False, default="none")  # python / c / none
    created_at = Column(DateTime, default=datetime.now)


class KnowledgePoint(Base):
    """知识点，挂在课程下。"""

    __tablename__ = "knowledge_points"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False)
    name = Column(String(64), nullable=False)
    difficulty = Column(SmallInteger, nullable=False, default=1)  # 1~5
    summary = Column(Text, nullable=True)


class KnowledgeRelation(Base):
    """知识图谱边（有向）：前置依赖 / 相关关联。"""

    __tablename__ = "knowledge_relations"
    __table_args__ = (UniqueConstraint("from_kp_id", "to_kp_id", name="uq_kp_relation"),)

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    from_kp_id = Column(BigInteger, ForeignKey("knowledge_points.id"), nullable=False)
    to_kp_id = Column(BigInteger, ForeignKey("knowledge_points.id"), nullable=False)
    relation_type = Column(String(16), nullable=False, default="prereq")  # prereq / related


class PathTemplate(Base):
    """每门课程一份标准路径模板（按拓扑序排列的 kp_id 数组）。"""

    __tablename__ = "path_template"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False, unique=True)
    name = Column(String(64), nullable=True)
    node_sequence_json = Column(Text, nullable=True)  # JSON: [kp_id, ...]
    updated_at = Column(DateTime, default=datetime.now)
