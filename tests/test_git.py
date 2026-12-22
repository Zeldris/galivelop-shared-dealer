import hashlib
import json
import os
import signal
import subprocess
import sys
import textwrap
import threading
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gvsd import git
from gvsd.errors import GvsdError
from tests import FOREGROUND_MAINTENANCE


class GitTestCase(unittest.TestCase):
    """HOME y configuración de git propias, sin lo que exporte un gancho que esté corriendo los tests."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "EMAIL"}
        clean.update(HOME=str(self.root), XDG_CONFIG_HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1")
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.root / ".gitconfig").write_text(FOREGROUND_MAINTENANCE)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git.run("init", "-q", cwd=self.repo)


class CancelTest(GitTestCase):
    def in_a_thread(self, cancel, popen):
        """`git.run` en un hilo con `cancel_with(cancel)` y este `Popen`: el error que dio."""
        caught = []

        def work():
            git.cancel_with(cancel)
            try:
                git.run("hang", cwd=self.repo, timeout=30, config=("alias.hang=!sleep 60",))
            except GvsdError as exc:
                caught.append(exc)
        with mock.patch("gvsd.git.subprocess.Popen", popen):
            thread = threading.Thread(target=work)
            thread.start()
            thread.join(10)
            self.assertFalse(thread.is_alive())
        self.assertEqual([exc.timed_out for exc in caught], [False])
        return caught[0].message

    def test_a_git_that_was_starting_when_cancelled_is_killed(self):
        cancel, started, real = threading.Event(), [], subprocess.Popen

        def popen(*args, **options):
            started.append(real(*args, **options))
            cancel.set()  # la carrera: el aviso llega con el git ya lanzado y sin nadie esperándolo
            return started[-1]
        self.assertIn("cancelled", self.in_a_thread(cancel, popen))
        self.assertEqual([process.returncode for process in started], [-signal.SIGKILL])

    def test_no_git_starts_once_cancelled(self):
        cancel, popen = threading.Event(), mock.Mock()
        cancel.set()
        self.assertIn("cancelled", self.in_a_thread(cancel, popen))
        popen.assert_not_called()


class RunTest(GitTestCase):
    def test_output(self):
        result = git.run("rev-parse", "--show-toplevel", cwd=self.repo)
        self.assertEqual((result.returncode, Path(result.stdout.strip())), (0, self.repo))

    def test_inherited_hook_variables_do_not_redirect(self):
        other = self.root / "other"
        other.mkdir()
        git.run("init", "-q", cwd=other)
        hook = dict(GIT_DIR=str(other / ".git"), GIT_WORK_TREE=str(other),
                    GIT_INDEX_FILE=str(other / ".git" / "index"))
        with mock.patch.dict(os.environ, hook):
            (self.repo / "file").write_text("x")
            git.run("add", "file", cwd=self.repo)
            top = git.run("rev-parse", "--show-toplevel", cwd=self.repo).stdout.strip()
        self.assertEqual(Path(top), self.repo)
        self.assertEqual(git.run("ls-files", cwd=self.repo).stdout, "file\n")
        self.assertEqual(git.run("ls-files", cwd=other).stdout, "")

    def test_environment(self):
        env = git.environment(dict(GIT_DIR="a", GIT_COMMON_DIR="b", GIT_OBJECT_DIRECTORY="c", PATH="p",
                                   GIT_CONFIG_COUNT="0", GIT_TERMINAL_PROMPT="1", LC_ALL="es_ES.UTF-8"))
        self.assertEqual(env, dict(PATH="p", GIT_CONFIG_COUNT="0", GIT_TERMINAL_PROMPT="0", LC_ALL="C",
                                   LANGUAGE="C", GIT_NO_REPLACE_OBJECTS="1"))

    def test_child_sees_no_prompt_and_c_locale(self):
        with mock.patch.dict(os.environ, dict(LANG="es_ES.UTF-8", LANGUAGE="es")):
            out = git.run("zz", config=['alias.zz=!echo "$GIT_TERMINAL_PROMPT $LC_ALL $LANGUAGE"'], cwd=self.repo)
        self.assertEqual(out.stdout, "0 C C\n")

    def test_a_variable_is_kept_out_of_one_call(self):
        options = dict(config=['alias.zz=!echo "[$GVSD_TEST]"'], cwd=self.repo)
        with mock.patch.dict(os.environ, dict(GVSD_TEST="x")):
            self.assertEqual(git.run("zz", without=("GVSD_TEST", "GVSD_NOT_SET"), **options).stdout, "[]\n")
            self.assertEqual(git.run("zz", **options).stdout, "[x]\n")

    def test_failure_carries_stderr_and_exit_code(self):
        with self.assertRaises(git.GitError) as caught:
            git.run("rev-parse", "--verify", "nothing", cwd=self.repo)
        error = caught.exception
        self.assertEqual((error.code, error.returncode, error.timed_out), ("git", 128, False))
        self.assertIn("fatal:", error.stderr)
        self.assertIn("fatal:", error.message)

    def test_check_false_returns_the_failure(self):
        self.assertEqual(git.run("config", "--get", "no.such", cwd=self.repo, check=False).returncode, 1)

    def test_timeout_kills_the_whole_group(self):
        start = time.monotonic()
        with self.assertRaisesRegex(git.GitError, "timed out") as caught:
            git.run("zz", config=["alias.zz=!sleep 30; true"], cwd=self.repo, timeout=0.5)
        self.assertLess(time.monotonic() - start, 4)
        self.assertEqual((caught.exception.timed_out, caught.exception.returncode), (True, None))

    def test_git_binary_missing(self):
        with mock.patch.object(git, "GIT", str(self.root / "no-git")):
            with self.assertRaisesRegex(git.GitError, "cannot run git"):
                git.run("version")

    def test_missing_folder(self):
        with self.assertRaisesRegex(git.GitError, "no such directory"):
            git.run("status", cwd=self.root / "gone")

    def test_stdin_is_closed(self):
        self.assertEqual(git.run("zz", config=["alias.zz=!cat"], cwd=self.repo, timeout=10).stdout, "")

    def test_windows_process_group(self):
        self.assertIn("creationflags", git._group_options("win32"))
        self.assertEqual(git._group_options("linux"), dict(start_new_session=True))
        process = mock.Mock(pid=42)
        with mock.patch.object(subprocess, "run") as taskkill:
            git._kill_group(process, "win32")
        self.assertEqual(taskkill.call_args.args[0], ["taskkill", "/T", "/F", "/PID", "42"])
        process.kill.assert_called_once()


def maintenance_children(trace):
    """Los `gc` y `maintenance` que lanzó algún git, según `GIT_TRACE2_EVENT`."""
    events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    return [event["argv"] for event in events
            if event["event"] == "child_start" and {"gc", "maintenance"} & set(event["argv"][:3])]


class CommitOptionsTest(GitTestCase):
    def commit(self):
        options = git.commit_options(self.repo, self.root / "home" / "no-hooks")
        (self.repo / "file").write_text("x")
        git.run("add", "file", cwd=self.repo)
        git.run("commit", "-q", "-m", "m", cwd=self.repo, config=options)
        return git.run("log", "-1", "--format=%an <%ae>|%cn <%ce>", cwd=self.repo).stdout.strip()

    def test_fallback_identity(self):
        self.assertEqual(self.commit(), "gvsd <gvsd@invalid>|gvsd <gvsd@invalid>")

    def test_configured_identity(self):
        git.run("config", "user.name", "Ana", cwd=self.repo)
        git.run("config", "user.email", "ana@example.com", cwd=self.repo)
        self.assertEqual(self.commit(), "Ana <ana@example.com>|Ana <ana@example.com>")

    def test_half_identity_keeps_what_is_configured(self):
        git.run("config", "user.name", "Ana", cwd=self.repo)
        self.assertTrue(self.commit().startswith("Ana <gvsd@invalid>"))

    def test_no_maintenance_is_left_running_after_the_commit(self):
        trace = self.root / "trace"
        with mock.patch.dict(os.environ, GIT_TRACE2_EVENT=str(trace)):
            self.commit()
        self.assertEqual(maintenance_children(trace), [])

    def test_hooks_and_signing_do_not_stop_the_commit(self):
        hooks = self.root / "hooks"
        hooks.mkdir()
        hook = hooks / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        git.run("config", "core.hooksPath", str(hooks), cwd=self.repo)
        git.run("config", "commit.gpgsign", "true", cwd=self.repo)
        git.run("config", "gpg.program", str(self.root / "no-gpg"), cwd=self.repo)
        self.commit()

    def test_hooks_folder_must_be_empty(self):
        folder = self.root / "no-hooks"
        folder.mkdir()
        (folder / "pre-commit").write_text("")
        with self.assertRaisesRegex(GvsdError, "must be empty"):
            git.commit_options(self.repo, folder)


class BlobDigestsTest(GitTestCase):
    def commit_blobs(self, files):
        for name, data in files.items():
            (self.repo / name).write_bytes(data)
        git.run("add", "-A", cwd=self.repo)
        return {name: git.run("rev-parse", f":{name}", cwd=self.repo).stdout.strip() for name in files}

    def test_size_and_hash_of_the_raw_bytes_in_chunks_and_a_head(self):
        big = os.urandom(1 << 17) * 3 + b"\r\n"
        files = {"empty": b"", "bin": b"\xff\xfe\x00\r\n", "big": big}
        oids = self.commit_blobs(files)
        got = git.blob_digests([oids["big"], oids["empty"], oids["bin"], oids["bin"]], cwd=self.repo)
        self.assertEqual(set(got), set(oids.values()))
        for name, data in files.items():
            self.assertEqual((got[oids[name]].size, got[oids[name]].sha256, got[oids[name]].head),
                             (len(data), hashlib.sha256(data).hexdigest(), data[:1024]))

    def test_into_also_writes_the_exact_bytes_of_each_blob(self):
        files = {"crlf.txt": b"a\r\nb\n\x00", "big": bytes(range(256)) * 1024, "empty": b""}
        (self.repo / ".gitattributes").write_bytes(b"*.txt text eol=crlf\n")
        git.run("config", "core.autocrlf", "false", cwd=self.repo)
        oids = {}
        for name, data in files.items():
            (self.root / "raw").write_bytes(data)
            oids[name] = git.run("hash-object", "-w", "--no-filters", str(self.root / "raw"),
                                 cwd=self.repo).stdout.strip()
        into = self.root / "blobs"
        into.mkdir()
        got = git.blob_digests(list(oids.values()), cwd=self.repo, into=into)
        self.assertEqual(got, git.blob_digests(list(oids.values()), cwd=self.repo))
        self.assertEqual({path.name: path.read_bytes() for path in into.iterdir()},
                         {oids[name]: data for name, data in files.items()})

    def test_into_a_folder_that_cannot_be_written_is_a_git_error(self):
        oids = self.commit_blobs({"a.txt": b"x"})
        with self.assertRaises(git.GitError) as caught:
            git.blob_digests([oids["a.txt"]], cwd=self.repo, into=self.root / "missing")
        self.assertIn("cannot read the blobs", caught.exception.message)

    def test_a_bare_repo_given_by_name_where_git_does_not_take_one_it_finds(self):
        bare, raw = self.root / "bare.git", self.root / "raw"
        raw.write_bytes(b"x")
        git.run("init", "-q", "--bare", str(bare))
        oid = git.run("hash-object", "-w", str(raw), cwd=bare).stdout.strip()
        explicit = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.bareRepository", "GIT_CONFIG_VALUE_0": "explicit"}
        with mock.patch.dict(os.environ, explicit):
            for call in (lambda **options: git.run("cat-file", "-e", oid, cwd=bare, **options),
                         lambda **options: git.blob_digests([oid], cwd=bare, **options)):
                with self.assertRaises(git.GitError) as caught:
                    call()
                self.assertIn("safe.bareRepository", caught.exception.message)
                call(git_dir=bare)

    def test_filters_are_not_applied(self):
        (self.repo / ".gitattributes").write_bytes(b"*.txt text eol=crlf\n")
        git.run("config", "core.autocrlf", "true", cwd=self.repo)
        oids = self.commit_blobs({"t.txt": b"a\nb\n"})
        digest = git.blob_digests([oids["t.txt"]], cwd=self.repo)[oids["t.txt"]]
        self.assertEqual((digest.size, digest.sha256), (4, hashlib.sha256(b"a\nb\n").hexdigest()))

    def test_a_missing_object_is_a_git_error(self):
        with self.assertRaises(git.GitError) as caught:
            git.blob_digests(["0" * 40], cwd=self.repo)
        self.assertEqual(caught.exception.code, "git")
        self.assertIn("cannot read the blob", caught.exception.message)

    def test_no_objects_start_no_process_and_a_missing_folder_is_a_git_error(self):
        with mock.patch("subprocess.Popen", side_effect=AssertionError("started")):
            self.assertEqual(git.blob_digests([], cwd=self.repo), {})
        with self.assertRaises(git.GitError) as caught:
            git.blob_digests(["a" * 40], cwd=self.root / "nowhere")
        self.assertIn("no such directory", caught.exception.message)

    def test_the_timeout_kills_the_process(self):
        slow = self.root / "slow"
        slow.write_text("#!/bin/sh\nsleep 30\n")
        slow.chmod(0o755)
        with mock.patch.object(git, "GIT", str(slow)), self.assertRaises(git.GitError) as caught:
            git.blob_digests(["a" * 40], cwd=self.repo, timeout=0.5)
        self.assertEqual((caught.exception.timed_out, "timed out" in caught.exception.message), (True, True))

    def test_the_replace_refs_of_the_clone_do_not_change_the_blob(self):
        oids = self.commit_blobs({"a.txt": b"original", "b.txt": b"other bytes"})
        git.run("replace", "-f", oids["a.txt"], oids["b.txt"], cwd=self.repo)
        digest = git.blob_digests([oids["a.txt"]], cwd=self.repo)[oids["a.txt"]]
        self.assertEqual((digest.size, digest.sha256), (8, hashlib.sha256(b"original").hexdigest()))

    def test_run_can_return_the_bytes_of_a_name_that_is_not_utf8(self):
        name = os.path.join(os.fsencode(self.repo), b"n\xff")
        with open(name, "wb") as handle:
            handle.write(b"x")
        git.run("add", "-A", cwd=self.repo)
        raw = git.run("ls-tree", "-z", "--name-only", "-r", "--full-tree", "HEAD", cwd=self.repo, check=False,
                      text=False)
        self.assertIsInstance(raw.stdout, bytes)
        listed = git.run("ls-files", "-z", cwd=self.repo, text=False).stdout
        self.assertEqual(listed, b"n\xff\0")


@unittest.skipIf(sys.platform == "win32", "los scripts de git falsos y los grupos de procesos son de POSIX")
class BlobDigestsHostileTest(GitTestCase):
    """Un git falso (`GIT`) que muere a medias, escribe mucho por stderr o deja un nieto con una tubería abierta."""

    OID = "a" * 40
    ANSWER = "l = sys.stdin.readline()\nsys.stdout.buffer.write(l.strip().encode() + b' blob 1\\nx\\n')\n"
    ESCAPE = ("child = subprocess.Popen(['sleep', '6'], stdin=subprocess.DEVNULL, start_new_session=True%s)\n"
              "open(sys.argv[0] + '.pid', 'w').write(str(child.pid))\n")

    def fake(self, body):
        path = self.root / "fake-git"
        path.write_text("#!" + sys.executable + "\nimport os, subprocess, sys, time\n" + textwrap.dedent(body))
        path.chmod(0o755)
        self.addCleanup(self.reap_escaped, path)
        patcher = mock.patch.object(git, "GIT", str(path))
        patcher.start()
        self.addCleanup(patcher.stop)
        return path

    def reap_escaped(self, path):
        try:
            os.kill(int(Path(str(path) + ".pid").read_text()), signal.SIGKILL)
        except (OSError, ValueError):
            pass

    def digests(self, **options):
        started = time.monotonic()
        try:
            return git.blob_digests([self.OID], cwd=self.root, **options), time.monotonic() - started
        finally:
            self.elapsed = time.monotonic() - started

    def test_a_grandchild_holding_stderr_does_not_hold_back_a_complete_result(self):
        self.fake(self.ESCAPE % ", stdout=subprocess.DEVNULL" + self.ANSWER)
        with mock.patch.object(git, "_REAP_SECONDS", 0.5):
            got, elapsed = self.digests(timeout=2)
        self.assertEqual(got[self.OID].size, 1)
        self.assertLess(elapsed, 3)

    def test_a_grandchild_holding_stdout_ends_at_the_deadline_with_a_timeout(self):
        self.fake(self.ESCAPE % "" + "time.sleep(60)\n")
        with mock.patch.object(git, "_REAP_SECONDS", 0.5), self.assertRaises(git.GitError) as caught:
            self.digests(timeout=1)
        self.assertEqual((caught.exception.timed_out, "timed out" in caught.exception.message), (True, True))
        self.assertLess(self.elapsed, 3)

    def test_run_with_bytes_reports_the_timeout_when_a_grandchild_holds_the_pipes(self):
        self.fake(self.ESCAPE % "" + "time.sleep(60)\n")
        started = time.monotonic()
        with mock.patch.object(git, "_REAP_SECONDS", 0.5), self.assertRaises(git.GitError) as caught:
            git.run("x", cwd=self.root, timeout=1, text=False)
        self.assertTrue(caught.exception.timed_out)
        self.assertEqual((caught.exception.stdout, caught.exception.stderr), ("", ""))
        self.assertLess(time.monotonic() - started, 3)

    def test_git_dying_in_the_middle_of_a_blob_is_a_git_error(self):
        self.fake(f"sys.stdout.buffer.write(b'{self.OID} blob 100\\nxx')\nsys.stdout.flush()\nos._exit(3)\n")
        with self.assertRaises(git.GitError) as caught:
            self.digests()
        self.assertIn("ended early", caught.exception.message)
        self.assertFalse(caught.exception.timed_out)

    def test_a_big_stderr_does_not_block_and_is_kept_only_in_part(self):
        self.fake("sys.stderr.write('e' * 5000000)\nsys.stderr.flush()\n" + self.ANSWER)
        got, _ = self.digests()
        self.assertEqual(got[self.OID].size, 1)

    def test_an_error_in_the_reading_thread_reaches_the_caller_as_a_git_error(self):
        self.fake(self.ANSWER)
        with mock.patch.object(git, "_read_blobs", side_effect=RuntimeError("boom")), \
                self.assertRaises(git.GitError) as caught:
            self.digests()
        self.assertIn("boom", caught.exception.message)

    def test_ctrl_c_stops_the_wait_and_kills_git(self):
        path = self.fake("open(sys.argv[0] + '.pid', 'w').write(str(os.getpid()))\ntime.sleep(60)\n")
        timer = threading.Timer(0.5, lambda: os.kill(os.getpid(), signal.SIGINT))
        timer.start()
        self.addCleanup(timer.cancel)
        with self.assertRaises(KeyboardInterrupt):
            self.digests()
        self.assertLess(self.elapsed, 5)
        pid = int(Path(str(path) + ".pid").read_text())
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                break
            time.sleep(0.05)
        with self.assertRaises(OSError):
            os.kill(pid, 0)

    def test_the_interpreter_exits_cleanly_with_a_reading_thread_still_blocked(self):
        path = self.fake(self.ESCAPE % "" + "time.sleep(60)\n")
        code = ("from gvsd import git\n"
                f"git.GIT = {str(path)!r}\ngit._REAP_SECONDS = 0.5\n"
                "try:\n    git.blob_digests(['a' * 40], cwd='.', timeout=1)\n"
                "except git.GitError as exc:\n    print(exc.timed_out)\n")
        root = Path(__file__).resolve().parent.parent
        done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout.strip(), done.stderr), (0, "True", ""))


if __name__ == "__main__":
    unittest.main()
