import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "publish-release.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"


class PublishRelease(unittest.TestCase):
    """The script with a fake `gh` that only records its arguments."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in ("bin", "tools", "docs/releases", "packages"):
            (self.root / folder).mkdir(parents=True)
        gh = self.root / "bin" / "gh"
        gh.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > gh-args\n', encoding="utf-8")
        gh.chmod(0o755)
        (self.root / "tools" / "version.py").write_text(
            "import sys\nprint('true' if '-a' in sys.argv[2] else 'false')\n", encoding="utf-8")
        (self.root / "packages" / "app.deb").write_bytes(b"deb")
        (self.root / "packages" / "app-setup.exe").write_bytes(b"exe")

    def publish(self, tag):
        env = dict(os.environ, LC_ALL="C", PATH=f"{self.root / 'bin'}{os.pathsep}{os.environ['PATH']}")
        return subprocess.run(["bash", str(SCRIPT), tag, "packages"], cwd=self.root, env=env,
                              capture_output=True, text=True)

    def notes(self, tag):
        (self.root / "docs" / "releases" / f"{tag}.md").write_text("notes\n", encoding="utf-8")

    def gh_args(self):
        return (self.root / "gh-args").read_text(encoding="utf-8").splitlines()

    def test_publishes_the_packages_with_their_sums_and_the_notes(self):
        self.notes("v0.2.0")
        run = self.publish("v0.2.0")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.gh_args(), [
            "release", "create", "v0.2.0", "packages/SHA256SUMS", "packages/app-setup.exe", "packages/app.deb",
            "--title", "v0.2.0", "--notes-file", "docs/releases/v0.2.0.md"])
        sums = (self.root / "packages" / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        self.assertEqual(sums, [f"{hashlib.sha256(b'exe').hexdigest()}  app-setup.exe",
                                f"{hashlib.sha256(b'deb').hexdigest()}  app.deb"])

    def test_marks_a_prerelease(self):
        self.notes("v0.2.0-a1")
        run = self.publish("v0.2.0-a1")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.gh_args()[-1], "--prerelease")

    def test_without_notes_publishes_nothing(self):
        run = self.publish("v0.2.0")
        self.assertEqual(run.returncode, 1)
        self.assertIn("missing docs/releases/v0.2.0.md", run.stderr)
        self.assertFalse((self.root / "gh-args").exists())


class ReleaseWorkflow(unittest.TestCase):
    def test_publishes_with_the_script_and_asks_for_the_notes_before_building(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('bash tools/publish-release.sh "$GITHUB_REF_NAME" packages', text)
        self.assertLess(text.index('test -f "docs/releases/$GITHUB_REF_NAME.md"'), text.index("cargo build"))


if __name__ == "__main__":
    unittest.main()
