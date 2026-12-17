"""`gvsd fetch`: un remoto local hace de `https://github.com/acme/gart` (`insteadOf`); ningún test sale a la red."""

import contextlib
import hashlib
import json
import os
import shutil
import signal
import stat
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from gvsd import cli, core, fetch, git, ids
from gvsd.errors import GvsdError
from tests import test_datarepo
from tests.test_cli_messages import MessagesTestCase

GRUN, GART = "acme/galivelop-grun", "acme/gart"
BINARY = b"\x89PNG\r\n\x1a\n\x00\xff\xfe\r\n"
CRLF = b"uno\r\ndos\ntres\r"


def can_link():
    with tempfile.TemporaryDirectory() as folder:
        try:
            os.symlink(folder, os.path.join(folder, "link"), target_is_directory=True)
        except (OSError, NotImplementedError):
            return False
    return True


def knows_sha256():
    with tempfile.TemporaryDirectory() as folder:
        return git.run("init", "-q", "--bare", "--object-format=sha256", folder, check=False).returncode == 0


def remove_tree(folder):
    """Borra un repo, también con sus objetos de solo lectura en Windows."""
    shutil.rmtree(folder, onerror=lambda function, path, _: (os.chmod(path, stat.S_IWRITE), function(path)))


SHA256 = unittest.skipUnless(knows_sha256(), "el git de esta máquina no hace repos sha256")
LINKS = unittest.skipUnless(can_link(), "esta máquina no deja crear enlaces simbólicos")


