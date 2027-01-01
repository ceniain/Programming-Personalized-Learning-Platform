"""知识库上传安全：扩展名白名单、文件头魔数校验、流式限流保存。"""
import zipfile
from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings

ALLOWED_EXT = {".pdf", ".md", ".txt", ".docx"}


def check_extension(filename: str | None) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "仅支持 PDF / Word(docx) / Markdown / TXT")
    return ext


def check_magic(path: Path, ext: str) -> None:
    """校验文件头与声明格式一致，文本文件需为 UTF-8。"""
    with open(path, "rb") as f:
        head = f.read(8)
    if ext == ".pdf" and not head.startswith(b"%PDF"):
        raise HTTPException(400, "文件内容与 PDF 格式不符")
    if ext == ".docx":
        if not head.startswith(b"PK"):
            raise HTTPException(400, "文件内容与 docx 格式不符")
        try:
            with zipfile.ZipFile(path) as z:
                infos = z.infolist()
                if not any(n.filename.startswith("word/") for n in infos):
                    raise HTTPException(400, "文件内容与 docx 格式不符")
                # 防 zip 炸弹：限制条目数量与解压后总大小
                if len(infos) > 2000 or sum(i.file_size for i in infos) > 100 * 1024 * 1024:
                    raise HTTPException(400, "docx 文件内部结构过大，已拒绝")
        except zipfile.BadZipFile:
            raise HTTPException(400, "文件内容与 docx 格式不符")
    if ext in (".md", ".txt"):
        try:
            Path(path).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise HTTPException(400, "文本文件需为 UTF-8 编码")


def save_upload_stream(file, save_path: Path) -> None:
    """分块流式写盘，超过上限立即终止并清理临时文件。"""
    total = 0
    try:
        with open(save_path, "wb") as out:
            while True:
                chunk = file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > settings.MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "文件超过 20MB 限制")
                out.write(chunk)
    except HTTPException:
        save_path.unlink(missing_ok=True)
        raise
