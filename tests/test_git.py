import hashlib
import json
import os
import subprocess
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
                                   LANGUAGE="C"))

    def test_child_sees_no_prompt_and_c_locale(self):
        with mock.patch.dict(os.environ, dict(LANG="es_ES.UTF-8", LANGUAGE="es")):
            out = git.run("zz", config=['alias.zz=!echo "$GIT_TERMINAL_PROMPT $LC_ALL $LANGUAGE"'], cwd=self.repo)
        self.assertEqual(out.stdout, "0 C C\n")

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


if __name__ == "__main__":
    unittest.main()
