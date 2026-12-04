"""Generate valid Windows multi-size .ico and 256x256 .png application icons (pure stdlib)."""

import struct
import zlib
from pathlib import Path


def _encode_png(width: int, height: int, rgba: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw_rows = bytearray()
    stride = width * 4
    for y in range(height):
        raw_rows.append(0)
        raw_rows.extend(rgba[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _render_emblem(size: int) -> bytes:
    """Render rounded Navy (#0F172A) + Emerald (#059669) storefront bag emblem."""
    buf = bytearray(size * size * 4)
    radius = size * 0.20

    def set_px(x: int, y: int, r: int, g: int, b: int, a: int = 255) -> None:
        idx = (y * size + x) * 4
        buf[idx] = r
        buf[idx + 1] = g
        buf[idx + 2] = b
        buf[idx + 3] = a

    for y in range(size):
        for x in range(size):
            # Rounded square mask
            dx = max(0.0, radius - x, x - (size - 1 - radius))
            dy = max(0.0, radius - y, y - (size - 1 - radius))
            if dx * dx + dy * dy > radius * radius:
                set_px(x, y, 0, 0, 0, 0)
                continue

            nx = x / size
            ny = y / size
            # Inner emerald accent badge (bag body + handle)
            in_body = 0.24 <= nx <= 0.76 and 0.34 <= ny <= 0.78
            in_handle = (
                0.36 <= nx <= 0.64
                and 0.20 <= ny <= 0.36
                and (nx <= 0.42 or nx >= 0.58 or ny <= 0.26)
            )
            # Subtle white geometric mark inside bag
            in_stripe = 0.34 <= nx <= 0.66 and 0.52 <= ny <= 0.59

            if in_stripe and in_body:
                set_px(x, y, 255, 255, 255, 255)
            elif in_body or in_handle:
                set_px(x, y, 5, 150, 105, 255)  # Emerald #059669
            else:
                set_px(x, y, 15, 23, 42, 255)  # Navy #0F172A
    return bytes(buf)


def build_icons(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    sizes = [16, 32, 48, 64, 128, 256]
    png_blobs: list[tuple[int, bytes]] = []
    for sz in sizes:
        rgba = _render_emblem(sz)
        png_bytes = _encode_png(sz, sz, rgba)
        png_blobs.append((sz, png_bytes))
        if sz == 256:
            (out_dir / "icon.png").write_bytes(png_bytes)

    # Pack PNG-compressed Vista+ Windows ICO container
    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = bytearray()
    payload = bytearray()
    for sz, blob in png_blobs:
        dim = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset))
        payload.extend(blob)
        offset += len(blob)

    (out_dir / "icon.ico").write_bytes(header + bytes(entries) + bytes(payload))
    print(f"Generated {out_dir / 'icon.ico'} and {out_dir / 'icon.png'}")


if __name__ == "__main__":
    build_icons(Path(r"c:\Users\HP\SmartRetail-AI\desktop\assets"))
