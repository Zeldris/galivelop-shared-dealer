import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import gvsd
import importlib.util

ROOT = Path(__file__).resolve().parent.parent


def _load_tool(name):
    spec = importlib.util.spec_from_file_location(f"tool_{name}", ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TABLE = (("0.1.0", "0.1.0", "v0.1.0"), ("0.1.0a2", "0.1.0-alpha.2", "v0.1.0-a2"),
         ("1.2.3b4", "1.2.3-beta.4", "v1.2.3-b4"), ("2.0.0rc1", "2.0.0-rc.1", "v2.0.0-rc1"))


def make_root(gvsd_version, cargo_version):
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "gvsd").mkdir()
    (root / "app").mkdir()
    (root / "gvsd" / "__init__.py").write_text(f'__version__ = "{gvsd_version}"\n')
    (root / "app" / "Cargo.toml").write_text(f'[workspace]\n[workspace.package]\nversion = "{cargo_version}"\n[x]\nversion = "9"\n')
    return tmp, root


class ReleaseVersionTest(unittest.TestCase):
    def setUp(self):
        self.v = _load_tool("version")

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.v.main(list(args))
        return code, out.getvalue().strip(), err.getvalue()

    def test_repo_matches(self):
        code, out, err = self.run_main()
        self.assertEqual((code, out, err), (0, gvsd.__version__, ""))

    def test_mapping_both_ways(self):
        for pep, semver, tag in TABLE:
            with self.subTest(pep=pep):
                self.assertEqual(self.v.to_semver(pep), semver)
                self.assertEqual(self.v.to_tag(pep), tag)
                self.assertEqual(self.v.canonical(semver, "semver"), self.v.canonical(pep, "pep"))
                self.assertEqual(self.v.canonical(tag, "tag"), self.v.canonical(pep, "pep"))

    def test_tag_and_prerelease(self):
        tmp, root = make_root("0.1.0a2", "0.1.0-alpha.2")
        with tmp:
            self.assertEqual(self.run_main("--root", str(root), "--tag", "v0.1.0-a2")[:2], (0, "0.1.0a2"))
            self.assertEqual(self.run_main("--root", str(root), "--prerelease")[:2], (0, "true"))
            code, _, err = self.run_main("--root", str(root), "--tag", "v0.1.0-a3")
            self.assertEqual(code, 1)
            self.assertIn("tag 'v0.1.0-a3' does not match", err)
        tmp, root = make_root("0.2.0", "0.2.0")
        with tmp:
            self.assertEqual(self.run_main("--root", str(root), "--prerelease")[:2], (0, "false"))

    def test_mismatch_names_both(self):
        tmp, root = make_root("0.1.0a2", "0.1.0-alpha.1")
        with tmp:
            code, _, err = self.run_main("--root", str(root))
        self.assertEqual(code, 1)
        self.assertIn("'0.1.0a2'", err)
        self.assertIn("'0.1.0-alpha.1'", err)

    def test_packager_version_is_checked(self):
        self.assertEqual(self.v.read_packager(ROOT), self.v.read_cargo(ROOT))
        tmp, root = make_root("0.1.0a2", "0.1.0-alpha.2")
        with tmp:
            crate = root / "app" / "crates" / "gvsd-app"
            crate.mkdir(parents=True)
            (crate / "Cargo.toml").write_text('[package]\nversion.workspace = true\n'
                                              '[package.metadata.packager]\nversion = "0.1.0-alpha.1"\n')
            code, _, err = self.run_main("--root", str(root))
            self.assertEqual(code, 1)
            self.assertIn("packager '0.1.0-alpha.1' vs app/Cargo.toml '0.1.0-alpha.2'", err)
            (crate / "Cargo.toml").write_text('[package]\nversion.workspace = true\n')
            code, _, err = self.run_main("--root", str(root))
            self.assertEqual(code, 1)
            self.assertIn("no [package.metadata.packager] version", err)

    def test_bad_formats(self):
        for gv, cargo, text in (("0.1", "0.1.0", "unrecognised pep version '0.1'"),
                                ("0.1.0", "0.1.0a1", "unrecognised semver version '0.1.0a1'")):
            tmp, root = make_root(gv, cargo)
            with tmp:
                code, _, err = self.run_main("--root", str(root))
            self.assertEqual(code, 1)
            self.assertIn(text, err)
        tmp, root = make_root("0.1.0", "0.1.0")
        with tmp:
            self.assertIn("unrecognised tag version 'v0.1.0-alpha1'",
                          self.run_main("--root", str(root), "--tag", "v0.1.0-alpha1")[2])