def entry(path, data, **extra):
    return {"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), **extra}


def commit_files(bare, files, branch="side", modes=None):
    """Un commit con `files` ({ruta: bytes}) en `branch` del repo `bare`, sin carpeta de trabajo: los bytes tal cual."""
    (Path(bare) / "index").unlink(missing_ok=True)
    blob = Path(bare) / "blob.tmp"
    for path, data in files.items():
        blob.write_bytes(data)
        oid = git.run("hash-object", "-w", "--no-filters", str(blob), cwd=bare).stdout.strip()
        mode = (modes or {}).get(path, "100644")
        if mode == "160000":
            oid = "1" * 40
        git.run("update-index", "--add", "--cacheinfo", f"{mode},{oid},{path}", cwd=bare)
    tree = git.run("write-tree", cwd=bare).stdout.strip()
    sha = git.run("commit-tree", "-m", "assets", tree, cwd=bare,
                  config=["user.name=t", "user.email=t@invalid"]).stdout.strip()  # gw-allow-private
    git.run("update-ref", f"refs/heads/{branch}", sha, cwd=bare)
    return sha


def snapshot(folder):
    """Todo lo que hay en `folder` menos `.git`: ruta -> bytes, `None` si es una carpeta."""
    return {path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None
            for path in sorted(folder.rglob("*")) if ".git" not in path.relative_to(folder).parts}


class FetchTestCase(test_datarepo.DataRepoTestCase):
    """Un checkout del Origen y un remoto local del Destino; las carpetas temporales de `fetch` caen en `self.tmp`."""

    def setUp(self):
        super().setUp()
        os.environ["GIT_ALLOW_PROTOCOL"] = "file"
        self.code = self.bare("code.git")
        for url in ("https://github.com/acme/gart", "https://github.com/acme/gart.git"):
            git.run("config", "--global", f"url.{Path(self.code).as_posix()}.insteadOf", url)
        self.top = self.root / "grun"
        git.run("init", "-q", str(self.top))
        git.run("remote", "add", "origin", "https://github.com/acme/Galivelop-Grun.git", cwd=self.top)
        self.tmp = self.root / "tmp"
        self.tmp.mkdir()
        patcher = mock.patch.object(tempfile, "tempdir", str(self.tmp))
        patcher.start()
        self.addCleanup(patcher.stop)

    def message(self, files, sha, status="delivered", **changes):
        values = {"id": ids.new_ulid(), "channel": "request", "request_type": "activo", "origin": GRUN, "to": GART,
                  "title": "T", "status": status, "created": "", "updated": "", "delivery": {"commit": sha},
                  "files": files}
        return core.Message(**{**values, **changes})

    def delivered(self, files, extra=None, **options):
        """Una Entrega con los bytes de `files` ({ruta: bytes}); `extra`, lo que va de más en cada archivo."""
        sha = commit_files(self.code, files, **options)
        return self.message([entry(path, files[path], **(extra or {}).get(path, {})) for path in sorted(files)], sha)

    def fetch(self, message, into="in", cwd=None, **options):
        document = fetch.fetch(message, cwd or self.top, into, **options)
        self.assertEqual(list(self.tmp.iterdir()), [])
        return document

    def refuses(self, code, text, message, into="in", cwd=None, **options):
        """`fetch` falla con ese código y ese motivo, y deja el checkout y la carpeta temporal como estaban."""
        before = snapshot(self.top)
        with self.assertRaises(GvsdError) as caught:
            fetch.fetch(message, cwd or self.top, into, **options)
        self.assertEqual(caught.exception.code, code, caught.exception.message)
        self.assertIn(text, caught.exception.message)
        self.assertEqual(snapshot(self.top), before)
        self.assertEqual(list(self.tmp.iterdir()), [])
        return caught.exception.message

    def statuses(self, document):
        return {file["to"]: file["status"] for file in document["files"]}

    def no_network(self):
        return mock.patch.object(fetch, "_bring", side_effect=AssertionError("the network was used"))


class BringTest(FetchTestCase):
    def test_exact_bytes_from_a_branch_that_is_not_the_default(self):
        commit_files(self.code, {"e/a.bin": b"main"}, branch="main")
        git.run("config", "--global", "core.autocrlf", "true")
        files = {"e/a.bin": BINARY, "e/sub/b.txt": CRLF, "e/empty": b"", "e/copy.bin": BINARY, "e/ñ o.txt": b"x" * 200000,
                 "e/.gitattributes": b"* text eol=crlf\n"}
        document = self.fetch(self.delivered(files), into="src/img")
        self.assertEqual({path: data for path, data in snapshot(self.top / "src" / "img").items() if data is not None},
                         {path[2:]: data for path, data in files.items()})
        self.assertEqual({file["status"] for file in document["files"]}, {"written"})

    def test_the_document(self):
        files = {"e/73.svg": b"a", "e/74/x.png": b"b", "e/z": b"c"}
        message = self.delivered(files, {"e/73.svg": {"piece": "73"}, "e/74/x.png": {"piece": "74", "candidate": True}})
        document = self.fetch(message, into="src")
        self.assertEqual(document, {"id": message.id, "commit": message.delivery["commit"], "into": "src", "files": [
            {"path": "e/73.svg", "to": "src/73.svg", "status": "written", "piece": "73"},
            {"path": "e/74/x.png", "to": "src/74/x.png", "status": "written", "piece": "74", "candidate": True},
            {"path": "e/z", "to": "src/z", "status": "written"}]})

    def test_only_the_delivered_commit_is_asked_for_without_history(self):
        commit_files(self.code, {"e/a": b"old"})
        message = self.delivered({"e/a": b"new"})
        seen = []
        real = fetch._entries

        def look(bare, sha, *rest):
            seen.append(git.run("rev-list", "--count", sha, cwd=bare).stdout.strip())
            seen.append(git.run("for-each-ref", cwd=bare).stdout)
            return real(bare, sha, *rest)
        with mock.patch.object(fetch, "_entries", look):
            self.fetch(message)
        self.assertEqual(seen, ["1", ""])

    def test_a_closed_request_can_be_fetched(self):
        message = self.delivered({"a": b"x"})
        message.status = "closed"
        self.assertEqual(self.statuses(self.fetch(message)), {"in/a": "written"})

    def test_the_machine_hooks_and_template_do_not_run(self):
        mark = self.root / "ran"
        for name in ("template/hooks", "hooks"):
            hook = self.root / name / "reference-transaction"
            hook.parent.mkdir(parents=True)
            hook.write_text(f"#!/bin/sh\necho x >> '{mark.as_posix()}'\n")
            hook.chmod(0o755)
        message = self.delivered({"a": b"x"})
        git.run("config", "--global", "init.templateDir", str(self.root / "template"))
        git.run("config", "--global", "core.hooksPath", str(self.root / "hooks"))
        self.fetch(message)
        self.assertFalse(mark.exists())

    @unittest.skipIf(sys.platform == "win32", "los permisos son de POSIX")
    def test_the_executable_bit_is_not_kept_and_the_umask_is_respected(self):
        previous = os.umask(0o022)
        self.addCleanup(os.umask, previous)
        self.fetch(self.delivered({"run.sh": b"x"}, modes={"run.sh": "100755"}))
        self.assertEqual(stat.S_IMODE((self.top / "in" / "run.sh").stat().st_mode), 0o644)


    def test_a_git_that_only_takes_bare_repos_by_name(self):
        message = self.delivered({"e/a.bin": BINARY, "e/b": b"b"})
        git.run("config", "--global", "safe.bareRepository", "explicit")
        self.assertEqual(self.statuses(self.fetch(message)), {"in/a.bin": "written", "in/b": "written"})

    def test_the_object_format_is_only_asked_for_with_sha256(self):
        message = self.delivered({"a": b"x"})
        git.run("config", "--global", "init.defaultObjectFormat", "sha256")  # el de la máquina no decide
        real, inits = git.run, []

        def run(*args, **options):
            if args[0] == "init":
                inits.append([arg for arg in args if arg.startswith("--object-format")])
            return real(*args, **options)
        with mock.patch.object(fetch.git, "run", run):
            self.fetch(message)
            message.delivery = {"commit": "1" * 64}
            self.refuses("not_available", "cannot fetch", message, into="other")
        self.assertEqual(inits[0], [])
        self.assertEqual(inits[-1], ["--object-format=sha256"])

    def test_the_default_hash_of_the_environment_does_not_decide(self):
        message = self.delivered({"a": b"x"})
        with mock.patch.dict(os.environ, GIT_DEFAULT_HASH="sha256"):
            self.assertEqual(self.statuses(self.fetch(message)), {"in/a": "written"})

    @SHA256
    def test_a_sha256_remote(self):
        remove_tree(self.code)
        git.run("init", "-q", "--bare", "--object-format=sha256", str(self.code))
        git.run("config", "uploadpack.allowFilter", "true", cwd=self.code)
        message = self.delivered({"e/a": b"x", "e/b": BINARY})
        self.assertEqual(len(message.delivery["commit"]), 64)
        for into, default in (("one", "sha1"), ("two", "sha256")):
            with self.subTest(default=default), mock.patch.dict(os.environ, GIT_DEFAULT_HASH=default):
                self.assertEqual(self.statuses(self.fetch(message, into=into)),
                                 {f"{into}/a": "written", f"{into}/b": "written"})


class NotAvailableTest(FetchTestCase):
    def test_states_without_a_delivery_and_deliveries_without_files(self):
        message = self.delivered({"a": b"x"})
        with self.no_network():
            for status in ("open", "accepted", "rejected", "withdrawn"):
                with self.subTest(status=status):
                    message.status = status
                    self.refuses("not_available", f"is {status}, not delivered", message)
            message.status, message.files = "delivered", []
            self.refuses("not_available", "carries no files", message)

    def test_a_commit_that_is_not_a_full_id_never_reaches_git(self):
        message = self.delivered({"a": b"x"})
        with self.no_network():
            for bad in ("--upload-pack=touch x", "abcdef1", "HEAD", "a" * 41, "a" * 40 + "\n"):
                with self.subTest(commit=bad):
                    message.delivery = {"commit": bad}
                    self.refuses("not_available", "full commit id", message)

    def test_a_commit_or_a_repo_that_is_not_there(self):
        message = self.delivered({"a": b"x"})
        message.delivery = {"commit": "1" * 40}
        self.refuses("not_available", "the commit is no longer there", message)
        remove_tree(self.code)
        self.refuses("not_available", "cannot fetch the commit 1111111 of acme/gart", message)

    def test_an_object_that_is_not_a_commit(self):
        message = self.delivered({"a": b"x"})
        tree = git.run("rev-parse", f"{message.delivery['commit']}^{{tree}}", cwd=self.code).stdout.strip()
        message.delivery = {"commit": tree}
        self.refuses("not_available", "is not a commit", message)

    def test_a_fetch_without_answer_is_a_network_error(self):
        message = self.delivered({"a": b"x"})
        real = git.run

        def run(*args, **options):
            if "--depth=1" not in args:
                return real(*args, **options)
            self.assertEqual(options["timeout"], fetch.FETCH_TIMEOUT)
            raise git.GitError("git fetch: timed out after 600 s", timed_out=True)
        with mock.patch.object(fetch.git, "run", run):
            self.refuses("network", "timed out", message)

    def test_a_path_that_is_not_a_regular_file_of_the_commit(self):
        files = {"e/ok": b"x", "e/link": b"ok", "e/sub": b"", "e/folder/f": b"y"}
        sha = commit_files(self.code, files, modes={"e/link": "120000", "e/sub": "160000"})
        for path, why in (("e/link", "symbolic link"), ("e/sub", "submodule"), ("e/nope", "is not a file"),
                          ("e/folder", "is not a file")):
            with self.subTest(path=path):
                message = self.message([entry("e/ok", b"x"), entry(path, files.get(path, b""))], sha)
                self.assertIn(path, self.refuses("not_available", why, message))

    def test_another_size_or_sha256_is_a_checksum_error_with_the_path(self):
        sha = commit_files(self.code, {"e/a": b"aaa", "e/b": b"bbb"})
        good = entry("e/a", b"aaa")
        for bad in (entry("e/b", b"BBB"), {**entry("e/b", b"bbb"), "size": 4}):
            with self.subTest(bad=bad):
                self.assertNotIn("e/a", self.refuses("checksum", "e/b", self.message([good, bad], sha)))

    def test_another_size_is_seen_before_any_byte_is_copied(self):
        message = self.delivered({"e/a": b"a", "e/big": b"0" * 100000})
        message.files[1]["size"] = 10
        with mock.patch.object(git, "blob_digests", side_effect=AssertionError("a blob was copied")):
            self.assertNotIn("e/a", self.refuses("checksum", "e/big", message))


class FilterSetUp:
    """El mismo remoto, pero como los de verdad: deja pedir un commit sin sus archivos."""

    def setUp(self):
        super().setUp()
        git.run("config", "uploadpack.allowFilter", "true", cwd=self.code)


class FilterBringTest(FilterSetUp, BringTest):
    """Todo lo de `BringTest`, con filtros."""


class FilterNotAvailableTest(FilterSetUp, NotAvailableTest):
    """Todo lo de `NotAvailableTest`, con filtros."""


class OnlyListedTest(FilterSetUp, FetchTestCase):
    """Lo que baja `fetch`: solo los archivos de la Entrega, y todo solo si no hay otra manera."""
    FILES = {"e/a.bin": BINARY, "e/ñ o.txt": b"con espacio", "e/sub/c": b"c"}

    def setUp(self):
        super().setUp()
        self.sha = commit_files(self.code, {**self.FILES, "e/big.bin": b"not delivered" * 100, "z/other": b"other",
                                            "z/sub": b"", "z/link": b"../e/a.bin"},
                                modes={"z/sub": "160000", "z/link": "120000"})
        self.entries = [entry(path, data) for path, data in self.FILES.items()]
        self.real = git.run

    def oid(self, path):
        return self.real("rev-parse", f"{self.sha}:{path}", cwd=self.code).stdout.strip()

    def bring(self, change=lambda args, options: None):
        """Los archivos llegan bien; devuelve los argumentos de cada `git fetch` y los blobs que bajaron, en todos los
        repos temporales. `change` puede tocar las opciones de una llamada, o contestarla en vez de git."""
        calls, blobs = [], set()
        digests = git.blob_digests

        def run(*args, **options):
            if args[0] == "fetch":
                calls.append(args)
            answer = change(args, options)
            return self.real(*args, **options) if answer is None else answer

        def look(*args, **options):
            for bare in self.tmp.glob("*/*.git"):
                listed = self.real("cat-file", "--batch-all-objects", "--batch-check", cwd=bare).stdout
                blobs.update(line.split()[0] for line in listed.splitlines() if " blob " in line)
            return digests(*args, **options)
        with mock.patch.object(git, "run", run), mock.patch.object(git, "blob_digests", look):
            self.fetch(self.message(self.entries, self.sha))
        self.assertEqual({path: (self.top / "in" / path[2:]).read_bytes() for path in self.FILES}, self.FILES)
        return calls, blobs

    def whole(self, calls):
        return [call for call in calls if "--depth=1" in call and not any(arg.startswith("--filter") for arg in call)]

    def test_a_blob_that_was_not_delivered_does_not_arrive(self):
        calls, blobs = self.bring()
        self.assertNotIn(self.oid("e/big.bin"), blobs, "a file that was not delivered was downloaded")
        self.assertEqual(blobs, {self.oid(path) for path in self.FILES})
        self.assertEqual((len(calls), self.whole(calls)), (2, []))

    def test_a_remote_that_ignores_the_filter_is_asked_only_once(self):
        git.run("config", "uploadpack.allowFilter", "false", cwd=self.code)
        calls, blobs = self.bring()
        self.assertIn(self.oid("e/big.bin"), blobs)
        self.assertEqual(len(calls), 1)

    def test_a_remote_that_refuses_the_filter_sends_it_all(self):
        git.run("config", "uploadpackfilter.allow", "false", cwd=self.code)
        calls, _ = self.bring()
        self.assertEqual((len(calls), len(self.whole(calls))), (2, 1))

    def test_a_git_without_filters_gets_it_all(self):
        def old(args, options):
            if any(arg.startswith("--filter") for arg in args):
                return git.GitResult(129, "", "error: unknown option `filter=blob:none'")
        calls, _ = self.bring(old)
        self.assertEqual(len(self.whole(calls)), 1)

    def old_protocol(self, args, options):
        """Con la versión 0 un remoto solo sirve lo que anuncia: las puntas de sus ramas."""
        options["config"] = [option.replace("protocol.version=2", "protocol.version=0")
                             for option in options.get("config", ())]

    def test_a_remote_that_does_not_serve_a_loose_blob_sends_it_all(self):
        calls, _ = self.bring(self.old_protocol)
        self.assertEqual((len(calls), len(self.whole(calls))), (3, 1))

    def test_a_remote_that_refuses_a_commit_that_is_not_a_tip(self):
        commit_files(self.code, {"later": b"x"})
        self.bring()  # con la versión 2 sí la sirve

        def run(*args, **options):
            self.old_protocol(args, options)
            return self.real(*args, **options)
        with mock.patch.object(git, "run", run):
            self.assertIn("unadvertised object", self.refuses("not_available", "cannot fetch the commit",
                                                              self.message(self.entries, self.sha), into="other"))

    def test_folders_that_do_not_arrive_are_not_looked_for_later(self):
        def no_folders(args, options):
            if "--filter=blob:none" in args:
                args = [arg.replace("blob:none", "tree:0") for arg in args]
                return self.real(*args, **options)
        calls, _ = self.bring(no_folders)  # si git las pidiera por su cuenta, no haría falta traerlo todo
        self.assertEqual((len(calls), len(self.whole(calls))), (2, 1))

    def test_the_remote_is_not_written_in_the_configuration_of_the_temporary_repos(self):
        written = []

        def look(args, options):
            if args[0] == "cat-file":
                written.append((Path(options["cwd"]) / "config").read_text(encoding="utf-8"))
        self.bring(look)
        self.assertEqual(len(written), 2)
        self.assertIn("promisor", written[0])
        self.assertNotIn("acme", "".join(written))
        self.assertNotIn("url", "".join(written))

    def test_many_files_are_asked_for_in_several_times(self):
        with mock.patch.object(fetch, "_WANTS", 2):
            calls, blobs = self.bring()
        self.assertEqual([len(call) - call.index("--") - 2 for call in calls], [1, 2, 1])
        self.assertEqual(blobs, {self.oid(path) for path in self.FILES})

    def test_the_longest_list_fits_in_a_windows_command_line(self):
        self.assertLess(fetch._WANTS * 65 + 2000, 32767)

    def stop_at_the_files(self, error):
        def run(*args, **options):
            if args[0] == "fetch" and "--depth=1" not in args:
                self.assertLessEqual(options["timeout"], 100)  # el plazo es uno para todo, no uno por vez
                raise error
            return self.real(*args, **options)
        clock = mock.Mock(wraps=fetch.time, monotonic=mock.Mock(side_effect=[0.0, 1.0, fetch.FETCH_TIMEOUT - 100]))
        return mock.patch.object(git, "run", run), mock.patch.object(fetch, "time", clock)

    def test_no_answer_for_the_files_is_a_network_error_within_the_same_limit(self):
        run, clock = self.stop_at_the_files(git.GitError("git fetch: timed out after 100 s", timed_out=True))
        with run, clock:
            self.refuses("network", "timed out", self.message(self.entries, self.sha))

    def test_a_ctrl_c_while_the_files_arrive_leaves_nothing(self):
        run, clock = self.stop_at_the_files(KeyboardInterrupt())
        before = snapshot(self.top)
        with run, clock, self.assertRaises(KeyboardInterrupt):
            fetch.fetch(self.message(self.entries, self.sha), self.top, "in")
        self.assertEqual((snapshot(self.top), list(self.tmp.iterdir())), (before, []))


class CheckoutTest(FetchTestCase):
    def test_the_folder_must_be_a_checkout_of_the_origin(self):
        message = self.delivered({"a": b"x"})
        outside = self.root / "outside"
        outside.mkdir()
        self.refuses("not_in_repo", "no git origin", message, cwd=outside)
        git.run("init", "-q", str(outside))
        git.run("remote", "add", "origin", "https://github.com/acme/other", cwd=outside)
        self.refuses("not_in_repo", "this folder is a checkout of acme/other", message, cwd=outside)
        self.refuses("not_in_repo", "not inside a working tree", message, cwd=self.top / ".git")

    def test_into_is_relative_to_the_current_folder_or_absolute(self):
        message = self.delivered({"e/a": b"x"})
        (self.top / "src").mkdir()
        self.assertEqual(self.fetch(message, into="img", cwd=self.top / "src")["files"][0]["to"], "src/img/a")
        self.assertEqual(self.fetch(message, into=str(self.top / "abs"))["files"][0]["to"], "abs/a")
        root = self.fetch(message, into=".")
        self.assertEqual((root["into"], root["files"][0]["to"]), (".", "a"))

    def test_into_outside_the_checkout_or_in_its_git_folder(self):
        message = self.delivered({"a": b"x"})
        with self.no_network():
            for into in ("..", "../other", str(self.root), "src/../../x"):
                with self.subTest(into=into):
                    self.refuses("usage", "outside the checkout", message, into=into)
            for into in (".git", ".git/hooks", ".GIT/x"):
                with self.subTest(into=into):
                    self.refuses("usage", "inside the git folder", message, into=into)
            self.refuses("usage", "--into is empty", message, into=" ")

    @LINKS
    def test_into_follows_links_before_deciding(self):
        message = self.delivered({"a": b"x"})
        (self.top / "real").mkdir()
        for name, target in (("out", self.root), ("hooks", self.top / ".git" / "hooks"), ("fine", self.top / "real")):
            os.symlink(target, self.top / name, target_is_directory=True)
        self.refuses("usage", "outside the checkout", message, into="out/x")
        self.refuses("usage", "inside the git folder", message, into="hooks")
        self.assertEqual(self.fetch(message, into="fine")["files"][0]["to"], "real/a")

    def test_a_worktree_keeps_its_git_folder_safe_too(self):
        git.run("commit", "-q", "--allow-empty", "-m", "x", cwd=self.top,
                config=["user.name=t", "user.email=t@invalid"])  # gw-allow-private
        tree = self.root / "tree"
        git.run("worktree", "add", "-q", str(tree), cwd=self.top)
        message = self.delivered({"a": b"x"})
        self.assertEqual(self.fetch(message, cwd=tree)["files"][0]["to"], "in/a")
        self.refuses("usage", "outside the checkout", message, cwd=tree, into=str(self.top / ".git"))

    def worktree_of_a_bare(self, bare, tree):
        git.run("init", "-q", "--bare", str(bare), cwd=self.root)
        git.run("remote", "add", "origin", "https://github.com/acme/galivelop-grun.git", cwd=bare)
        commit_files(bare, {"a": b"old"})
        git.run("worktree", "add", "-q", str(tree), "side", cwd=bare)

    def test_a_worktree_inside_its_bare_repo_is_a_checkout_like_any_other(self):
        bare = self.root / "proj.git"
        self.worktree_of_a_bare(bare, bare / "main")
        message = self.delivered({"b": b"x"})
        for into, to in (("in", "in/b"), (".", "b")):
            with self.subTest(into=into):
                self.assertEqual(self.statuses(self.fetch(message, cwd=bare / "main", into=into)), {to: "written"})
        self.refuses("usage", "outside the checkout", message, cwd=bare / "main", into="../hooks")

    def test_a_git_folder_that_only_differs_in_case_is_another_folder(self):
        (self.root / "Proj").mkdir()
        if (self.root / "proj").exists():
            self.skipTest("este disco no distingue mayúsculas")
        self.worktree_of_a_bare(self.root / "Proj", self.root / "proj")
        self.assertEqual(self.statuses(self.fetch(self.delivered({"b": b"x"}), cwd=self.root / "proj")),
                         {"in/b": "written"})

    @LINKS
    def test_the_git_folder_is_found_also_when_the_checkout_goes_by_another_name(self):
        top = self.root / "separate"
        git.run("init", "-q", "--separate-git-dir", str(top / "meta"), str(top))
        os.symlink(top, self.root / "alias", target_is_directory=True)
        self.assertEqual(fetch._git_folders(self.root / "alias"), [Path("meta")])

    def test_no_file_goes_to_a_git_folder_with_another_name(self):
        top = self.root / "separate"
        git.run("init", "-q", "--separate-git-dir", str(top / "meta"), str(top))
        git.run("remote", "add", "origin", "https://github.com/acme/galivelop-grun.git", cwd=top)
        config = (top / "meta" / "config").read_bytes()
        for path in ("meta/hooks/pre-commit", "meta/config", "META/config"):
            message = self.delivered({path: b"x", "b": b"y"})
            for force in (False, True):
                with self.subTest(path=path, force=force), self.no_network():
                    self.refuses("unsafe_path", "inside the git folder", message, cwd=top, into=".", force=force)
            self.assertFalse((top / "b").exists())
        self.assertFalse((top / "meta" / "hooks" / "pre-commit").exists())
        self.assertEqual((top / "meta" / "config").read_bytes(), config)
        self.refuses("usage", "inside the git folder", message, cwd=top, into="meta/x")
        self.assertEqual(self.statuses(self.fetch(message, cwd=top, into="in")),
                         {"in/META/config": "written", "in/b": "written"})

    def separate(self, name):
        """Un checkout del Origen con su carpeta de git dentro y llamada `name`."""
        top = self.root / "separate"
        (top / name).parent.mkdir(parents=True)
        git.run("init", "-q", "--separate-git-dir", str(top / name), str(top))
        git.run("remote", "add", "origin", "https://github.com/acme/galivelop-grun.git", cwd=top)
        return top

    @LINKS
    def test_no_file_goes_to_a_git_folder_under_an_alias_of_its_name(self):
        # Un enlace hace de nombre corto 8.3: otro nombre, la misma carpeta. Con `_kind` de Windows (ahí no es enlace).
        top = self.separate("gitmetadata")
        os.symlink(top / "gitmetadata", top / "GITMET~1", target_is_directory=True)
        real = fetch._kind
        kind = mock.patch.object(fetch, "_kind", lambda path: "folder" if path.name == "GITMET~1" else real(path))
        for path in ("GITMET~1/hooks/pre-commit", "GITMET~1/new/deep/file", "GITMET~1/config", "GITMET~1"):
            for force in (False, True):
                with self.subTest(path=path, force=force), self.no_network(), kind:
                    self.refuses("unsafe_path", "inside the git folder", self.delivered({path: b"x", "b": b"y"}),
                                 cwd=top, into=".", force=force)
        self.assertFalse((top / "gitmetadata" / "hooks" / "pre-commit").exists())

    @LINKS
    def test_a_nested_git_folder_is_found_by_the_alias_of_a_folder_above(self):
        top = self.separate("long-folder-name/gitmetadata")
        os.symlink(top / "long-folder-name", top / "LONG-F~1", target_is_directory=True)
        message = self.delivered({"LONG-F~1/gitmetadata/config": b"x", "b": b"y"})
        with self.no_network():
            self.refuses("unsafe_path", "inside the git folder", message, cwd=top, into=".")

    def test_a_folder_that_only_looks_like_the_git_one_is_not_it(self):
        top = self.separate("gitmetadata")
        (top / "GITMET~2").mkdir()
        message = self.delivered({"GITMET~2/a": b"x", "gitmetadata2/b": b"y"})
        self.assertEqual(self.statuses(self.fetch(message, cwd=top, into=".")),
                         {"GITMET~2/a": "written", "gitmetadata2/b": "written"})

    @unittest.skipUnless(sys.platform == "win32", "los nombres cortos 8.3 son de Windows")
    def test_the_real_short_name_of_the_git_folder_on_windows(self):
        import ctypes
        top = self.separate("gitmetadata")
        buffer = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetShortPathNameW(str(top / "gitmetadata"), buffer, len(buffer))
        short = Path(buffer.value).name
        if not short or short.casefold() == "gitmetadata":
            self.skipTest("este disco no crea nombres cortos 8.3")
        message = self.delivered({f"{short}/hooks/pre-commit": b"x", "b": b"y"})
        with self.no_network():
            self.refuses("unsafe_path", "inside the git folder", message, cwd=top, into=".")

    @unittest.skipIf(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0, "permisos de POSIX, sin root")
    def test_a_folder_that_cannot_be_read_is_an_error_and_nothing_is_written(self):
        closed = self.top / "in" / "closed"
        closed.mkdir(parents=True)
        (self.top / "in").chmod(0)
        self.addCleanup((self.top / "in").chmod, 0o755)
        with self.no_network(), self.assertRaises(GvsdError) as caught:
            fetch.fetch(self.delivered({"closed/a": b"x", "b": b"y"}), self.top, "in")
        self.assertEqual(caught.exception.code, "git")
        self.assertIn("Permission denied", caught.exception.message)
        (self.top / "in").chmod(0o755)
        self.assertEqual(snapshot(self.top), {"in": None, "in/closed": None})


class PathsTest(FetchTestCase):
    def test_the_common_folder_of_the_whole_delivery_is_dropped_also_with_a_piece(self):
        files = {"e/t/73/a": b"a", "e/t/73/b": b"b", "e/t/c": b"c"}
        message = self.delivered(files, {"e/t/73/a": {"piece": "73"}, "e/t/73/b": {"piece": "73"}})
        self.assertEqual(self.statuses(self.fetch(message, pieces=["73", "73"])),
                         {"in/73/a": "written", "in/73/b": "written"})
        self.assertEqual(self.statuses(self.fetch(message)),
                         {"in/73/a": "same", "in/73/b": "same", "in/c": "written"})
        self.assertEqual(self.statuses(self.fetch(self.delivered({"x/y/one": b"1"}), into="o")), {"o/one": "written"})

    def test_common_depth(self):
        for paths, depth in ((["a"], 0), (["a/b"], 1), (["a/b", "ab/c"], 0), (["a/b", "a/c/d"], 1),
                             (["a/b/c", "a/b/d"], 2), (["a/x", "A/y"], 0), (["r", "a/b"], 0)):
            with self.subTest(paths=paths):
                self.assertEqual(fetch._common_depth(paths), depth)

    def test_a_piece_without_files_is_a_usage_error(self):
        message = self.delivered({"a": b"a"}, {"a": {"piece": "73"}})
        with self.no_network():
            self.assertIn("pieces with files: 73", self.refuses("usage", "'74'", message, pieces=["73", "74"]))

    def test_the_paths_of_the_whole_delivery_are_checked_before_the_network(self):
        for path, why in (("../x", "relative"), ("e/aux.svg", "reserved"), ("e/OK", "same file")):
            with self.subTest(path=path), self.no_network():
                message = self.message([entry("e/ok", b"", piece="73"), entry(path, b"")], "1" * 40)
                self.refuses("unsafe_path", why, message, pieces=["73"])

    def test_folders_that_differ_only_in_case_are_not_a_clash(self):
        self.assertEqual(self.statuses(self.fetch(self.delivered({"A/x": b"1", "a/y": b"2"}))),
                         {"in/A/x": "written", "in/a/y": "written"})

    @LINKS
    def test_links_in_the_way_are_never_followed(self):
        message = self.delivered({"s/a": b"new", "b": b"b"})
        away = self.root / "away"
        away.mkdir()
        (away / "a").write_bytes(b"mine")
        (self.top / "in").mkdir()
        os.symlink(away, self.top / "in" / "s", target_is_directory=True)
        self.refuses("unsafe_path", "in/s is a link", message, force=True)
        os.unlink(self.top / "in" / "s")
        (self.top / "in" / "s").mkdir()
        for target in (away / "a", away / "missing"):
            with self.subTest(target=target.name):
                os.symlink(target, self.top / "in" / "s" / "a")
                self.refuses("unsafe_path", "in/s/a is a link", message, force=True)
                os.unlink(self.top / "in" / "s" / "a")
        self.assertEqual(snapshot(away), {"a": b"mine"})


class ExistsTest(FetchTestCase):
    def test_repeating_changes_nothing(self):
        message = self.delivered({"e/a": b"a", "e/s/b": b"b"})
        self.fetch(message)
        target = self.top / "in" / "a"
        os.utime(target, ns=(10 ** 18, 10 ** 18))
        self.assertEqual(self.statuses(self.fetch(message)), {"in/a": "same", "in/s/b": "same"})
        self.assertEqual(self.statuses(self.fetch(message, force=True)), {"in/a": "same", "in/s/b": "same"})
        self.assertEqual(target.stat().st_mtime_ns, 10 ** 18)

    def test_different_files_are_listed_and_only_force_replaces_them(self):
        message = self.delivered({"a": b"aa", "b": b"bb", "c": b"cc", "d": b"dd"})
        (self.top / "in").mkdir()
        for name, data in (("a", b"AA"), ("b", b"longer"), ("c", b"cc")):
            (self.top / "in" / name).write_bytes(data)
        with self.no_network():
            said = self.refuses("exists", "in/a, in/b; --force", message)
        self.assertNotIn("in/c", said)
        self.assertEqual(self.statuses(self.fetch(message, force=True)),
                         {"in/a": "replaced", "in/b": "replaced", "in/c": "same", "in/d": "written"})
        self.assertEqual(snapshot(self.top / "in"), {"a": b"aa", "b": b"bb", "c": b"cc", "d": b"dd"})

    @unittest.skipIf(sys.platform == "win32", "los permisos son de POSIX")
    def test_a_replaced_file_keeps_its_permissions(self):
        message = self.delivered({"private": b"new", "tool": b"new", "fixed": b"new"})
        modes = {"private": 0o600, "tool": 0o755, "fixed": 0o444}
        for name, mode in modes.items():
            (self.top / name).write_bytes(b"old")
            (self.top / name).chmod(mode)
        self.fetch(message, into=".", force=True)
        for name, mode in modes.items():
            with self.subTest(name=name):
                self.assertEqual((self.top / name).read_bytes(), b"new")
                self.assertEqual(stat.S_IMODE((self.top / name).stat().st_mode), mode)

    def test_a_folder_for_a_file_and_a_file_for_a_folder_also_with_force(self):
        message = self.delivered({"a": b"a", "s/b": b"b"})
        (self.top / "in" / "a").mkdir(parents=True)
        (self.top / "in" / "s").write_bytes(b"file")
        (self.top / "plain").write_bytes(b"file")
        for force in (False, True):
            with self.subTest(force=force), self.no_network():
                said = self.refuses("exists", "in/a (not a file)", message, force=force)
                self.assertIn("in/s (not a folder)", said)
                self.refuses("exists", "plain (not a folder)", message, into="plain", force=force)

    def test_a_file_that_changes_during_the_download_is_seen(self):
        message = self.delivered({"a": b"a", "b": b"b"})
        (self.top / "a").write_bytes(b"a")  # igual al empezar, otro al acabar la descarga
        real = fetch._bring

        def late(*args):
            (self.top / "a").write_bytes(b"mine")
            return real(*args)
        with mock.patch.object(fetch, "_bring", late), self.assertRaises(GvsdError) as caught:
            fetch.fetch(message, self.top, ".")
        self.assertEqual(caught.exception.code, "exists")
        self.assertIn("already there with other content: a;", caught.exception.message)
        self.assertEqual(snapshot(self.top), {"a": b"mine"})


@unittest.skipIf(sys.platform == "win32", "los permisos son de POSIX")
class PrivateTest(FetchTestCase):
    """Con `--force`, ni el contenido nuevo ni la copia del viejo se pueden leer un momento con los permisos del umask."""

    NEW, OLD = "0" * 16, "1" * 16  # el temporal del contenido nuevo y la copia de seguridad del viejo

    def replaced(self, mode, umask=0):
        """Sustituye un archivo `mode` con ese umask; los permisos de cada temporal vistos en cada línea que corre."""
        previous = os.umask(umask)
        self.addCleanup(os.umask, previous)
        target = self.top / "f"
        target.unlink(missing_ok=True)
        target.write_bytes(b"old")
        target.chmod(mode)
        message = self.delivered({"f": b"new"})
        seen = {self.NEW: [], self.OLD: []}

        def trace(frame, event, _):
            if frame.f_code.co_filename not in (fetch.__file__, shutil.__file__):
                return None
            for name, modes in seen.items():
                with contextlib.suppress(FileNotFoundError):
                    found = stat.S_IMODE(os.lstat(self.top / f".gvsd-{name}.tmp").st_mode)
                    if modes[-1:] != [found]:
                        modes.append(found)
            return trace
        tracer = sys.gettrace()
        with mock.patch.object(fetch.secrets, "token_hex", side_effect=[self.NEW, self.OLD]):
            sys.settrace(trace)
            try:
                document = self.fetch(message, into=".", force=True)
            finally:
                sys.settrace(tracer)
        self.assertEqual(self.statuses(document), {"f": "replaced"})
        self.assertEqual((target.read_bytes(), stat.S_IMODE(target.stat().st_mode)), (b"new", mode))
        self.assertEqual(snapshot(self.top), {"f": b"new"})
        return seen

    def test_the_backup_of_a_private_file_is_never_open_to_others(self):
        for umask in (0o000, 0o022, 0o077):
            with self.subTest(umask=oct(umask)):
                self.assertEqual(self.replaced(0o600, umask)[self.OLD], [0o600])

    def test_the_new_content_of_a_private_file_is_never_open_to_others(self):
        for umask in (0o000, 0o022, 0o077):
            with self.subTest(umask=oct(umask)):
                self.assertEqual(self.replaced(0o600, umask)[self.NEW], [0o600])

    def test_other_permissions_are_set_on_a_file_that_was_born_private(self):
        for mode in (0o644, 0o640, 0o755, 0o444, 0o400):
            with self.subTest(mode=oct(mode)):
                self.assertEqual(self.replaced(mode), {self.NEW: [0o600, mode], self.OLD: [0o600, mode]})

    def test_a_new_file_has_the_permissions_of_the_umask(self):
        previous = os.umask(0)
        self.addCleanup(os.umask, previous)
        message = self.delivered({"a": b"x"})
        for umask, mode in ((0o000, 0o666), (0o022, 0o644), (0o077, 0o600)):
            with self.subTest(umask=oct(umask)):
                os.umask(umask)
                self.fetch(message, into=oct(umask))
                self.assertEqual(stat.S_IMODE((self.top / oct(umask) / "a").stat().st_mode), mode)

    def test_the_backup_keeps_the_content_permissions_and_dates(self):
        target, backup = self.top / "f", self.top / "copy"
        target.write_bytes(BINARY)
        target.chmod(0o640)
        os.utime(target, ns=(10 ** 18, 10 ** 18))
        fetch._back_up(target, backup)
        found = backup.stat()
        self.assertEqual((backup.read_bytes(), stat.S_IMODE(found.st_mode), found.st_mtime_ns),
                         (BINARY, 0o640, 10 ** 18))

    def test_the_backup_never_writes_on_something_that_is_already_there(self):
        target, backup, away = self.top / "f", self.top / "copy", self.top / "away"
        target.write_bytes(b"secret")
        away.write_bytes(b"mine")
        for put in (lambda: backup.write_bytes(b"mine"), lambda: os.symlink(away, backup)):
            put()
            with self.assertRaises(FileExistsError):
                fetch._back_up(target, backup)
            self.assertEqual((backup.read_bytes(), away.read_bytes()), (b"mine", b"mine"))
            backup.unlink()

    def test_a_link_or_a_pipe_that_appears_at_the_last_moment_is_not_read(self):
        away, backup = self.top / "away", self.top / "copy"
        away.write_bytes(b"secret")
        os.symlink(away, self.top / "link")
        fetch._back_up(self.top / "link", backup)
        self.assertEqual(os.readlink(backup), str(away))
        backup.unlink()
        os.mkfifo(self.top / "pipe")
        with self.assertRaisesRegex(shutil.SpecialFileError, "named pipe"):
            fetch._back_up(self.top / "pipe", backup)

    def test_the_other_name_of_a_hard_link_keeps_its_content(self):
        (self.top / "f").write_bytes(b"old")
        os.link(self.top / "f", self.top / "other")
        self.fetch(self.delivered({"f": b"new"}), into=".", force=True)
        self.assertEqual(snapshot(self.top), {"f": b"new", "other": b"old"})


class UndoTest(FetchTestCase):
    """Un fallo en cualquier paso de la escritura deja el checkout como estaba."""

    def setUp(self):
        super().setUp()
        self.files = {"a": b"new a", "b": b"new b", "s/t/c": b"new c", "z": b"new z"}
        self.files_message = self.delivered(self.files)
        (self.top / "in").mkdir()
        (self.top / "in" / "b").write_bytes(b"old b")
        (self.top / "in" / "z").write_bytes(b"old z")

    def failing(self, module, name, nth, error, after=False):
        """`module.name` lanza `error` en su llamada `nth`, antes o después de hacer su trabajo."""
        real, calls = getattr(module, name), []

        def call(*args, **kwargs):
            calls.append(args)
            if len(calls) != nth:
                return real(*args, **kwargs)
            if after:
                real(*args, **kwargs)
            raise error
        return mock.patch.object(module, name, call)

    def test_every_replace_that_fails_is_undone(self):
        for nth in range(1, 5):
            with self.subTest(nth=nth), self.failing(fetch.os, "replace", nth, OSError("disk full")):
                self.refuses("git", "disk full; nothing was changed", self.files_message, force=True)

    def test_a_copy_that_fails_is_undone(self):
        for nth in range(1, 7):  # cuatro archivos y las copias de los dos que se sustituyen
            for after in (False, True):
                with self.subTest(nth=nth, after=after), \
                        self.failing(fetch, "_copy", nth, OSError("disk full"), after):
                    self.refuses("git", "disk full", self.files_message, force=True)

    def test_ctrl_c_is_undone_in_every_step(self):
        before = snapshot(self.top)
        handler = signal.getsignal(signal.SIGINT)
        steps = [(fetch, "_bring", 1), (fetch, "_copy", 2), (fetch, "_copy", 3), (fetch, "_back_up", 1),
                 (fetch.shutil, "copystat", 1), (fetch, "_make_folders", 3)]
        steps += [(fetch.os, "replace", nth) for nth in range(1, 5)]
        for module, name, nth in steps:
            for after in (False, True):
                with self.subTest(step=name, nth=nth, after=after):
                    with self.failing(module, name, nth, KeyboardInterrupt(), after), \
                            self.assertRaises(KeyboardInterrupt):
                        fetch.fetch(self.files_message, self.top, "in", force=True)
                    self.assertEqual(snapshot(self.top), before)
                    self.assertEqual(list(self.tmp.iterdir()), [])
        self.assertIs(signal.getsignal(signal.SIGINT), handler)

    @unittest.skipIf(sys.platform == "win32", "entre `open` y su `with`, Windows no deja borrar el archivo abierto")
    def test_a_real_ctrl_c_in_any_line_undoes_it_all_or_leaves_it_all_done(self):
        blobs = self.root / "blobs"
        blobs.mkdir()
        for name in self.files:
            (blobs / name.replace("/", "-")).write_bytes(self.files[name])
        folder = self.top / "in"
        before, after = snapshot(folder), {**self.files, "s": None, "s/t": None}
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        tracer = sys.gettrace()
        self.addCleanup(sys.settrace, tracer)
        quiet = warnings.catch_warnings()  # un Ctrl-C entre `open` y su `with` deja el cierre al recolector
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        warnings.simplefilter("ignore", ResourceWarning)
        outcomes, point, fired = set(), 0, True
        while fired:
            point, fired, seen = point + 1, None, 0

            def trace(frame, event, _):
                nonlocal seen, fired
                if frame.f_code.co_filename != fetch.__file__:
                    return None
                if event == "line":
                    seen += 1
                    if seen == point:
                        fired = (frame.f_code.co_name, frame.f_lineno)
                        signal.raise_signal(signal.SIGINT)
                return trace
            items = [fetch._Item({"path": name}, folder / name, "replaced" if name in before else "written")
                     for name in self.files]
            pending = [(item, blobs / item.path.replace("/", "-")) for item in items]
            sys.settrace(trace)
            try:
                fetch._write(pending, self.top)
            except KeyboardInterrupt:
                pass
            finally:
                sys.settrace(tracer)
            now = snapshot(folder)
            self.assertIn(now, (before, after), fired)
            outcomes.add(now == after)
            shutil.rmtree(folder)
            folder.mkdir()
            for name, data in before.items():
                (folder / name).write_bytes(data)
        self.assertEqual(outcomes, {False, True})
        self.assertGreater(point, 100)

    def test_a_ctrl_c_right_after_the_cleanup_leaves_it_all_done(self):
        real, uses = fetch._uninterrupted, []

        @contextlib.contextmanager
        def uninterrupted():
            uses.append(1)
            with real():
                yield
            if len(uses) == 1:  # ya sin las copias de lo sustituido: no hay con qué deshacer
                raise KeyboardInterrupt
        with mock.patch.object(fetch, "_uninterrupted", uninterrupted), self.assertRaises(KeyboardInterrupt):
            fetch.fetch(self.files_message, self.top, "in", force=True)
        self.assertEqual(snapshot(self.top / "in"), {**self.files, "s": None, "s/t": None})

    def test_a_file_that_appears_at_the_last_moment_is_not_replaced(self):
        real = fetch._copy

        def copy(source, temp, mode):
            real(source, temp, mode)
            if temp.parent.name == "t":
                (self.top / "in" / "a").write_bytes(b"mine")
        with mock.patch.object(fetch, "_copy", copy), self.assertRaises(GvsdError) as caught:
            fetch.fetch(self.files_message, self.top, "in", force=True)
        self.assertEqual((caught.exception.code, "appeared" in caught.exception.message), ("exists", True))
        self.assertEqual(snapshot(self.top / "in"), {"a": b"mine", "b": b"old b", "z": b"old z"})

    def test_what_cannot_be_put_back_is_said_and_its_copy_stays(self):
        real, calls = os.replace, []

        def replace(source, target):
            calls.append(target)
            if len(calls) >= 4:  # la última sustitución y, al deshacer, la vuelta de `b`
                raise OSError("no")
            return real(source, target)
        with mock.patch.object(fetch.os, "replace", replace), self.assertRaises(GvsdError) as caught:
            fetch.fetch(self.files_message, self.top, "in", force=True)
        self.assertEqual(caught.exception.code, "git")
        self.assertIn("could not undo it all: the previous content of", caught.exception.message)
        [copy] = (self.top / "in").glob(".gvsd-*.tmp")
        self.assertIn(str(copy), caught.exception.message)
        self.assertEqual((copy.read_bytes(), (self.top / "in" / "z").read_bytes()), (b"old b", b"old z"))

    def test_success_leaves_no_temporary_files(self):
        self.fetch(self.files_message, force=True)
        self.assertEqual({path: data for path, data in snapshot(self.top / "in").items() if data is not None}, self.files)


class FetchCliTest(MessagesTestCase):
    """De punta a punta: `send`, `deliver --commit` y `fetch`, con el Repo de datos."""

    FILES = {"e/73.png": BINARY, "e/74/a.txt": CRLF}

    def setUp(self):
        super().setUp()
        (self.grun / "p.json").write_text(json.dumps([{"key": k, "description": "x"} for k in ("73", "74")]))
        self.id = self.send("--pieces-file", "p.json", type="activo")["message"]
        self.sha = commit_files(self.gart_tags, self.FILES)

    def deliver(self):
        self.step("ack", self.id, self.gart)
        self.step("accept", self.id, self.gart, "--person")
        code = self.work("gart-code", "https://github.com/acme/gart")  # el alias lleva su `origin` al remoto local
        self.step("deliver", self.id, code, "--repo", "gart", "--commit", self.sha, "--piece", "73=e/73.png",
                  "--candidate", "74=e/74")

    def test_the_files_arrive_and_no_event_is_written(self):
        self.deliver()
        short = ids.short_id("request", self.id)
        document = self.succeeds("fetch", short, "--into", "src", "--piece", "74", cwd=self.grun)
        self.assertEqual(document, {"id": self.id, "commit": self.sha, "into": "src", "files": [
            {"path": "e/74/a.txt", "to": "src/74/a.txt", "status": "written", "piece": "74", "candidate": True}]})
        code, out, err = self.run_cli("fetch", short, "--into", "src", "--repo", "grun", cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, f"gvsd: {short} fetched from acme/gart (commit {self.sha[:7]}) into src: 1 written, "
                              f"0 replaced, 1 already there\n  written   src/73.png  [piece 73]\n"
                              f"  same      src/74/a.txt  [candidate of 74]\n")
        self.assertEqual((self.grun / "src" / "73.png").read_bytes(), BINARY)
        self.assertEqual((self.grun / "src" / "74" / "a.txt").read_bytes(), CRLF)
        self.assert_no_commit()
        self.assertEqual(self.state(self.id), "delivered")

        (self.grun / "src" / "73.png").write_bytes(b"mine")
        self.assertIn("src/73.png", self.error("exists", "fetch", short, "--into", "src", cwd=self.grun))
        again = self.succeeds("fetch", short, "--into", "src", "--force", cwd=self.grun)
        self.assertEqual([file["status"] for file in again["files"]], ["replaced", "same"])

        self.assertIn("checkout of acme/galivelop-grun",
                      self.error("not_in_repo", "fetch", short, "--into", "x", "--repo", "grun", cwd=self.gart))
        self.error("not_in_repo", "fetch", short, "--into", "x", "--repo", "grun", cwd=self.root)
        self.assertIn("not for acme/gart",
                      self.error("not_in_repo", "fetch", short, "--into", "x", "--repo", "gart", cwd=self.grun))
        self.assertIn("--into", self.error("usage", "fetch", short, cwd=self.grun))
        self.error("unknown_message", "fetch", "ZZZZZZ", "--into", "x", cwd=self.grun)

    def test_a_request_that_is_not_delivered(self):
        self.assertIn("is open, not delivered",
                      self.error("not_available", "fetch", self.id, "--into", "x", cwd=self.grun))

    def test_a_user_of_the_origin_that_is_also_a_folder_does_not_change_the_paths(self):
        self.FILES = {"e/73.png": BINARY, "e/someones/b.txt": b"b"}
        self.sha = commit_files(self.gart_tags, self.FILES)
        self.step("ack", self.id, self.gart)
        self.step("accept", self.id, self.gart, "--person")
        code = self.work("gart-code", "https://github.com/acme/gart")
        self.step("deliver", self.id, code, "--repo", "gart", "--commit", self.sha, "--piece", "73=e/73.png",
                  "--piece", "74=e/someones")
        git.run("remote", "set-url", "origin", "https://someones@github.com/acme/galivelop-grun", cwd=self.grun)  # gw-allow-private: URL de ejemplo
        git.run("config", "--global", "--add", f"url.{Path(self.gart_tags).as_posix()}.insteadOf",
                "https://someones@github.com/acme/gart")  # gw-allow-private: URL de ejemplo
        document = self.succeeds("fetch", self.id, "--into", "someones", "--piece", "74", cwd=self.grun)
        self.assertEqual((document["into"], document["files"]), ("someones", [
            {"path": "e/someones/b.txt", "to": "someones/someones/b.txt", "status": "written", "piece": "74"}]))
        self.assertTrue((self.grun / document["files"][0]["to"]).is_file())
        code, out, err = self.run_cli("fetch", self.id, "--into", "someones", "--piece", "74", cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(" into someones: 0 written", out)
        self.assertIn("  same      someones/someones/b.txt  [piece 74]\n", out)
        real = git.run  # un error, en cambio, se sigue tapando

        def run(*args, **options):
            return git.GitResult(128, "", "fatal: no user someones") if "--depth=1" in args else real(*args, **options)
        with mock.patch.object(fetch.git, "run", run):
            said = self.error("not_available", "fetch", self.id, "--into", "x", cwd=self.grun)
        self.assertIn("no user ***", said)
        self.assertNotIn("someones", said)

    def test_only_the_paths_of_a_fetch_escape_the_redactor(self):
        redact = cli.Redactor()
        redact.learn("https://someones@github.com/acme/gart")  # gw-allow-private: URL de ejemplo
        self.assertEqual(cli._redacted({"to": "a/someones", "b": [fetch.Verbatim("someones"), "someones"]}, redact),
                         {"to": "a/***", "b": ["someones", "***"]})

    def test_the_credentials_of_the_origin_are_never_shown(self):
        self.deliver()
        git.run("remote", "set-url", "origin", "https://someone:s3cretpass@nowhere.invalid/acme/galivelop-grun",  # gw-allow-private: URL de ejemplo
                cwd=self.grun)
        stderr = git.GitResult(128, "", "fatal: cannot use s3cretpass")  # suelta, sin su URL
        real = git.run

        def run(*args, **options):
            if "--depth=1" in args:
                self.assertEqual(args[-1], self.sha)
                url = "https://someone:s3cretpass@nowhere.invalid/acme/gart"  # gw-allow-private: URL de ejemplo
                self.assertIn(f"remote.{args[-2]}.url={url}", options["config"])
                return stderr
            return real(*args, **options)
        with mock.patch.object(fetch.git, "run", run):
            said = self.error("not_available", "fetch", self.id, "--into", "x", cwd=self.grun)
        self.assertNotIn("s3cretpass", said)
        self.assertIn("***", said)


if __name__ == "__main__":
    unittest.main()
