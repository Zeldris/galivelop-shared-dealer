"""tools/cargo.sh: finding the gvade-build box."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# `list` prints the box first and then far more than a pipe holds, so a reader that stops at the match
# leaves it writing to a closed pipe.
FAKE_DISTROBOX = """#!/usr/bin/env bash
if [ "$1" = list ]; then
    echo "1 | gvade-build | Up"
    for ((i = 0; i < 5000; i++)); do echo "$i | some-other-box-with-a-long-name | Exited"; done
else
    echo "entered: $*"
fi
"""


@unittest.skipIf(sys.platform == "win32", "bash script for Linux and macOS")
class CargoWrapperTest(unittest.TestCase):
    def test_a_long_box_list_still_finds_the_box(self):
        with tempfile.TemporaryDirectory() as tmp:
            # A PATH without cargo nor cc, so the wrapper has to go to the box.
            for tool in ("bash", "dirname", "grep"):
                os.symlink(shutil.which(tool), Path(tmp, tool))
            fake = Path(tmp, "distrobox")
            fake.write_text(FAKE_DISTROBOX, encoding="utf-8")
            fake.chmod(0o755)
            done = subprocess.run(
                [str(Path(tmp, "bash")), str(ROOT / "tools" / "cargo.sh"), "--version"],
                env={"PATH": tmp, "HOME": tmp},
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("entered: enter gvade-build", done.stdout)


if __name__ == "__main__":
    unittest.main()
