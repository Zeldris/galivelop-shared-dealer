"""Qué rutas puede llevar una Entrega (`gvsd/paths.py`); `deliver` y `fetch` usan la misma comprobación."""

import unittest

from gvsd import paths
from gvsd.errors import GvsdError


class CheckPathsTest(unittest.TestCase):
    def refuses(self, why, *given):
        with self.assertRaises(GvsdError) as caught:
            paths.check_paths(given)
        self.assertEqual(caught.exception.code, "unsafe_path")
        self.assertIn(why, caught.exception.message)
        return caught.exception.message

    def test_unsafe_names_on_any_platform(self):
        cases = {"/etc/x": "relative", "../x": "relative", "a/../x": "relative", "a//b": "relative", "a/./b": "relative",
                 "": "relative", "a/": "relative", "C:/x": "':'", "C:x": "':'", "a\\b": "'\\\\'", "a/b:c": "':'",
                 "a<b": "'<'", "a>b": "'>'", 'a"b': "'\"'", "a|b": "'|'", "a?b": "'?'", "a*b": "'*'",
                 "a\nb": "'\\n'", "a\x00b": "'\\x00'", "a\x7fb": "'\\x7f'", "CON": "reserved", "a/nul.txt": "reserved",
                 "com1.tar.gz/x": "reserved", "LPT9": "reserved", "aux .txt": "reserved", "COM¹": "reserved",
                 "conin$": "reserved", "a./b": "dot or a space", "a ": "dot or a space", ".git/config": "folder of git",
                 "a/.GIT/x": "folder of git", "git~1/x": "folder of git", ".g\u200cit/x": "folder of git",
                 "\ud800": "valid Unicode"}
        for path, why in cases.items():
            with self.subTest(path=path):
                self.assertIn(repr(path), self.refuses(why, "ok", path))

    def test_names_that_only_look_unsafe(self):
        paths.check_paths(["console.txt", "com10", "a.b/.gitignore", ".github/x", "nul_/x", "com/x", "ñ/日本 1.png", "..a"])
        paths.check_paths(["A/x", "a/y"])  # dos carpetas que solo difieren en mayúsculas no chocan

    def test_paths_that_clash_when_case_and_unicode_form_do_not_count(self):
        for first, second, why in (("a/Icon.png", "A/icon.png", "same file"), ("x/\u00f1", "x/n\u0303", "same file"),
                                   ("\u00c9", "e\u0301", "same file"), ("d/a", "D/A/b", "needs a folder"),
                                   ("d/A/b", "d/a", "needs a folder")):
            for given in ((first, second), (second, first)):
                with self.subTest(paths=given):
                    self.refuses(why, *given)

    def test_the_caller_chooses_the_code(self):
        for given in (("aux",), ("a", "A"), ("a", "a/b")):
            with self.subTest(paths=given), self.assertRaises(GvsdError) as caught:
                paths.check_paths(given, "usage")
            self.assertEqual(caught.exception.code, "usage")


if __name__ == "__main__":
    unittest.main()
