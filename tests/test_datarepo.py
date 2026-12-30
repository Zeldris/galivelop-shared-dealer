import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from gvsd import core, datarepo, git, ids, schemas
from gvsd.datarepo import DataRepo, Write
from gvsd.errors import GvsdError, Refused
from tests import FOREGROUND_MAINTENANCE
from tests.test_git import maintenance_children

ROOT = Path(__file__).resolve().parent.parent
AT = "2026-12-05T15:32:07.123Z"


def event(title="t", **extra):
    doc = {"kind": "gvsd.event/1", "id": ids.new_ulid(), "message": ids.new_ulid(), "event": "created", "at": AT,
           "repo": "zeldris/grun", "actor": {"kind": "agent", "via": "claude"},
           "data": {"channel": "notice", "to": "zeldris/gart", "title": title}}
    doc.update(extra)
    return doc


def repo_doc(repo="zeldris/grun", short="grun"):
    return {"kind": "gvsd.repo/1", "repo": repo, "short": short, "added": AT, "subscriptions": []}


def path_of(doc):
    return datarepo.event_path(doc["message"], doc["id"], doc["event"])


def adds(doc):
    return lambda snapshot: Write({path_of(doc): doc}, "evento")


def registers(repo, short):
    def op(snapshot):
        if any(other["short"] == short for other in snapshot.repos.values()):
            raise Refused("short_taken", f"{short} is taken")
        return Write({datarepo.repo_path(repo): repo_doc(repo, short)}, f"alta {short}")
    return op


def no_query(url, headers, timeout):
    raise AssertionError(f"unexpected privacy query: {url}")


