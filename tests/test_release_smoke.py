import unittest
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "release.yml"


class SmokeTestRunsOutsideTheCheckout(unittest.TestCase):
    """`python -m` puts the cwd first in sys.path: from the repo root it imports the checkout's gvsd/."""

    def test_linux_smoke_changes_folder_before_the_version_call(self):
        calls = [line.strip() for line in WORKFLOW.read_text(encoding="utf-8").splitlines()
                 if "python3 -m gvsd" in line]
        self.assertTrue(calls, "no python3 -m gvsd call in release.yml")
        for call in calls:
            self.assertTrue(call.startswith('(cd "$work" && '), f"runs from the checkout: {call}")

    def test_windows_smoke_changes_folder_before_the_version_call(self):
        lines = [line.strip() for line in WORKFLOW.read_text(encoding="utf-8").splitlines()]
        call = lines.index("python -m gvsd --version")
        self.assertEqual(lines[call - 1], "Push-Location $env:RUNNER_TEMP", "runs from the checkout")


if __name__ == "__main__":
    unittest.main()
