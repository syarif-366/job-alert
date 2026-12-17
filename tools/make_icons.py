"""Buat ikon PNG aplikasi (tas kerja putih di latar biru) tanpa library tambahan."""
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "web" / "icons"
BLUE, WHITE = (31, 78, 121), (255, 255, 255)


def in_rrect(x, y, x0, y0, x1, y1, r):
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def pixel(u, v):
    # u, v dalam 0..1. Ikon berada di zona aman tengah (maskable).
    body = in_rrect(u, v, 0.27, 0.38, 0.73, 0.70, 0.05)
    handle_outer = in_rrect(u, v, 0.40, 0.28, 0.60, 0.42, 0.04)
    handle_inner = in_rrect(u, v, 0.445, 0.325, 0.555, 0.42, 0.015)
    strap = 0.27 <= u <= 0.73 and 0.50 <= v <= 0.525
    clasp = 0.47 <= u <= 0.53 and 0.48 <= v <= 0.55
    white = (body and not strap) or (handle_outer and not handle_inner) or clasp
    if strap and not clasp:
        white = False
    return WHITE if white else BLUE


def png(size):
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            rows.extend(pixel((x + 0.5) / size, (y + 0.5) / size))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for s in (192, 512):
        (OUT / f"icon-{s}.png").write_bytes(png(s))
        print("ditulis", OUT / f"icon-{s}.png")
