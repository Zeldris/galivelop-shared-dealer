import errno
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from gvsd.errors import GvsdError
from gvsd.lock import WindowsBackend, default_backend, file_lock

ROOT = Path(__file__).resolve().parent.parent
HOLDER = """
import sys
from gvsd.lock import file_lock
with file_lock(sys.argv[1]):
    print("held", flush=True)
    sys.stdin.readline()
"""


class FakeMsvcrt:
    LK_NBLCK, LK_UNLCK = 2, 0

    def __init__(self, busy=0, error=errno.EACCES):
        self.busy, self.error, self.calls = busy, error, []

    def locking(self, fd, mode, size):
        self.calls.append((mode, size))
        if mode == self.LK_NBLCK and self.busy:
            self.busy -= 1
            raise OSError(self.error, "no")


class LockTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "clones" / "x.lock"

    def holder(self):
        process = subprocess.Popen([sys.executable, "-B", "-c", HOLDER, str(self.path)], cwd=ROOT, text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        # En orden inverso: primero se mata (si sigue vivo) y después se recogen sus tuberías.
        self.addCleanup(process.communicate)
        self.addCleanup(process.kill)
        self.assertEqual(process.stdout.readline(), "held\n")
        return process

    def test_creates_parent_and_keeps_the_file(self):
        with file_lock(self.path):
            self.assertTrue(self.path.exists())
        self.assertTrue(self.path.exists())

    def test_held_by_another_process_expires(self):
        self.holder()
        with self.assertRaisesRegex(GvsdError, "another gvsd holds") as caught:
            with file_lock(self.path, timeout=0.2):
                self.fail("took a held lock")
        self.assertEqual(caught.exception.code, "locked")

    def test_waits_until_the_other_process_releases(self):
        process = self.holder()

        def release():
            process.stdin.write("\n")
            process.stdin.flush()

        timer = threading.Timer(0.2, release)
        timer.start()
        self.addCleanup(timer.join)
        with file_lock(self.path, timeout=20):
            self.assertEqual(process.wait(timeout=10), 0)

    def test_dead_holder_releases(self):
        process = self.holder()
        process.kill()
        process.wait()
        with file_lock(self.path, timeout=1):
            pass

    def test_same_process_is_exclusive(self):
        with file_lock(self.path):
            with self.assertRaisesRegex(GvsdError, "another gvsd holds"):
                with file_lock(self.path, timeout=0):
                    pass

    def test_released_after_an_exception(self):
        with self.assertRaisesRegex(KeyError, "boom"):
            with file_lock(self.path):
                raise KeyError("boom")
        with file_lock(self.path, timeout=0):
            pass

    def test_unopenable_file(self):
        self.path.mkdir(parents=True)
        with self.assertRaisesRegex(GvsdError, "cannot open"):
            with file_lock(self.path):
                pass

    def test_windows_backend_retries_and_releases(self):
        fake = FakeMsvcrt(busy=2)
        with file_lock(self.path, backend=WindowsBackend(fake), sleep=lambda seconds: None):
            pass
        self.assertEqual(fake.calls, [(2, 1)] * 3 + [(0, 1)])

    def test_wait_expiry_with_a_fake_clock(self):
        now = [0.0]

        def sleep(seconds):
            now[0] += seconds

        with self.assertRaisesRegex(GvsdError, "waited 30.0 s"):
            with file_lock(self.path, backend=WindowsBackend(FakeMsvcrt(busy=10**6)), interval=1,
                           clock=lambda: now[0], sleep=sleep):
                pass
        self.assertEqual(now[0], 30.0)

    def test_other_os_error_does_not_wait(self):
        fake = FakeMsvcrt(busy=1, error=errno.ENOLCK)
        with self.assertRaisesRegex(GvsdError, "cannot lock"):
            with file_lock(self.path, backend=WindowsBackend(fake), sleep=lambda seconds: self.fail("waited")):
                pass

    @unittest.skipIf(sys.platform == "win32", "POSIX")
    def test_default_backend(self):
        self.assertEqual(type(default_backend("linux")).__name__, "PosixBackend")


if __name__ == "__main__":
    unittest.main()
