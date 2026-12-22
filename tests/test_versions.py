import contextlib
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from gvsd import git, ids, versions
from gvsd.datarepo import Snapshot
from gvsd.errors import GvsdError
from tests import test_datarepo as base

AT = "2026-12-05T15:32:07.123Z"


@contextlib.contextmanager
def hanging(word):
    """Un `git` que no acaba a tiempo (se parchea `subprocess.Popen`): el que lleve `word` en sus argumentos.

    No el del Repo de datos (lleva `--git-dir`): solo lo que la orden hace en la carpeta o con el remoto de otro Repo.

    Devuelve la lista de las órdenes de git que se lanzaron (las que no llevan `word` corren de verdad).
    """
    real = subprocess.Popen
    launched = []

    class Hung:
        pid, returncode, stdout, stderr = 0, None, None, None

        def __init__(self):
            self.calls = 0

        def communicate(self, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise subprocess.TimeoutExpired("git", timeout)
            return "", ""

        def kill(self):
            pass

    def popen(args, *positional, **options):
        launched.append(list(args))
        return Hung() if word in args and not any(a.startswith('--git-dir') for a in args) else real(args, *positional, **options)

    with mock.patch("gvsd.git.subprocess.Popen", popen), mock.patch("gvsd.git._kill_group"):
        yield launched


def recording():
    """Parchea `subprocess.Popen` solo para apuntar las órdenes de git; devuelve la lista."""
    real = subprocess.Popen
    launched = []

    def popen(args, *positional, **options):
        launched.append(list(args))
        return real(args, *positional, **options)
    return launched, mock.patch("gvsd.git.subprocess.Popen", popen)


def request(wait_repo, wait_version, to="acme/gart", origin="acme/grun", final=None):
    """Los eventos de una Petición de `origin` a `to` que espera `wait_repo@wait_version`."""
    message = ids.new_ulid()
    events = [{"kind": "gvsd.event/1", "id": ids.new_ulid(), "message": message, "event": "created", "at": AT,
               "repo": origin, "actor": {"kind": "agent", "via": "t"},
               "data": {"channel": "request", "to": to, "title": "t", "request_type": "otro",
                        "wait": {"repo": wait_repo, "version": wait_version}}}]
    if final:
        events.append({"kind": "gvsd.event/1", "id": ids.new_ulid(), "message": message, "event": "withdraw",
                       "at": "2026-12-05T16:00:00.000Z", "repo": origin, "actor": {"kind": "agent", "via": "t"},
                       "data": {}})
    return events


def announcement(repo, version):
    return {"kind": "gvsd.event/1", "id": ids.new_ulid(), "message": ids.new_ulid(), "event": "created", "at": AT,
            "repo": repo, "actor": {"kind": "agent", "via": "t"},
            "data": {"channel": "announcement", "title": f"{repo} {version}", "version": version}}


def snapshot(events, repos=("acme/gart", "acme/grun")):
    documents = {repo: {"kind": "gvsd.repo/1", "repo": repo, "short": repo.split("/")[1], "added": AT,
                        "subscriptions": []} for repo in repos}
    return Snapshot(events, documents, {}, [], None, False, None)


class TagsTestCase(base.DataRepoTestCase):
    def tagged(self, name, *tags, annotated=()):
        """Un remoto `--bare` con un commit y estas etiquetas (más las anotadas)."""
        remote = self.bare(name)
        work = Path(tempfile.mkdtemp(dir=self.root))
        git.run("init", "-q", cwd=work)
        (work / "f").write_text("x")
        git.run("add", "f", cwd=work)
        git.run("-c", "user.name=t", "-c", "user.email=t@invalid", "commit", "-q", "-m", "c", cwd=work)
        for tag in tags:
            git.run("tag", tag, cwd=work)
        for tag in annotated:
            git.run("-c", "user.name=t", "-c", "user.email=t@invalid", "tag", "-a", tag, "-m", "m", cwd=work)
        git.run("push", "-q", remote, "--tags", cwd=work)
        return remote


class TagVersionsTest(unittest.TestCase):
    def test_tag_names_are_mapped_with_the_h1_pattern(self):
        names = ["v0.4", "0.5", "v1.0.2", "nightly", "v", "v0.4-rc1", "release-0.4", "vv1", "0.", ".1", "v-1", "1..2"]
        self.assertEqual(versions.tag_versions(names), ["0.4", "0.5", "1.0.2"])


class LsRemoteTest(TagsTestCase):
    def test_real_tags_of_a_local_remote(self):
        remote = self.tagged("tags.git", "v0.4", "0.5", "nightly", annotated=("v1.0",))
        self.assertEqual(sorted(versions.ls_remote_tags(remote, 10.0)), ["0.5", "nightly", "v0.4", "v1.0"])

    def test_remote_without_tags_and_remote_that_does_not_exist(self):
        self.assertEqual(versions.ls_remote_tags(self.bare("empty.git"), 10.0), [])
        with self.assertRaises(GvsdError) as raised:
            versions.ls_remote_tags(str(self.root / "missing.git"), 10.0)
        self.assertEqual(raised.exception.code, "git")


class ExpectedReposTest(unittest.TestCase):
    def test_only_pending_waits_of_requests_that_are_not_final(self):
        events = [*request("acme/gart", "0.4"), *request("acme/other", "1", final=True),
                  *request("acme/third", "2"), announcement("acme/third", "2.1")]
        got = versions.expected_repos(snapshot(events, ("acme/gart", "acme/grun", "acme/other", "acme/third")))
        self.assertEqual(got, ["acme/gart"])

    def test_waits_about_to_be_written_count_when_the_repo_is_registered(self):
        shot = snapshot([])
        self.assertEqual(versions.expected_repos(shot, ["gart@0.4", "acme/GRUN@1", "acme/new@1", "nonsense", "x@0.1"]),
                         ["acme/gart", "acme/grun"])
        self.assertEqual(versions.expected_repos(snapshot([announcement("acme/gart", "0.4")]), ["gart@0.4"]), [])


class PublishedTest(TagsTestCase):
    def setUp(self):
        super().setUp()
        self.warnings = []

    def published(self, remotes, **options):
        options.setdefault("remote_of", remotes.__getitem__)
        return versions.published(None, self.warnings.append, **options)

    def test_a_real_tag_of_the_awaited_repo_is_a_published_version(self):
        remote = self.tagged("gart.git", "v0.4", "nightly")
        found = self.published({"acme/gart": remote})(snapshot(request("acme/gart", "0.4")))
        self.assertEqual(found, {"acme/gart": ["0.4"]})
        self.assertEqual(self.warnings, [])

    def test_no_refresh_does_not_call_ls_remote(self):
        def tags(remote, timeout):
            raise AssertionError("ls-remote was called")
        launched, patch = recording()
        with patch:
            found = self.published({}, refresh=False, tags=tags)(snapshot(request("acme/gart", "0.4")))
        self.assertEqual((found, launched), ({}, []))

    def test_nothing_is_read_without_a_pending_wait(self):
        launched, patch = recording()
        with patch:
            found = self.published({})(snapshot([*request("acme/gart", "0.4", final=True),
                                                 announcement("acme/gart", "0.4")]))
        self.assertEqual((found, launched), ({}, []))

    def test_each_repo_is_read_once_with_the_timeout_and_the_remote_from_its_name(self):
        calls = []

        def tags(remote, timeout):
            calls.append((remote, timeout))
            return ["v0.4"]
        origin = "https://user:s3cretpass@github.com/acme/galivelop-grun.git"  # gw-allow-private: URL de ejemplo
        found = versions.published(origin, self.warnings.append, tags=tags)
        shot = snapshot(request("acme/gart", "0.4"))
        found(shot)
        self.assertEqual(found(shot), {"acme/gart": ["0.4"]})
        self.assertEqual(calls, [("https://user:s3cretpass@github.com/acme/gart.git", 10.0)])  # gw-allow-private: URL de ejemplo

    def test_a_remote_that_fails_counts_as_nothing_published_with_a_warning(self):
        def tags(remote, timeout):
            raise GvsdError("git", "boom")
        found = self.published({"acme/gart": "x"}, tags=tags)
        self.assertEqual(found(snapshot(request("acme/gart", "0.4"))), {"acme/gart": []})
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("cannot read the tags of acme/gart: boom", self.warnings[0])

    def test_a_remote_that_times_out_is_left_out_with_a_warning(self):
        remote = self.tagged("gart.git", "v0.4")
        with hanging("ls-remote") as launched:
            found = self.published({"acme/gart": remote})(snapshot(request("acme/gart", "0.4")))
        self.assertEqual(found, {"acme/gart": []})
        self.assertTrue(any("ls-remote" in command for command in launched))
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("timed out after 10 s", self.warnings[0])
        self.assertIn("acme/gart", self.warnings[0])

    def awaited(self, count):
        """Un estado con `count` Repos esperados, en orden, y sus remotos (el nombre del Repo)."""
        repos = [f"acme/r{index:02d}" for index in range(count)]
        events = [event for repo in repos for event in request(repo, "0.4")]
        return repos, snapshot(events, ("acme/gart", "acme/grun", *repos)), {repo: repo for repo in repos}

    def test_the_tags_of_several_repos_are_read_at_the_same_time(self):
        repos, shot, remotes = self.awaited(3)
        together = threading.Barrier(len(repos), timeout=10)  # en serie nadie más llega y se rompe

        def tags(remote, timeout):
            together.wait()
            return ["v0.4"]
        found = self.published(remotes, tags=tags)(shot)
        self.assertEqual(found, {repo: ["0.4"] for repo in repos})

    def test_no_more_than_the_cap_are_read_at_once(self):
        repos, shot, remotes = self.awaited(2 * versions.MAX_PARALLEL)
        together = threading.Barrier(versions.MAX_PARALLEL, timeout=10)
        lock, running, peaks = threading.Lock(), [], []

        def tags(remote, timeout):
            with lock:
                running.append(remote)
                peaks.append(len(running))
            together.wait()
            with lock:
                running.remove(remote)
            return []
        self.assertEqual(sorted(self.published(remotes, tags=tags)(shot)), repos)
        self.assertEqual(max(peaks), versions.MAX_PARALLEL)

    def test_warnings_come_from_the_calling_thread_in_the_order_of_the_repos(self):
        _, shot, remotes = self.awaited(3)
        repos = versions.expected_repos(shot)  # el orden de los ids de sus Peticiones
        last_done = threading.Event()
        threads = []

        def tags(remote, timeout):
            if remote == repos[0]:
                self.assertTrue(last_done.wait(10))  # el primero acaba el último
            if remote == repos[-1]:
                last_done.set()
            raise GvsdError("git", f"boom {remote}")

        def warn(message):
            threads.append(threading.current_thread())
            self.warnings.append(message)
        found = versions.published(None, warn, tags=tags, remote_of=remotes.__getitem__)
        found(shot)
        found(shot)  # en caché: ni se consulta ni se avisa otra vez
        self.assertEqual([message.split(": ")[0] for message in self.warnings],
                         [f"cannot read the tags of {repo}" for repo in repos])
        self.assertEqual(set(threads), {threading.current_thread()})

    def test_one_repo_that_times_out_does_not_affect_the_others(self):
        repos, shot, remotes = self.awaited(3)
        remotes = {repo: self.tagged(f"{repo.split('/')[1]}.git", "v0.4") for repo in repos}
        with hanging(remotes[repos[1]]):
            found = self.published(remotes)(shot)
        self.assertEqual(found, {repos[0]: ["0.4"], repos[1]: [], repos[2]: ["0.4"]})
        self.assertEqual(len(self.warnings), 1)
        self.assertIn(f"cannot read the tags of {repos[1]}: timed out after 10 s", self.warnings[0])


if __name__ == "__main__":
    unittest.main()
