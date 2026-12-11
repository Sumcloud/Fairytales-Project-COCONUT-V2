"""Tiny dependency-free PNG writer for placeholders and mock images."""
from __future__ import annotations

import struct
import zlib


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def gradient_png(top: str, bottom: str, width: int = 256, height: int = 256, stripe: str | None = None) -> bytes:
    """Vertical gradient between two hex colours, optional centre stripe as a simple 'pin' mark."""
    t, b = hex_to_rgb(top), hex_to_rgb(bottom)
    s = hex_to_rgb(stripe) if stripe else None
    rows = []
    for y in range(height):
        f = y / max(1, height - 1)
        col = bytes(int(t[i] + (b[i] - t[i]) * f) for i in range(3))
        row = bytearray(col * width)
        if s and height * 0.45 < y < height * 0.55:
            x0, x1 = int(width * 0.3), int(width * 0.7)
            row[x0 * 3 : x1 * 3] = bytes(s) * (x1 - x0)
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")


def placeholder_png() -> bytes:
    return gradient_png("#eeeaf4", "#d9d3e6", stripe="#c4bcd6")
