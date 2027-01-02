"""个人头像存储：预设头像白名单 + 本地上传安全校验与压缩。"""
import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps

AVATAR_DIR = Path(__file__).resolve().parents[2] / "uploads" / "avatars"
PRESET_IDS = ("mint-1", "mint-2", "pink-1", "pink-2", "brown-1", "cream-1")
MAX_BYTES = 2 * 1024 * 1024


def _is_supported_image(data: bytes) -> bool:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if data[:3] == b"\xff\xd8\xff":
        return True
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def validate_and_save_avatar(user_id: int, data: bytes) -> str:
    """校验魔数、解码并裁剪压缩为 256x256 PNG，返回 avatar_url 标识。"""
    if not data:
        raise ValueError("请选择头像图片")
    if len(data) > MAX_BYTES:
        raise ValueError("头像不能超过 2MB")
    if not _is_supported_image(data):
        raise ValueError("仅支持 JPG/PNG/WebP 图片")
    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()
        image = Image.open(io.BytesIO(data))
        image = ImageOps.exif_transpose(image).convert("RGBA")
        side = min(image.width, image.height)
        left = (image.width - side) // 2
        top = (image.height - side) // 2
        image = image.crop((left, top, left + side, top + side)).resize((256, 256), Image.LANCZOS)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("图片文件损坏或格式不支持") from exc
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{user_id}_{uuid.uuid4().hex}.png"
    image.save(AVATAR_DIR / name, "PNG", optimize=True)
    return f"file:{name}"


def remove_avatar_file(avatar_url: str | None) -> None:
    path = avatar_file_path(avatar_url)
    if path is not None:
        path.unlink(missing_ok=True)


def avatar_file_path(avatar_url: str | None) -> Path | None:
    if not avatar_url or not avatar_url.startswith("file:"):
        return None
    name = avatar_url.removeprefix("file:")
    if "/" in name or "\\" in name or ".." in name:
        return None
    path = AVATAR_DIR / name
    return path if path.is_file() else None
