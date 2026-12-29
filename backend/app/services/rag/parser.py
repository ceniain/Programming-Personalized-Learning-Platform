"""文档解析器：PDF 用 PyPDF2，MD/TXT 直接读取。"""

from pathlib import Path


def parse_document(file_path: str) -> str:
    suffix = Path(file_path).suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(file_path)
    return Path(file_path).read_text(encoding="utf-8", errors="ignore")


def _parse_pdf(file_path: str) -> str:
    from PyPDF2 import PdfReader

    reader = PdfReader(file_path)
    parts = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(parts)
