"""The graphic assets that [package.metadata.packager] and its .nsis table name (docs/marca.md, R2, R4, R5)."""

import re
import struct
import unittest
from pathlib import Path

CRATE = Path(__file__).resolve().parent.parent / "app" / "crates" / "gvsd-app"


def table(name):
    """The body of the table [name] of Cargo.toml (no tomllib in Python 3.10)."""
    text = (CRATE / "Cargo.toml").read_text(encoding="utf-8")
    return re.search(rf"^\[{re.escape(name)}\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S).group(1)


def png_header(data):
    """(width, height, bit depth, colour type) of a PNG."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    return struct.unpack(">IIBB", data[16:26])


class AssetsTest(unittest.TestCase):
    def nsis_asset(self, key):
        found = re.search(rf'^{key} = "([^"]+)"$', table("package.metadata.packager.nsis"), re.M)
        self.assertIsNotNone(found, f"no {key} in [package.metadata.packager.nsis]")
        return (CRATE / found.group(1)).read_bytes()

    def test_icons_are_the_five_rgba_pngs_and_the_ico(self):
        found = re.search(r"^icons = \[(.*?)\]", table("package.metadata.packager"), re.M | re.S)
        names = re.findall(r'"([^"]+)"', found.group(1))
        sizes = (32, 64, 128, 256, 512)
        self.assertEqual(names, [f"assets/icono-{size}.png" for size in sizes] + ["assets/icono.ico"])
        for size, name in zip(sizes, names):
            self.assertEqual(png_header((CRATE / name).read_bytes()), (size, size, 8, 6), name)

    def test_installer_icon_holds_every_size_as_png(self):
        data = self.nsis_asset("installer-icon")
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind), (0, 1))
        sizes = []
        for i in range(count):
            side, _, _, _, _, _, length, offset = struct.unpack("<BBBBHHII", data[6 + 16 * i:22 + 16 * i])
            size = side or 256
            self.assertEqual(png_header(data[offset:offset + length])[:2], (size, size))
            sizes.append(size)
        self.assertEqual(sorted(sizes), [16, 24, 32, 48, 64, 256])

    def test_windows_executable_embeds_the_icon(self):
        self.assertIn("winresource", table("target.'cfg(windows)'.build-dependencies"))
        build = CRATE / "build.rs"
        self.assertTrue(build.is_file(), "no build.rs: gvsd-app.exe has no icon")
        self.assertIn('.set_icon("assets/icono.ico")', build.read_text(encoding="utf-8"))

    def test_installer_images_are_24_bit_bmps_of_the_nsis_sizes(self):
        for key, size in (("header-image", (150, 57)), ("sidebar-image", (164, 314))):
            data = self.nsis_asset(key)
            self.assertEqual(data[:2], b"BM", key)
            width, height, _, bits, compression = struct.unpack("<iiHHI", data[18:34])
            self.assertEqual(((width, height), bits, compression), (size, 24, 0), key)


if __name__ == "__main__":
    unittest.main()