class DataRepoTestCase(unittest.TestCase):
    """Remoto `--bare` y HOME temporales, sin la configuración de git de la máquina."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GVSD_")) and k != "EMAIL"}
        clean.update(HOME=str(self.root), XDG_CONFIG_HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1")
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.root / ".gitconfig").write_text(FOREGROUND_MAINTENANCE)
        self.remote = self.bare("data.git")
        self.sleeps = []

    def bare(self, name, branch="main"):
        path = self.root / name
        git.run("init", "-q", "--bare", str(path))
        git.run("symbolic-ref", "HEAD", f"refs/heads/{branch}", cwd=path)
        return str(path)

    def open(self, home="a", remote=None, **options):
        options.setdefault("query", no_query)
        options.setdefault("sleep", self.sleeps.append)
        return DataRepo.open(remote or self.remote, env={"GVSD_HOME": str(self.root / home)}, cwd=self.root,
                             **options)

    def ready(self, home="a"):
        repo = self.open(home)
        repo.init()
        return repo

    def seed(self, files, remote=None, branch="main", mark=True, links=()):
        """Un commit hecho a mano en el remoto, como lo dejaría alguien que no es gvsd."""
        remote = remote or self.remote
        work = Path(tempfile.mkdtemp(dir=self.root))
        git.run("init", "-q", cwd=work)
        git.run("symbolic-ref", "HEAD", f"refs/heads/{branch}", cwd=work)
        if git.run("ls-remote", remote, f"refs/heads/{branch}").stdout:
            git.run("pull", "-q", remote, branch, cwd=work)
        if mark:
            files = {datarepo.MARK: {"kind": "gvsd.data/1", "created": AT}, **files}
        for name, content in files.items():
            target = os.path.join(os.fsencode(work), os.fsencode(name))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if not isinstance(content, (str, bytes)):
                content = json.dumps(content)
            with open(target, "wb") as stream:
                stream.write(content.encode() if isinstance(content, str) else content)
        for name, destination in links:
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(destination, work / name)
        git.run("add", "-A", "-f", cwd=work)
        who = ["user.name=t", "user.email=t@invalid"]  # gw-allow-private
        git.run("commit", "-q", "-m", "seed", cwd=work, config=who)
        git.run("push", "-q", remote, f"HEAD:refs/heads/{branch}", cwd=work)

    def remote_files(self, branch="main"):
        return git.run("ls-tree", "-r", "--name-only", branch, cwd=self.remote).stdout.split()

    def remote_head(self, branch="main"):
        return git.run("rev-parse", branch, cwd=self.remote).stdout.strip()

    def assert_clone_equals_remote(self, repo, branch="main"):
        at = ["rev-parse", "HEAD"]
        self.assertEqual(git.run(*at, cwd=repo.clone).stdout.strip(), self.remote_head(branch))
        self.assertEqual(git.run("status", "--porcelain", "--ignored", cwd=repo.clone).stdout, "")

    def fails(self, code, call, *args, **kwargs):
        with self.assertRaises(GvsdError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, caught.exception.message)
        return caught.exception.message

    def unplug(self):
        os.rename(self.remote, self.remote + ".off")

    def plug(self):
        os.rename(self.remote + ".off", self.remote)


class InitAndMarkTest(DataRepoTestCase):
    def test_init_on_empty_remote_creates_mark_on_main(self):
        self.remote = self.bare("master.git", branch="master")
        repo = self.open()
        result = repo.init()
        self.assertEqual((result.created, result.private, result.branch, result.clone), (True, None, "main", repo.clone))
        self.assertEqual(self.remote_files(), ["README.md", "gvsd-data.json"])
        mark = json.loads(git.run("show", "main:gvsd-data.json", cwd=self.remote).stdout)
        self.assertEqual(schemas.validate(mark), [])
        self.assertEqual(self.open("b").read().problems, [])
        self.assertFalse(self.open().init().created)
        self.assert_clone_equals_remote(repo)

    def test_init_accepts_what_gh_leaves_even_with_an_ignoring_gitignore(self):
        self.seed({"README.md": "x", ".gitignore": "*\n"}, mark=False)
        self.assertTrue(self.open().init().created)
        self.assertEqual(self.remote_files(), [".gitignore", "README.md", "gvsd-data.json"])
        repo = self.open()
        doc = event()
        repo.write(adds(doc))
        self.assertEqual(repo.read().events, [doc])

    def test_other_files_without_mark(self):
        self.seed({"src/main.py": "x"}, mark=False)
        head = self.remote_head()
        self.assertIn("src/main.py", self.fails("not_a_data_repo", self.open().init))
        self.fails("not_a_data_repo", self.open().read)
        self.fails("not_a_data_repo", self.open().write, adds(event()))
        self.assertEqual(self.remote_head(), head)

    def test_empty_remote_without_init(self):
        self.fails("not_a_data_repo", self.open().read)
        self.fails("not_a_data_repo", self.open().write, adds(event()))

    def test_unknown_mark_version_is_never_overwritten(self):
        self.seed({datarepo.MARK: {"kind": "gvsd.data/2", "created": AT}}, mark=False)
        head = self.remote_head()
        for call in (self.open().init, self.open().read):
            self.assertIn("gvsd-data.json", self.fails("not_a_data_repo", call))
        self.assertEqual(self.remote_head(), head)

    def test_concurrent_init_creates_one_mark(self):
        first = self.open("a")
        real = first._store

        def raced(files):
            first._store = real
            self.open("b").init()
            real(files)

        first._store = raced
        self.assertFalse(first.init().created)
        self.assertEqual(git.run("rev-list", "--count", "main", cwd=self.remote).stdout.strip(), "1")


class BranchTest(DataRepoTestCase):
    def test_default_branch_with_another_name(self):
        self.remote = self.bare("trunk.git", branch="trunk")
        self.seed({}, branch="trunk")
        repo = self.open()
        repo.write(adds(event()))
        self.assertEqual(len(self.remote_files("trunk")), 2)
        self.assertEqual(repo.read().head, self.remote_head("trunk"))
        self.assertEqual(git.run("branch", "--list", cwd=self.remote).stdout.split()[-1], "trunk")

    def test_head_pointing_nowhere_uses_the_only_branch(self):
        self.remote = self.bare("odd.git", branch="gone")
        self.seed({}, branch="data")
        self.assertEqual(self.open().read().head, self.remote_head("data"))

    def test_several_branches_and_no_head(self):
        self.remote = self.bare("odd.git", branch="gone")
        self.seed({}, branch="one")
        self.seed({}, branch="two")
        self.assertIn("no default branch", self.fails("git", self.open().read))

    def test_remote_emptied(self):
        repo = self.ready()
        shutil.rmtree(self.remote)
        self.bare("data.git")
        self.fails("not_a_data_repo", repo.read)
        self.assertTrue(repo.init().created)


class WriteTest(DataRepoTestCase):
    def test_write_and_read(self):
        repo = self.ready()
        doc = event("título ñ")
        result = repo.write(adds(doc))
        self.assertEqual((result.commit, result.paths, result.attempts), (self.remote_head(), (path_of(doc),), 1))
        snapshot = self.open("b").read()
        self.assertEqual((snapshot.events, snapshot.problems, snapshot.stale), ([doc], [], False))
        self.assertEqual(snapshot.head, result.commit)
        self.assertIn(doc["message"], core.compute(snapshot.events).messages)
        self.assertRegex(snapshot.synced, r"^\d{4}-.*Z$")
        self.assert_clone_equals_remote(repo)
        author = git.run("log", "-1", "--format=%an %s", cwd=self.remote).stdout.strip()
        self.assertEqual(author, "gvsd evento")

    def test_replacing_a_repo_and_writing_it_unchanged(self):
        repo = self.ready()
        repo.write(registers("zeldris/grun", "grun"))
        changed = repo_doc(short="otro")
        op = lambda s: Write({datarepo.repo_path("zeldris/grun"): changed}, "cambio")
        first = repo.write(op)
        again = repo.write(op)
        self.assertEqual((again.commit, again.paths), (first.commit, ()))
        self.assertEqual(repo.read().repos, {"zeldris/grun": changed})

    def test_hooks_signing_and_autocrlf_of_the_machine_do_not_apply(self):
        hooks = self.root / "hooks"
        hooks.mkdir()
        for name in ("pre-commit", "pre-push", "post-checkout"):
            (hooks / name).write_text("#!/bin/sh\nexit 1\n")
            (hooks / name).chmod(0o755)
        (self.root / ".gitconfig").write_text(
            FOREGROUND_MAINTENANCE +
            f"[core]\n hooksPath = {hooks}\n autocrlf = true\n[commit]\n gpgsign = true\n[gpg]\n program = false\n")
        repo = self.ready()
        doc = event()
        repo.write(adds(doc))
        self.assertNotIn("\r", (repo.clone / path_of(doc)).read_bytes().decode())

    def test_bad_writes(self):
        repo = self.ready()
        old = event()
        repo.write(adds(old))
        repo.write(registers("a__b/c", "x"))
        head = self.remote_head()
        doc = event()
        good = path_of(doc)
        long_repo = "o/" + "n" * 300
        not_allowed = "not a path an operation may write"
        mismatch = "does not match its document"
        cases = {
            "rewrite": ({path_of(old): old}, "never rewritten"),
            "invalid": ({good: dict(doc, extra=1)}, "not a valid gvsd.event/1"),
            "wrong path": ({path_of(event()): doc}, mismatch),
            "wrong kind": ({good: repo_doc()}, "not a valid gvsd.event/1"),
            "mark": ({datarepo.MARK: {"kind": "gvsd.data/1", "created": AT}}, not_allowed),
            "readme": ({"README.md": "x"}, not_allowed),
            "traversal": ({"../escape.json": doc}, not_allowed),
            "inner traversal": ({"repos/../../escape.json": repo_doc()}, not_allowed),
            "absolute": ({str(self.root / "escape.json"): doc}, not_allowed),
            "git dir": ({".git/config": doc}, not_allowed),
            "backslash": ({good.replace("/", "\\"): doc}, not_allowed),
            "newline": ({good + "\n": doc}, not_allowed),
            "repo name": ({"repos/zeldris__other.json": repo_doc()}, mismatch),
            "repo newline": ({"repos/zeldris__grun.json": repo_doc("zeldris/grun\n")}, "does not match the expected format"),
            "device": ({"repos/con.x__y.json": repo_doc("con.x/y")}, "Windows cannot use"),
            "too long": ({f"repos/o__{'n' * 300}.json": repo_doc(long_repo)}, "Windows cannot use"),
            "same file, other repo": ({"repos/a__b__c.json": repo_doc("a/b__c")}, "already belongs to"),
            "surrogate": ({good: event("\ud800", id=doc["id"], message=doc["message"])}, "cannot be written as UTF-8"),
            "one bad among good": ({good: doc, "other.txt": doc}, not_allowed),
            "not a path": ({1: doc}, "not a path: 1"),
            "empty": ({}, "at least one file"),
        }
        for name, (files, reason) in cases.items():
            with self.subTest(name):
                self.assertIn(reason, self.fails("bad_write", repo.write, lambda s: Write(files, "m")))
        for name, result, reason in (("none", None, "must return a Write"),
                                     ("no message", Write({good: doc}, " "), "needs a commit message")):
            with self.subTest(name):
                self.assertIn(reason, self.fails("bad_write", repo.write, lambda s: result))
        self.assertEqual(self.remote_head(), head)
        self.assertFalse((self.root / "escape.json").exists())
        self.assert_clone_equals_remote(repo)

    def test_repos_differing_only_in_case_are_the_same_repo(self):
        self.assertEqual(datarepo.repo_path("Zeldris/GRun"), "repos/zeldris__grun.json")  # Q-28
        repo = self.ready()
        repo.write(registers("zeldris/grun", "grun"))
        head = self.remote_head()
        upper = {datarepo.repo_path("Zeldris/grun"): repo_doc("Zeldris/grun", "otro")}
        message = self.fails("bad_write", repo.write, lambda s: Write(upper, "m"))
        self.assertIn("not a valid gvsd.repo/1", message)
        self.assertIn("/repo: does not match", message)
        hand_made = {"repos/Zeldris__grun.json": repo_doc("zeldris/grun", "otro")}
        message = self.fails("bad_write", repo.write, lambda s: Write(hand_made, "m"))
        self.assertIn("does not match its document", message)
        self.assertEqual(self.remote_head(), head)

    def test_bad_commit_message_does_not_blame_a_file(self):
        repo = self.ready()
        doc = event()
        message = self.fails("bad_write", repo.write, lambda s: Write({path_of(doc): doc}, "\ud800"))
        self.assertIn("the commit message cannot be written", message)
        self.assertNotIn(path_of(doc), message)

    def test_written_names_are_valid_on_windows(self):
        repo = self.ready()
        repo.write(adds(event()))
        repo.write(registers("zeldris/g.run_x-1", "g"))
        for name in self.remote_files():
            self.assertNotRegex(name, r'[:*?"<>|\\]')

    def test_refused_and_other_errors_leave_the_clone_clean(self):
        repo = self.ready()
        head = self.remote_head()

        def dirty(error):
            def op(snapshot):
                (repo.clone / "junk").write_text("x")
                (repo.clone / "README.md").write_text("x")
                raise error
            return op

        with self.assertRaises(Refused) as caught:
            repo.write(dirty(Refused("nope", "no")))
        self.assertEqual(caught.exception.code, "nope")
        self.assert_clone_equals_remote(repo)
        with self.assertRaises(KeyboardInterrupt):
            repo.write(dirty(KeyboardInterrupt()))
        self.assert_clone_equals_remote(repo)
        self.assertEqual(self.remote_head(), head)

    def test_rejected_push_retries_with_the_new_state(self):
        repo, other = self.ready("a"), self.open("b")
        mine, theirs = event(), event()
        seen = []

        def op(snapshot):
            seen.append(len(snapshot.events))
            if len(seen) == 1:
                other.write(adds(theirs))
            return Write({path_of(mine): mine}, "mío")

        self.assertEqual(repo.write(op).attempts, 2)
        self.assertEqual(seen, [0, 1])
        self.assertEqual(len(repo.read().events), 2)
        self.assert_clone_equals_remote(repo)

    def test_two_registrations_with_the_same_short_name(self):
        repo, other = self.ready("a"), self.open("b")
        calls = []

        def op(snapshot):
            calls.append(1)
            if len(calls) == 1:
                other.write(registers("zeldris/b", "same"))
            return registers("zeldris/a", "same")(snapshot)

        with self.assertRaises(Refused):
            repo.write(op)
        self.assertEqual(list(repo.read().repos), ["zeldris/b"])
        self.assert_clone_equals_remote(repo)

    def test_attempts_exhausted(self):
        repo, other = self.ready("a"), self.open("b")

        def op(snapshot):
            other.write(adds(event()))
            return adds(event("perdido"))(snapshot)

        self.fails("push_rejected", repo.write, op, attempts=3)
        self.assertEqual(len(self.sleeps), 2)
        self.assertTrue(0.2 <= self.sleeps[0] <= 0.3 and 0.4 <= self.sleeps[1] <= 0.6, self.sleeps)
        self.assertEqual(len(repo.read().events), 3)
        self.assert_clone_equals_remote(repo)

    def test_other_push_failure_is_network_and_not_retried(self):
        repo = self.ready()
        head = self.remote_head()
        hook = Path(self.remote) / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho denied >&2\nexit 1\n")
        hook.chmod(0o755)
        calls = []

        def op(snapshot):
            calls.append(1)
            return adds(event())(snapshot)

        self.assertIn("denied", self.fails("network", repo.write, op))
        self.assertEqual((len(calls), self.sleeps), (1, []))
        self.assertEqual(self.remote_head(), head)
        self.assert_clone_equals_remote(repo)

    def test_push_accepted_but_connection_lost(self):
        repo = self.ready()
        real = git.run

        def run(*args, **kwargs):
            result = real(*args, **kwargs)
            if "push" in args:
                raise git.GitError("connection lost", timed_out=True)
            return result

        with mock.patch.object(git, "run", run):
            result = repo.write(adds(event()))
        self.assertEqual((result.commit, result.attempts), (self.remote_head(), 1))
        self.assert_clone_equals_remote(repo)

    def test_remote_lost_before_the_push(self):
        repo = self.ready()
        head = self.remote_head()

        def op(snapshot):
            self.unplug()
            return adds(event())(snapshot)

        self.fails("network", repo.write, op)
        self.plug()
        self.assertEqual(self.remote_head(), head)
        self.assert_clone_equals_remote(repo)

    def test_closing_two_clones_writing_at_once(self):
        self.ready("a")
        self.open("b").init()
        written, errors = [], []
        barrier = threading.Barrier(2)

        def writer(home):
            try:
                repo = self.open(home, sleep=time.sleep)
                barrier.wait()
                for number in range(5):
                    doc = event(f"{home}{number}")
                    repo.write(adds(doc), attempts=20)
                    written.append(path_of(doc))
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=writer, args=(home,)) for home in "ab"]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(120)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(written), [f for f in self.remote_files() if f.startswith("messages/")])
        self.assertEqual(git.run("rev-list", "--count", "--merges", "main", cwd=self.remote).stdout.strip(), "0")
        self.assertEqual(git.run("rev-list", "--count", "main", cwd=self.remote).stdout.strip(), "11")


class NetworkAndCloneTest(DataRepoTestCase):
    def test_without_network(self):
        repo, other = self.ready("a"), self.open("b")
        before = repo.read()
        other.write(adds(event()))
        self.unplug()
        stale = repo.read()
        self.assertEqual((stale.stale, stale.synced, stale.head, stale.events), (True, before.synced, before.head, []))
        self.assertFalse(repo.read(refresh=False).stale)
        self.fails("network", repo.write, adds(event()))
        self.assertFalse(repo.reachable())
        self.assertEqual(git.run("rev-parse", "HEAD", cwd=repo.clone).stdout.strip(), before.head)
        self.plug()
        self.assertTrue(repo.reachable())
        self.assertEqual(len(repo.read().events), 1)

    def intercept(self, repo, command, answer):
        original = repo._git

        def fake(*args, **kwargs):
            if args[0] == command:
                return answer(*args)
            return original(*args, **kwargs)
        return mock.patch.object(repo, "_git", fake)

    def test_failed_push_and_sync_says_the_remote_state_is_unknown(self):
        repo = self.ready()

        def down(*args):
            raise git.GitError("connection lost")
        original = repo._sync
        calls = []

        def sync(*args):
            calls.append(1)
            if len(calls) > 1:  # la primera, al empezar el intento, llega; la de después del push fallido, no
                raise datarepo._FetchFailed("connection lost")
            return original(*args)
        with self.intercept(repo, "push", down), mock.patch.object(repo, "_sync", sync):
            message = self.fails("network", repo.write, adds(event()))
        self.assertIn("unknown", message)
        self.assertNotIn("nothing written", message)

    def test_diff_failure_is_an_error_not_a_change(self):
        repo = self.ready()
        with self.intercept(repo, "diff", lambda *args: git.GitResult(128, "", "fatal: index broken")):
            message = self.fails("git", repo.write, adds(event()))
        self.assertIn("128", message)
        self.assertIn("index broken", message)
        self.assertEqual(self.remote_files(), ["README.md", "gvsd-data.json"])

    def test_os_errors_on_locks_and_sync_mark_become_git_errors(self):
        repo = self.ready()
        (repo.clone / ".git" / "index.lock").write_text("")
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("denied")):
            self.assertIn("stale lock", self.fails("git", repo.read, refresh=False))
        with mock.patch.object(Path, "write_text", side_effect=PermissionError("denied")):
            self.assertIn("denied", self.fails("git", repo._mark_synced))

    def test_a_lock_that_vanishes_before_its_removal_is_not_an_error(self):
        repo = self.ready()
        lock_file = repo.clone / ".git" / "index.lock"
        lock_file.write_text("")
        unlink = Path.unlink

        def vanished(path, missing_ok=False):
            if path == lock_file:
                os.remove(path)  # otro proceso lo borra entre el glob y el borrado
            return unlink(path, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", autospec=True, side_effect=vanished):
            self.assertEqual(repo.read(refresh=False).problems, [])
        self.assertFalse(lock_file.exists())

    def test_sync_mark_failing_after_the_push_only_warns(self):
        warnings = []
        self.ready()
        repo = self.open(warn=warnings.append)
        before = self.remote_head()
        original = Path.write_text

        def write_text(path, *args, **kwargs):
            # Disco lleno solo para la marca y solo cuando el commit ya está en el remoto.
            if path.name == datarepo._SYNCED and self.remote_head() != before:
                raise OSError(28, "No space left on device")
            return original(path, *args, **kwargs)
        doc = event()
        with mock.patch.object(Path, "write_text", write_text):
            result = repo.write(adds(doc))
        self.assertEqual((result.commit, result.paths), (self.remote_head(), (path_of(doc),)))
        self.assertNotEqual(result.commit, before)
        self.assertEqual(len(warnings), 1)
        self.assertIn("the write reached the data repo", warnings[0])
        self.assertIn("No space left", warnings[0])
        self.assertEqual(self.open("b").read().events, [doc])
        self.assert_clone_equals_remote(repo)

    def test_no_clone_and_nothing_to_read(self):
        self.ready("a")
        self.assertIn("no local clone", self.fails("network", self.open("b").read, refresh=False))
        self.unplug()
        repo = self.open("b")
        self.fails("network", repo.read)
        self.fails("network", repo.write, adds(event()))
        self.assertEqual([p.name for p in repo.clone.parent.glob("data-*") if p.is_dir()], [])

    def test_interrupted_clone(self):
        self.ready("a")
        repo = self.open("b")
        with mock.patch.object(DataRepo, "_sync", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                repo.read()
        self.assertFalse(repo.clone.exists())
        partial = repo.clone.with_name(repo.clone.name + ".partial")
        (partial / "junk").mkdir(parents=True)
        self.assertIsNotNone(repo.read().head)
        self.assertFalse(partial.exists())

    def test_broken_clone_inside_another_repo_never_touches_it(self):
        git.run("init", "-q", cwd=self.root)
        (self.root / "mine").write_text("keep")
        self.ready()
        repo = self.open()
        for broken in ("no .git", "bad .git"):
            with self.subTest(broken):
                shutil.rmtree(repo.clone / ".git")
                if broken == "bad .git":
                    (repo.clone / ".git").mkdir()
                self.assertIsNotNone(repo.read().head)
                self.assertEqual((self.root / "mine").read_text(), "keep")
                self.assert_clone_equals_remote(repo)

    def test_dirty_clone_with_stale_locks_and_unpushed_commit(self):
        repo = self.ready()
        (repo.clone / "README.md").write_text("changed")
        (repo.clone / "repos").mkdir()
        (repo.clone / "repos" / "a__b.json").write_text("{}")
        git.run("add", "-A", cwd=repo.clone)
        git.run("commit", "-q", "-m", "local", cwd=repo.clone,
                config=git.commit_options(repo.clone, self.root / "empty"))
        (repo.clone / "untracked").write_text("x")
        (repo.clone / ".git" / "index.lock").write_text("")
        (repo.clone / ".git" / "refs" / "heads" / "main.lock").write_text("")
        snapshot = repo.read(refresh=False)
        self.assertEqual((snapshot.repos, snapshot.problems), ({}, []))
        self.assert_clone_equals_remote(repo)


    def test_no_git_leaves_maintenance_running_in_the_background(self):
        # Seguiría vivo sin el candado, y la sesión siguiente le borraría sus `*.lock`.
        git.run("config", "receive.autogc", "false", cwd=self.remote)  # el del remoto no toca el clon
        a, b = self.ready("a"), self.ready("b")
        trace = self.root / "trace"
        with mock.patch.dict(os.environ, GIT_TRACE2_EVENT=str(trace)):
            b.write(adds(event()))
            a.read()
            a.write(adds(event()))
        self.assertEqual(maintenance_children(trace), [])


class FixtureTest(DataRepoTestCase):
    def test_no_git_of_a_fixture_outlives_the_test(self):
        # Un mantenimiento desacoplado seguiría escribiendo mientras se borra la carpeta temporal (ENOTEMPTY).
        work = self.root / "work"
        git.run("init", "-q", str(work))
        git.run("config", "user.name", "t", cwd=work)
        git.run("config", "user.email", "t@invalid", cwd=work)
        trace = self.root / "trace"
        with mock.patch.dict(os.environ, GIT_TRACE2_EVENT=str(trace)):
            git.run("commit", "-q", "--allow-empty", "-m", "m", cwd=work)
            git.run("push", "-q", self.remote, "HEAD:main", cwd=work)
        children = maintenance_children(trace)
        self.assertTrue(children)  # el del commit y el de receive-pack
        self.assertEqual([argv for argv in children if "--detach" in argv], [])


class ReadTest(DataRepoTestCase):
    def test_problems(self):
        good, moved = event(), event()
        bad_event = event(extra=1)
        folder = f"messages/{good['message']}"
        self.seed({
            path_of(good): good,
            path_of(bad_event): bad_event,
            f"{folder}/broken.json": "{",
            f"{folder}/latin.json": b'{"a": "\xf1"}',
            f"{folder}/deep.json": "[" * 100000,
            f"{folder}/list.json": [1],
            f"{folder}/{moved['id']}-created.json": moved,
            f"{folder}/notes.txt": "x",
            f"{folder}/a:b?.json": "{",
            b"messages/x/\xff.json": "{}",
            "messages/loose.json": {},
            "extra.md": "x",
            "repos/zeldris__grun.json": repo_doc(),
            "repos/zeldris__other.json": repo_doc(),
            "repos/zeldris__bad.json": dict(repo_doc(), short="No!"),
            "repos/zeldris__ev.json": good,
        })
        snapshot = self.open().read()
        self.assertEqual(sorted(e["id"] for e in snapshot.events), sorted([good["id"], bad_event["id"]]))
        self.assertEqual(list(snapshot.repos), ["zeldris/grun"])
        problems = dict(snapshot.problems)
        self.assertEqual(problems.pop("messages/x/�.json"), "unknown_file")
        self.assertEqual(problems, {
            f"{folder}/broken.json": "bad_json", f"{folder}/latin.json": "bad_json",
            f"{folder}/deep.json": "bad_json", f"{folder}/list.json": "misplaced",
            f"{folder}/{moved['id']}-created.json": "misplaced", f"{folder}/notes.txt": "unknown_file",
            f"{folder}/a:b?.json": "bad_json", "messages/loose.json": "unknown_file", "extra.md": "unknown_file",
            "repos/zeldris__other.json": "misplaced", "repos/zeldris__bad.json": "invalid",
            "repos/zeldris__ev.json": "invalid",
        })

    def test_members_are_read_and_written_like_the_rest(self):
        ana = {"kind": "gvsd.member/1", "email": "ana@example.org", "history": [
            {"at": AT, "by": "ana@example.org", "admin": True, "receives": [], "sends": []}]}
        where = "members/ana__at__example.org.json"
        repo = self.ready()
        self.assertEqual(repo.read().members, {})  # un Repo de datos de antes de la v0.4
        repo.write(lambda snapshot: datarepo.Write({where: ana}, "members add"))
        self.assertEqual(repo.read().members, {"ana@example.org": ana})
        changed = dict(ana, history=ana["history"] * 2)
        repo.write(lambda snapshot: datarepo.Write({where: changed}, "members set"))  # un Miembro sí se reescribe
        self.assertEqual(len(repo.read().members["ana@example.org"]["history"]), 2)
        self.assertIn("does not match its document", self.fails(
            "bad_write", repo.write, lambda snapshot: datarepo.Write({"members/otro.json": ana}, "x")))

    def test_settings_are_read_and_written_like_the_rest(self):
        where = "gvsd-settings.json"
        repo = self.ready()
        snapshot = repo.read()  # un Repo de datos sin el archivo
        self.assertEqual((snapshot.idle_days, snapshot.idle_default, snapshot.problems), (7, True, []))
        self.assertNotIn(where, self.remote_files())
        doc = {"kind": "gvsd.settings/1", "idle_days": 30}
        repo.write(lambda s: datarepo.Write({where: doc}, "settings"))
        snapshot = repo.read()
        self.assertEqual((snapshot.idle_days, snapshot.idle_default, snapshot.problems), (30, False, []))
        for bad in ({where: dict(doc, idle_days=True)}, {where: repo_doc()}):
            self.assertIn("not a valid gvsd.settings/1", self.fails(
                "bad_write", repo.write, lambda s: datarepo.Write(bad, "x")))
        self.assertIn("not a path", self.fails(
            "bad_write", repo.write, lambda s: datarepo.Write({"repos/gvsd-settings.yaml": doc}, "x")))

    def test_bad_settings_are_a_problem_and_can_be_rewritten(self):
        where = "gvsd-settings.json"
        self.seed({where: {"kind": "gvsd.settings/1", "idle_days": 366}, "repos/zeldris__grun.json": repo_doc()})
        repo = self.open()
        snapshot = repo.read()
        self.assertEqual((snapshot.idle_days, snapshot.idle_default), (7, True))
        self.assertEqual(snapshot.problems, [(where, "invalid")])
        self.assertEqual(list(snapshot.repos), ["zeldris/grun"])
        repo.write(lambda s: datarepo.Write({where: {"kind": "gvsd.settings/1", "idle_days": 2}}, "settings"))
        self.assertEqual((repo.read().idle_days, repo.read().problems), (2, []))

    def test_bad_member_files_are_problems(self):
        ana = {"kind": "gvsd.member/1", "email": "ana@example.org", "history": []}
        self.seed({"members/ana__at__example.org.json": ana, "members/otro.json": dict(ana, history=[{
            "at": AT, "by": "a@b.c", "admin": True, "receives": [], "sends": []}]), "members/x/y.json": ana})
        snapshot = self.open().read()
        self.assertEqual(snapshot.members, {})
        self.assertEqual(dict(snapshot.problems), {
            "members/ana__at__example.org.json": "invalid", "members/otro.json": "misplaced",
            "members/x/y.json": "unknown_file"})

    def test_member_with_an_instant_that_does_not_exist_is_invalid(self):
        # El esquema impone la forma `...SS.mmmZ` de `at` (lo que asumen `ops._last_at`/`_after`); un mes 13 la cumple.
        entry = {"by": "ana@example.org", "admin": True, "receives": [], "sends": []}
        good = {"kind": "gvsd.member/1", "email": "ana@example.org", "history": [dict(entry, at=AT)]}
        self.seed({"members/ana__at__example.org.json": dict(good, history=[dict(entry, at=AT),
                                                                         dict(entry, at="2026-13-05T15:32:07.123Z")]),
                   "members/bea__at__example.org.json": dict(good, email="bea@example.org", history=[
                       dict(entry, at="2026-12-05 15:32:07Z")])})
        snapshot = self.open().read()
        self.assertEqual(snapshot.members, {})
        self.assertEqual(dict(snapshot.problems), {"members/ana__at__example.org.json": "invalid",
                                                   "members/bea__at__example.org.json": "invalid"})

    def test_a_member_that_cannot_be_read_is_not_rewritten(self):
        # Reescribirlo perdería su historial: `members add` lo haría con lo poco que entiende.
        path = "members/ana__at__example.org.json"
        broken = {"kind": "gvsd.member/1", "email": "ana@example.org", "history": [
            {"by": "ana@example.org", "admin": True, "receives": [], "sends": [], "at": "2026-13-05T15:32:07.123Z"}]}
        self.seed({path: broken})
        repo, head = self.open(), self.remote_head()
        fixed = dict(broken, history=[dict(broken["history"][0], at=AT)])
        message = self.fails("bad_write", repo.write, lambda snapshot: Write({path: fixed}, "reescribe"))
        self.assertIn(f"{path} is invalid", message)
        self.assertEqual(self.remote_head(), head)

    def test_paths_differing_only_in_case_are_not_read(self):
        doc = event()
        lower = path_of(doc)
        twin = lower.replace("-created", "-CREATED")
        self.seed({"repos/zeldris__grun.json": repo_doc(), "repos/Zeldris__grun.json": repo_doc("Zeldris/grun"),
                   lower: doc, twin: dict(doc, event="CREATED")})
        repo = self.open()
        snapshot = repo.read()
        self.assertEqual((snapshot.events, snapshot.repos), ([], {}))
        self.assertEqual(dict(snapshot.problems), dict.fromkeys(
            ["repos/zeldris__grun.json", "repos/Zeldris__grun.json", lower, twin], "misplaced"))
        self.assertIn("differs only in case", self.fails("bad_write", repo.write, registers("zeldris/grun", "g")))

    def test_symlinks_in_the_data_repo_are_not_followed(self):
        outside = self.root / "outside"
        outside.mkdir()
        secret = outside / "secret.json"
        secret.write_text(json.dumps(repo_doc()))
        self.seed({}, links=[("repos/zeldris__grun.json", secret), ("messages", outside)])
        repo = self.open()
        snapshot = repo.read()
        self.assertEqual(snapshot.repos, {})
        self.assertEqual(sorted(snapshot.problems),
                         [("messages", "unknown_file"), ("repos/zeldris__grun.json", "unknown_file")])
        self.fails("bad_write", repo.write, registers("zeldris/grun", "g"))
        self.assertIn("in the way", self.fails("bad_write", repo.write, adds(event())))
        self.assertEqual(sorted(p.name for p in outside.iterdir()), ["secret.json"])
        self.assertEqual(json.loads(secret.read_text()), repo_doc())
        self.assert_clone_equals_remote(repo)

    def test_symlinked_mark(self):
        self.seed({}, mark=False, links=[(datarepo.MARK, "/etc/hostname")])
        self.fails("not_a_data_repo", self.open().read)


class LockTest(DataRepoTestCase):
    HOLDER = ("import sys\nfrom gvsd.lock import file_lock\n"
              "with file_lock(sys.argv[1]):\n    print('held', flush=True)\n    sys.stdin.read()\n")

    def test_another_process_holds_the_lock(self):
        repo = self.ready()
        lock_file = repo.clone.with_name(repo.clone.name + ".lock")
        holder = subprocess.Popen([sys.executable, "-B", "-c", self.HOLDER, str(lock_file)], cwd=ROOT,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(holder.stdout.readline().strip(), "held")
            impatient = self.open(lock_timeout=0.2)
            self.fails("locked", impatient.read)
            self.fails("locked", impatient.write, adds(event()))
            self.fails("locked", impatient.init)
            release = threading.Timer(0.5, holder.stdin.close)
            release.start()
            self.assertIsNotNone(self.open(lock_timeout=20).read().head)
            release.join()
        finally:
            holder.stdin.close()
            holder.wait(20)
            holder.stdout.close()


class PrivacyTest(DataRepoTestCase):
    """Un remoto de GitHub que git redirige al `--bare` local: sin red."""

    URL = "https://github.com/zeldris/gvsd-data"

    def setUp(self):
        super().setUp()
        (self.root / ".gitconfig").write_text(f'[url "{self.remote}"]\n insteadOf = {self.URL}\n')
        # El alias solo evita la red: la comprobación tiene que ver la URL de GitHub, no el `--bare` al que lleva.
        patcher = mock.patch.object(datarepo.privacy, "resolve_alias", side_effect=lambda remote: remote)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.warnings, self.queries = [], []

    def github(self, status, home="a"):
        def query(url, headers, timeout):
            self.queries.append(url)
            return status, b'{"private": false}' if status == 200 else b""
        return self.open(home, remote=self.URL, query=query, warn=self.warnings.append)

    def test_public_is_never_used(self):
        repo = self.github(200)
        for call in (repo.init, repo.read, lambda: repo.write(adds(event()))):
            self.fails("public_repo", call)
        self.assertFalse(repo.clone.exists())
        self.assertEqual(git.run("for-each-ref", cwd=self.remote).stdout, "")

    def test_unknown_fails_init_and_warns_on_a_new_clone(self):
        self.fails("privacy_unknown", self.github(500).init)
        self.assertEqual(self.warnings, [])
        self.seed({})
        repo = self.github(500)
        self.assertIsNotNone(repo.read().head)
        self.assertEqual(len(self.warnings), 1)
        repo.read()
        repo.write(adds(event()))
        self.assertEqual((len(self.warnings), len(self.queries)), (1, 2))

    def test_private_200_is_used(self):
        def query(url, headers, timeout):
            return 200, b'{"private": true}'
        repo = self.open("a", remote=self.URL, query=query, warn=self.warnings.append)
        self.assertTrue(repo.init().private)
        self.assertEqual(self.warnings, [])
        self.assertIsNotNone(self.open("b", remote=self.URL, query=query, warn=self.warnings.append).read().head)
        self.assertEqual(self.warnings, [])

    def test_init_checks_even_with_a_clone(self):
        self.assertTrue(self.github(404).init().private)
        self.fails("public_repo", self.github(200).init)


class PushTargetTest(DataRepoTestCase):
    """El push solo va al Repo de datos comprobado: ni `pushInsteadOf` ni `pushurl` lo mandan a otro sitio."""

    def setUp(self):
        super().setUp()
        self.repo = self.ready()
        self.other = self.bare("other.git")

    def global_config(self, text):
        with open(self.root / ".gitconfig", "a") as stream:
            stream.write(text)

    def refused(self):
        before = self.remote_head()
        message = self.fails("privacy_unknown", self.repo.write, adds(event()))
        self.assertIn("pushInsteadOf", message)
        self.assertEqual(git.run("for-each-ref", cwd=self.other).stdout, "")
        self.assertEqual(self.remote_head(), before)
        self.assert_clone_equals_remote(self.repo)

    def test_push_instead_of_to_another_repo(self):
        self.global_config(f'[url "{self.other}"]\n pushInsteadOf = {self.remote}\n')
        self.refused()

    def test_explicit_pushurl_in_the_clone(self):
        git.run("config", "remote.origin.pushurl", self.other, cwd=self.repo.clone)
        self.refused()

    def test_pushurl_in_the_global_config(self):
        self.global_config(f'[remote "origin"]\n pushurl = {self.other}\n')
        self.refused()

    def test_several_push_urls_with_one_elsewhere(self):
        git.run("config", "--add", "remote.origin.pushurl", self.remote, cwd=self.repo.clone)
        git.run("config", "--add", "remote.origin.pushurl", self.other, cwd=self.repo.clone)
        self.refused()

    def test_pushurl_to_the_same_repo_is_used(self):
        git.run("config", "--add", "remote.origin.pushurl", self.remote, cwd=self.repo.clone)
        git.run("config", "--add", "remote.origin.pushurl", self.remote, cwd=self.repo.clone)
        result = self.repo.write(adds(event()))
        self.assertEqual(result.commit, self.remote_head())

    def test_no_origin(self):
        git.run("remote", "remove", "origin", cwd=self.repo.clone)
        self.assertIn("no origin", self.fails("git", self.repo._check_push_target))

    # Lo que mueve el destino: `pushInsteadOf` y `pushurl` (arriba, solo el push); un `remote.origin.url` global, que
    # va delante del del clon; un `insteadOf` añadido después de comprobar la privacidad (global o en `GIT_CONFIG_*`),
    # que mueve fetch y push juntos. Un `Host` de `~/.ssh/config` o una redirección HTTP no los ve git: no se miran.

    def mirror(self):
        """Otro Repo de datos con lo mismo: el fetch desde él funciona y solo el push dice adónde va la escritura."""
        path = self.root / "mirror.git"
        git.run("clone", "-q", "--bare", self.remote, str(path))
        return str(path), git.run("rev-parse", "main", cwd=path).stdout.strip()

    def test_global_url_and_pushurl_of_origin(self):
        mirror, before = self.mirror()
        self.global_config(f'[remote "origin"]\n url = {mirror}\n pushurl = {mirror}\n')
        head = self.remote_head()
        self.assertIn("remote.origin.url", self.fails("privacy_unknown", self.repo.write, adds(event())))
        self.assertEqual((self.remote_head(), git.run("rev-parse", "main", cwd=mirror).stdout.strip()), (head, before))

    def test_global_url_of_origin(self):
        mirror, before = self.mirror()
        self.global_config(f'[remote "origin"]\n url = {mirror}\n')
        self.assertIn("remote.origin.url", self.fails("privacy_unknown", self.repo.write, adds(event())))
        self.assertEqual(git.run("rev-parse", "main", cwd=mirror).stdout.strip(), before)

    def moved(self, mirror, private):
        """La privacidad de lo que resuelve git: pública para `mirror` si no es `private`; el resto no es de GitHub."""
        checked = []

        def check(remote, query):
            resolved = datarepo.privacy.resolve_alias(remote)
            checked.append(resolved)
            return None if resolved != mirror else datarepo.privacy.PRIVATE if private else datarepo.privacy.PUBLIC
        patcher = mock.patch.object(datarepo.privacy, "check", side_effect=check)
        patcher.start()
        self.addCleanup(patcher.stop)
        return checked

    def checked_target(self):
        result = git.run("config", "--local", "--get", datarepo._CHECKED_KEY, cwd=self.repo.clone, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    def moved_away(self, mirror, before, checked, target):
        """Un destino movido a otro repositorio tras la comprobación: `privacy_unknown`, sin consultar ni apuntarlo."""
        message = self.fails("privacy_unknown", self.repo.write, adds(event()))
        self.assertIn("another repository than the one whose privacy was checked", message)
        self.assertIn("gvsd init --data", message)
        self.assertEqual(checked, [])
        self.assertEqual(self.checked_target(), target)
        self.assertEqual(git.run("rev-parse", "main", cwd=mirror).stdout.strip(), before)

    def test_an_instead_of_added_after_the_check_is_refused(self):
        mirror, before = self.mirror()
        target = self.checked_target()
        checked = self.moved(mirror, private=False)
        self.global_config(f'[url "{mirror}"]\n insteadOf = {self.remote}\n')
        self.moved_away(mirror, before, checked, target)

    def test_an_instead_of_in_the_environment_is_refused(self):
        mirror, before = self.mirror()
        target = self.checked_target()
        checked = self.moved(mirror, private=False)
        with mock.patch.dict(os.environ, {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{mirror}.insteadOf",
                                          "GIT_CONFIG_VALUE_0": self.remote}):
            self.moved_away(mirror, before, checked, target)

    def test_a_moved_target_is_refused_even_if_private(self):
        mirror, before = self.mirror()
        target = self.checked_target()
        checked = self.moved(mirror, private=True)
        self.global_config(f'[url "{mirror}"]\n insteadOf = {self.remote}\n')
        self.moved_away(mirror, before, checked, target)
        self.moved_away(mirror, before, checked, target)  # tampoco la segunda vez: no se apuntó

    def test_an_instead_of_to_the_same_repo_by_another_way_is_used_without_a_query(self):
        checked = self.moved(self.other, private=False)
        self.global_config(f'[url "file://{self.remote}/"]\n insteadOf = {self.remote}\n')
        result = self.repo.write(adds(event()))
        self.assertEqual((result.commit, checked), (self.remote_head(), []))
        self.assertEqual(self.checked_target(), f"file://{self.remote}/")

    def forget_target(self):
        """Un clon de antes de `gvsd.checkedTarget`."""
        git.run("config", "--local", "--unset", datarepo._CHECKED_KEY, cwd=self.repo.clone)

    def test_a_clone_without_the_target_records_the_configured_remote_without_a_query(self):
        self.forget_target()
        queries = []
        patcher = mock.patch.object(datarepo.privacy, "check",
                                    side_effect=lambda remote, query: queries.append(remote) or datarepo.privacy.UNKNOWN)
        patcher.start()
        self.addCleanup(patcher.stop)
        result = self.repo.write(adds(event()))
        self.assertEqual((result.commit, queries), (self.remote_head(), []))
        self.assertEqual(self.checked_target(), self.remote)

    def test_a_clone_without_the_target_checks_a_moved_one_strictly(self):
        mirror, before = self.mirror()
        self.forget_target()
        checked = self.moved(mirror, private=False)
        self.global_config(f'[url "{mirror}"]\n insteadOf = {self.remote}\n')
        self.fails("public_repo", self.repo.write, adds(event()))
        self.assertEqual((checked, self.checked_target()), ([mirror], None))
        self.assertEqual(git.run("rev-parse", "main", cwd=mirror).stdout.strip(), before)

    def test_a_clone_without_the_target_uses_a_moved_private_one_and_checks_it_once(self):
        mirror, _ = self.mirror()
        self.forget_target()
        checked = self.moved(mirror, private=True)
        self.global_config(f'[url "{mirror}"]\n insteadOf = {self.remote}\n')
        first = self.repo.write(adds(event()))
        self.repo.write(adds(event()))
        self.assertEqual((checked, self.checked_target()), ([mirror], mirror))
        git.run("merge-base", "--is-ancestor", first.commit, "main", cwd=mirror)  # falla si no llegó

    def test_a_push_instead_of_to_the_same_repo_by_another_way_is_used(self):
        # `file://` y la barra final nombran el mismo `--bare`: no es otro destino.
        self.global_config(f'[url "file://{self.remote}/"]\n pushInsteadOf = {self.remote}\n')
        self.assertIn(f"file://{self.remote}/",
                      git.run("remote", "get-url", "--push", "origin", cwd=self.repo.clone).stdout)
        result = self.repo.write(adds(event()))
        self.assertEqual(result.commit, self.remote_head())


class PathTest(DataRepoTestCase):
    def test_paths(self):
        a, b = ids.new_ulid(), ids.new_ulid()
        self.assertEqual(datarepo.event_path(a, b, "accept"), f"messages/{a}/{b}-accept.json")
        self.assertEqual(datarepo.repo_path("zeldris/grun"), "repos/zeldris__grun.json")
        for bad in (("..", b, "accept"), (a, b, "a:b"), (a + "\n", b, "ack")):
            with self.assertRaisesRegex(ValueError, "not an event path"):
                datarepo.event_path(*bad)
        for bad in ("grun", "a/..\\b", "../x", "a/b/c"):
            with self.assertRaisesRegex(ValueError, "not a repo"):
                datarepo.repo_path(bad)

    def test_remote_that_looks_like_an_option(self):
        self.fails("no_data_repo", DataRepo, "--upload-pack=x", self.root / "h")


if __name__ == "__main__":
    unittest.main()
