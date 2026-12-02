"""Safe server-side image validation for store logos and optional product image URLs."""
import base64
import binascii
import struct
from urllib.parse import urlparse

MAX_LOGO_BYTES = 256 * 1024  # 256 KB raw binary limit
MIN_DIM = 16
MAX_DIM = 2048


def _png_dimensions(raw: bytes) -> tuple[int, int] | None:
    if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    width, height = struct.unpack(">II", raw[16:24])
    return int(width), int(height)


def _jpeg_dimensions(raw: bytes) -> tuple[int, int] | None:
    if len(raw) < 4 or raw[:2] != b"\xff\xd8":
        return None
    idx = 2
    while idx + 4 < len(raw):
        if raw[idx] != 0xFF:
            break
        marker = raw[idx + 1]
        idx += 2
        if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
            continue
        if idx + 2 > len(raw):
            break
        seg_len = struct.unpack(">H", raw[idx : idx + 2])[0]
        if seg_len < 2 or idx + seg_len > len(raw):
            break
        if marker in (0xC0, 0xC1, 0xC2, 0xC3):
            if idx + 7 <= len(raw):
                height, width = struct.unpack(">HH", raw[idx + 3 : idx + 7])
                return int(width), int(height)
            return None
        idx += seg_len
    return None


def _webp_dimensions(raw: bytes) -> tuple[int, int] | None:
    if len(raw) < 30 or raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
        return None
    chunk = raw[12:16]
    if chunk == b"VP8X" and len(raw) >= 30:
        w = int.from_bytes(raw[24:27], "little") + 1
        h = int.from_bytes(raw[27:30], "little") + 1
        return w, h
    if chunk == b"VP8 " and len(raw) >= 30:
        w, h = struct.unpack("<HH", raw[26:30])
        return int(w & 0x3FFF), int(h & 0x3FFF)
    if chunk == b"VP8L" and len(raw) >= 25:
        bits = int.from_bytes(raw[21:25], "little")
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        return w, h
    return None


def validate_store_logo(value: str | None) -> str | None:
    """Validate optional store logo: raster data URI (PNG/JPEG/WebP <= 256KB) or HTTPS URL."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None

    if cleaned.lower().startswith(("https://", "http://")):
        return validate_image_url(cleaned)

    if not cleaned.startswith("data:image/"):
        raise ValueError("Store logo must be an HTTPS image URL or a PNG/JPEG/WebP data upload.")

    header, sep, b64_part = cleaned.partition(";base64,")
    if not sep:
        raise ValueError("Logo data URI must be base64 encoded.")

    mime = header[len("data:") :].lower()
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("Only PNG, JPEG, and WebP raster images are permitted (SVG is disallowed).")

    try:
        raw = base64.b64decode(b64_part, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Logo image contains invalid base64 content.") from exc

    if len(raw) == 0 or len(raw) > MAX_LOGO_BYTES:
        raise ValueError("Logo image must be between 1 byte and 256 KB.")

    dims: tuple[int, int] | None = None
    if mime == "image/png":
        dims = _png_dimensions(raw)
    elif mime == "image/jpeg":
        dims = _jpeg_dimensions(raw)
    elif mime == "image/webp":
        dims = _webp_dimensions(raw)

    if dims is None:
        raise ValueError("Logo image binary signature does not match its declared format.")

    width, height = dims
    if width < MIN_DIM or height < MIN_DIM or width > MAX_DIM or height > MAX_DIM:
        raise ValueError(
            f"Logo dimensions must be between {MIN_DIM}x{MIN_DIM} and {MAX_DIM}x{MAX_DIM} px."
        )

    return cleaned


def validate_image_url(value: str | None) -> str | None:
    """Validate optional product/logo URL strictly (HTTPS/HTTP only, never javascript: or SVG)."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"https", "http"} or not parsed.netloc:
        raise ValueError("Image URL must be a valid http:// or https:// URL.")
    if len(cleaned) > 500:
        raise ValueError("Image URL cannot exceed 500 characters.")
    return cleaned
