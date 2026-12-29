"""文档解析器：PDF 用 PyPDF2，DOCX 用 python-docx，MD/TXT 直接读取。"""

from pathlib import Path


def parse_document(file_path: str) -> str:
    suffix = Path(file_path).suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(file_path)
    if suffix == ".docx":
        return _parse_docx(file_path)
    return Path(file_path).read_text(encoding="utf-8", errors="ignore")


def _parse_pdf(file_path: str) -> str:
    from PyPDF2 import PdfReader

    reader = PdfReader(file_path)
    parts = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(parts)


def _parse_docx(file_path: str) -> str:
    """按文档顺序提取段落与表格文本（表格常存放代码示例与答案）。"""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(file_path)
    parts: list[str] = []
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            text = Paragraph(child, doc).text.strip()
            if text:
                parts.append(text)
        elif child.tag.endswith("}tbl"):
            table = Table(child, doc)
            rows = []
            for row in table.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                parts.append("\n".join(rows))
    return "\n".join(parts)
