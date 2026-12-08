#!/usr/bin/env python3
"""Provisional app icon (Q-54 a), only for packaging until R2 of docs/marca.md (stdlib only, Python >= 3.10).

An accent square (#4391d7) with the buttons' chamfer at scale (10 px on a 44 px button: the top-right corner cut at
45 degrees), no letters, transparent outside. Writes icono-256.png, icono-512.png and icono.ico (PNG inside).
Usage: icono.py [--out DIR]
"""

from __future__ import annotations

import argparse
import struct
import sys
import zlib
from pathlib import Path

ACCENT = (0x43, 0x91, 0xD7)
CHAMFER_RATIO = 10 / 44
SIZES = (256, 512)
OUT = Path(__file__).resolve().parent.parent / "app" / "crates" / "gvsd-app" / "assets"


def chamfer(size: int) -> int:
    return round(size * CHAMFER_RATIO)


def pixel(size: int, x: int, y: int) -> tuple[int, int, int, int]:
    """RGBA of (x, y), y down: transparent above the 45-degree cut of the top-right corner."""
    cut = chamfer(size)
    outside = (size - 1 - x) + y < cut
    return (0, 0, 0, 0) if outside else (*ACCENT, 255)


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def png(size: int) -> bytes:
    rows = b"".join(b"\x00" + b"".join(bytes(pixel(size, x, y)) for x in range(size)) for y in range(size))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(rows, 9))
            + _chunk(b"IEND", b""))


def ico(images: dict[int, bytes]) -> bytes:
    """An .ico whose entries are PNG (Vista+); 256 is written as 0 in the one-byte size fields."""
    entries = sorted(images.items())
    offset = 6 + 16 * len(entries)
    head = struct.pack("<HHH", 0, 1, len(entries))
    body = b""
    for size, data in entries:
        side = 0 if size >= 256 else size
        head += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    return head + body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    options = parser.parse_args(argv)
    options.out.mkdir(parents=True, exist_ok=True)
    images = {size: png(size) for size in SIZES}
    for size, data in images.items():
        (options.out / f"icono-{size}.png").write_bytes(data)
    (options.out / "icono.ico").write_bytes(ico({256: images[256]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
