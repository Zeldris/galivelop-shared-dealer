"""The packages carry the licence text of every font inside the binary (OFL 1.1, condition 2)."""

import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app" / "crates" / "gvsd-app"


class FontLicencesTest(unittest.TestCase):
    def test_every_font_licence_is_a_packaged_resource(self):
        text = (APP / "Cargo.toml").read_text("utf-8")
        found = re.search(r"^resources\s*=\s*\[(.*?)\]\s*$", text, re.M | re.S)
        self.assertIsNotNone(found, "no resources in [package.metadata.packager]")
        packaged = set(re.findall(r'src\s*=\s*"([^"]*)"', found.group(1)))
        licences = {f"assets/fonts/{p.name}" for p in (APP / "assets" / "fonts").glob("*-OFL.txt")}
        self.assertEqual(len(licences), len(list((APP / "assets" / "fonts").glob("*.ttf"))))
        self.assertEqual(licences - packaged, set(), "font licences missing from the packages")


if __name__ == "__main__":
    unittest.main()
