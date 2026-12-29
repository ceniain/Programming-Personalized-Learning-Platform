from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Text

from app.db.session import Base


class KbDocument(Base):
    """知识库文档（PDF/MD/TXT），处理状态机：pending/processing/success/failed。"""

    __tablename__ = "kb_documents"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    title = Column(String(256), nullable=True)
    course_id = Column(BigInteger, ForeignKey("courses.id"), nullable=False)
    chapter = Column(String(128), nullable=True)
    uploader_id = Column(BigInteger, nullable=True)
    status = Column(String(16), nullable=False, default="pending")
    file_path = Column(String(512), nullable=True)
    error_msg = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class KbChunk(Base):
    """知识切片：文本存 MySQL，向量存 Chroma（chroma_id 关联）。"""

    __tablename__ = "kb_chunks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    doc_id = Column(BigInteger, ForeignKey("kb_documents.id"), nullable=False)
    chunk_index = Column(Integer, nullable=False, default=0)
    content = Column(Text, nullable=False)
    source_loc = Column(String(128), nullable=True)
    chroma_id = Column(String(64), nullable=True)
