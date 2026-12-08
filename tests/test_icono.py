import importlib.util
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "app" / "crates" / "gvsd-app" / "assets"


def _load_tool():
    spec = importlib.util.spec_from_file_location("tool_icono", ROOT / "tools" / "icono.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def decode(data):
    """(width, height, rows of RGBA bytes) of an 8-bit RGBA PNG with filter 0 on every row."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, size = 8, b"", None
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            size = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    width, height, depth, colour = size
    assert (depth, colour) == (8, 6)
    raw = zlib.decompress(idat)
    stride = 1 + 4 * width
    return width, height, [raw[y * stride + 1:(y + 1) * stride] for y in range(height)]


def at(rows, x, y):
    return tuple(rows[y][4 * x:4 * x + 4])


class IconoTest(unittest.TestCase):
    def setUp(self):
        self.tool = _load_tool()

    def test_committed_pngs_have_their_size_and_the_chamfer(self):
        for size in (256, 512):
            width, height, rows = decode((ASSETS / f"icono-{size}.png").read_bytes())
            self.assertEqual((width, height), (size, size))
            cut = round(size * 10 / 44)
            accent = (0x43, 0x91, 0xD7, 255)
            self.assertEqual(at(rows, size - 1, 0), (0, 0, 0, 0))
            self.assertEqual(at(rows, size - cut, 0), (0, 0, 0, 0))
            self.assertEqual(at(rows, size - cut - 1, 0), accent)
            self.assertEqual(at(rows, size - 1, cut), accent)
            self.assertEqual(at(rows, size - 1, cut - 1), (0, 0, 0, 0))
            for corner in ((0, 0), (0, size - 1), (size - 1, size - 1), (size // 2, size // 2)):
                self.assertEqual(at(rows, *corner), accent)

    def test_ico_holds_the_256_png(self):
        data = (ASSETS / "icono.ico").read_bytes()
        self.assertEqual(struct.unpack("<HHH", data[:6]), (0, 1, 1))
        side, _, _, _, planes, bits, length, offset = struct.unpack("<BBBBHHII", data[6:22])
        self.assertEqual((side, planes, bits), (0, 1, 32))
        self.assertEqual(data[offset:offset + length], (ASSETS / "icono-256.png").read_bytes())

    def test_committed_files_are_what_the_script_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.tool.main(["--out", tmp]), 0)
            for name in ("icono-256.png", "icono-512.png", "icono.ico"):
                self.assertEqual((Path(tmp) / name).read_bytes(), (ASSETS / name).read_bytes(), name)


if __name__ == "__main__":
    unittest.main()
