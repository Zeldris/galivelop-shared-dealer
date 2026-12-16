import hashlib
import io
import json
import os
import subprocess
import unittest
from unittest import mock

from gvsd.errors import GvsdError
from gvsd import cli, delivery, git, home, ids, lock, schemas
from tests.test_cli_messages import SHORT, MessagesTestCase
from tests.test_versions import hanging, recording

CODE_ORIGIN = "https://github.com/acme/gart"  # lo que `gart_tags` hace de remoto: ahí vive su código


class DeliveryTestCase(MessagesTestCase):
    """Además, un checkout del código de `gart` (el Destino) con su `origin` llevado al remoto local `gart_tags`."""

    def setUp(self):
        super().setUp()
        self.code = self.work("gart-code", CODE_ORIGIN)
        git.run("checkout", "-q", "-b", "main", cwd=self.code)
        git.run("config", "user.name", "t", cwd=self.code)
        git.run("config", "user.email", "t@invalid", cwd=self.code)
        self.pushed_sha = self.commit("pushed.txt")
        git.run("push", "-q", "origin", "main", cwd=self.code)
        self.local_sha = self.commit("local.txt")

    def commit(self, name):
        (self.code / name).write_text(name)
        git.run("add", name, cwd=self.code)
        git.run("commit", "-q", "-m", name, cwd=self.code)
        return git.run("rev-parse", "HEAD", cwd=self.code).stdout.strip()

    def deliver_args(self, message, *extra):
        return ("deliver", message, "--repo", "gart", *extra)

    def not_pushed(self, text, *args):
        code, out, err = self.run_cli(*args, "--json", cwd=self.code)
        self.assertEqual((code, err), (1, ""), out)
        error = json.loads(out)["error"]
        self.assertEqual(error["code"], "not_pushed", error["message"])
        self.assertIn(text, error["message"])
        self.assert_no_commit()

    def publish(self, tag):
        """Una etiqueta en el remoto de `gart`, la que lee `grun` cuando espera su versión."""
        git.run("tag", tag, self.pushed_sha, cwd=self.code)
        git.run("push", "-q", "origin", tag, cwd=self.code)


class DeliverTest(DeliveryTestCase):
    def test_commit_json_document_and_event(self):
        message = self.accepted()
        document = self.succeeds(*self.deliver_args(message, "--commit", self.pushed_sha[:7]), cwd=self.code)
        self.assert_one_commit()
        self.assertEqual(set(document), {"message", "short", "event", "event_id", "status", "commit", "attempts"})
        self.assertEqual((document["message"], document["event"], document["status"]), (message, "deliver", "delivered"))
        self.assertEqual(document["commit"], self.remote_head())
        event = [e for e in self.events() if e["id"] == document["event_id"]][0]
        self.assertEqual(schemas.validate(event), [])
        self.assertEqual((event["repo"], event["data"]), ("acme/gart", {"delivery": {"commit": self.pushed_sha}}))
        self.assertEqual(self.state(message), "delivered")
        self.assertEqual(self.result().messages[message].delivery, {"commit": self.pushed_sha})
        self.assertEqual(self.subject(), f"deliver {document['short']}")

    def subject(self):
        return git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()

    def test_text_output_and_the_cycle_closes(self):
        message = self.accepted()
        code, out, err = self.run_cli(*self.deliver_args(message, "--commit", self.pushed_sha), cwd=self.code)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, rf"^gvsd: {SHORT} deliver written \(now delivered, commit [0-9a-f]{{7}}\)\n$")
        self.pushed += 1
        self.assertEqual(self.step("close", message, self.grun)["status"], "closed")

    def test_file_in_the_default_branch(self):
        message = self.accepted()
        document = self.succeeds(*self.deliver_args(message, "--file", "./pushed.txt"), cwd=self.code)
        self.assert_one_commit()
        self.assertEqual(document["status"], "delivered")
        self.assertEqual(self.result().messages[message].delivery, {"file": "pushed.txt"})

    def test_version_is_not_checked_and_warns_when_not_announced(self):
        message = self.accepted()
        code, out, err = self.run_cli(*self.deliver_args(message, "--version", "0.4", "--json"), cwd=self.gart)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["status"], "delivered")
        self.assertRegex(err, r"^gvsd: warning: acme/gart has not announced version 0\.4 yet .*announce 0\.4.*\n$")
        self.assertEqual(self.result().messages[message].delivery, {"version": "0.4"})
        self.assert_one_commit()

    def test_version_already_announced_does_not_warn(self):
        message = self.accepted()
        self.succeeds("announce", "0.4", "--repo", "gart", cwd=self.gart)
        self.pushed += 1
        code, out, err = self.run_cli(*self.deliver_args(message, "--version", "0.4.0"), cwd=self.gart)
        self.assertEqual((code, err), (0, ""))

    def test_without_repo_a_rewritten_origin_is_not_in_repo(self):
        # `git remote get-url` aplica los `insteadOf` y el origin del checkout se reescribe: sin --repo, `not_in_repo`.
        message = self.accepted()
        self.error("not_in_repo", "deliver", message, "--commit", self.pushed_sha, cwd=self.code)
        self.assert_no_commit()

    def test_commit_only_in_local_is_not_pushed(self):
        message = self.accepted()
        self.not_pushed("not on any branch of origin", *self.deliver_args(message, "--commit", self.local_sha[:8]))
        self.not_pushed("not a commit", *self.deliver_args(message, "--commit", "deadbeef"))
        self.assertEqual(self.state(message), "accepted")

    def test_file_outside_the_remote_branch_is_not_pushed(self):
        message = self.accepted()
        self.not_pushed("local.txt is not in the default branch", *self.deliver_args(message, "--file", "local.txt"))
        self.not_pushed("nothing.txt", *self.deliver_args(message, "--file", "nothing.txt"))

    def test_text_error_of_a_commit_that_is_not_pushed(self):
        message = self.accepted()
        code, out, err = self.run_cli(*self.deliver_args(message, "--commit", self.local_sha), cwd=self.code)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("gvsd: error [not_pushed]: commit", err)
        self.assert_no_commit()

    def test_not_allowed_comes_from_the_core_before_git_is_touched(self):
        opened = self.send()["message"]
        with mock.patch.object(delivery.Checker, "_fetch", side_effect=AssertionError("git was used")):
            args = self.deliver_args(opened, "--commit", self.pushed_sha)
            self.refused("invalid_transition", *args, cwd=self.code)
            self.refused("wrong_repo", "deliver", opened, "--repo", "grun", "--version", "0.4", cwd=self.grun)
            done = self.delivered()
            self.refused("invalid_transition", *self.deliver_args(done, "--version", "1"),
                         cwd=self.gart)

    def test_the_folder_is_not_a_checkout_of_the_destination(self):
        message = self.accepted()
        message_text = self.error("not_in_repo", *self.deliver_args(message, "--commit", self.pushed_sha), cwd=self.grun)
        self.assertIn("checkout of acme/gart", message_text)
        self.assertIn("checkout of acme/galivelop-grun", message_text)
        self.error("not_in_repo", *self.deliver_args(message, "--file", "x"), cwd=self.root)
        self.assert_no_commit()

    def test_with_repo_outside_a_checkout_it_says_to_run_from_the_destination(self):
        message = self.accepted()
        for what in (("--commit", self.pushed_sha), ("--file", "x")):
            with self.subTest(what=what[0]):
                said = self.error("not_in_repo", *self.deliver_args(message, *what), cwd=self.root)
                self.assertIn("run `deliver` from a checkout of the destination", said)
                self.assertNotIn("pass --repo", said)
        self.assert_no_commit()

    def test_usage_errors(self):
        message = self.accepted()
        cases = [(), ("--commit", "abcdef1", "--version", "1"), ("--commit", "HEAD"), ("--commit", "--all"),
                 ("--version", "v0.4"), ("--file", "../x"), ("--file", "/etc/passwd")]
        for extra in cases:
            with self.subTest(extra=extra):
                self.error("usage", *self.deliver_args(message, *extra), cwd=self.code)
        self.error("usage", "deliver", "--repo", "gart", "--version", "1", cwd=self.code)  # sin id
        self.error("unknown_message", *self.deliver_args("ZZZZZZ", "--version", "1"), cwd=self.code)
        self.error("unknown_repo", "deliver", message, "--repo", "acme/new", "--version", "1", cwd=self.code)
        self.assert_no_commit()

    def test_a_fetch_that_times_out_is_a_network_error_and_writes_nothing(self):
        message = self.accepted()
        with hanging("fetch"):
            text = self.error("network", *self.deliver_args(message, "--commit", self.pushed_sha), cwd=self.code)
        self.assertIn("timed out", text)
        self.assert_no_commit()
        self.assertEqual(self.state(message), "accepted")


class NetworkOutsideTheLockTest(DeliveryTestCase):
    """La red de una escritura (`git fetch` de la Entrega, `ls-remote --tags`) corre antes del candado y una vez."""

    def setUp(self):
        super().setUp()
        self.lock_file = home.clone_path(self.root / "gvsd", self.remote)
        self.lock_file = self.lock_file.with_name(self.lock_file.name + ".lock")
        self.seen = []  # (clase de orden, ¿candado tomado?)
        self.once = None

    def held(self):
        try:
            with lock.file_lock(self.lock_file, 0):
                return False
        except GvsdError:
            return True

    def popen(self, args, *positional, **options):
        real = self.real_popen
        kind = None
        if "--prune" in args:
            kind = "fetch"
        elif "--tags" in args and "ls-remote" in args:
            kind = "tags"
        elif "push" in args:
            kind = "push"
        if kind:
            self.seen.append((kind, self.held()))
        if kind == "push" and self.once:
            hook, self.once = self.once, None
            hook()
        return real(args, *positional, **options)

    def patched(self):
        self.real_popen = subprocess.Popen
        return mock.patch("gvsd.git.subprocess.Popen", self.popen)

    def waiting_elsewhere(self):
        """Una Petición que espera `gart@9`: leer las etiquetas de `gart` hace falta en cada escritura."""
        self.send("--wait", "gart@9")
        return self.accepted()

    def test_no_fetch_and_no_ls_remote_runs_while_the_lock_is_held(self):
        message = self.waiting_elsewhere()
        with self.patched():
            self.succeeds(*self.deliver_args(message, "--commit", self.pushed_sha), cwd=self.code)
        self.pushed += 1
        kinds = [kind for kind, _ in self.seen]
        self.assertEqual((kinds.count("fetch"), kinds.count("tags")), (1, 1), self.seen)
        self.assertEqual([held for kind, held in self.seen if kind in ("fetch", "tags")], [False, False])
        self.assertEqual([held for kind, held in self.seen if kind == "push"], [True])  # la sonda sí ve el candado

    def test_a_rejected_push_retries_without_repeating_the_network(self):
        message = self.waiting_elsewhere()

        def other_writes():
            env = {"GVSD_HOME": str(self.root / "other"), "HOME": str(self.root)}
            out, err = io.StringIO(), io.StringIO()
            code = cli.main(["notify", "gart", "--title", "Other", "--data", self.remote, "--json"], env=env,
                            cwd=self.grun, query=self.query, gh=self.gh, stdout=out, stderr=err)
            self.assertEqual(code, 0, out.getvalue() + err.getvalue())

        self.once = other_writes
        with self.patched():
            document = self.succeeds(*self.deliver_args(message, "--commit", self.pushed_sha), cwd=self.code)
        self.pushed += 2
        self.assertEqual(document["attempts"], 2)
        kinds = [kind for kind, _ in self.seen if kind != "push"]
        self.assertEqual(sorted(kinds), ["fetch", "tags"], self.seen)

    def test_a_delivery_the_core_refuses_still_reports_not_allowed_without_git(self):
        opened = self.send()["message"]
        with self.patched():
            self.refused("invalid_transition", *self.deliver_args(opened, "--commit", self.pushed_sha), cwd=self.code)
        self.assertEqual([kind for kind, _ in self.seen], [])


class AnnounceTest(DeliveryTestCase):
    def test_json_document_and_event(self):
        document = self.succeeds("announce", "0.4", "--repo", "gart", cwd=self.gart)
        self.assert_one_commit()
        self.assertEqual(set(document), {"message", "short", "event", "event_id", "status", "commit", "attempts"})
        self.assertRegex(document["short"], r"^N-[0-9a-z]{6}$")
        self.assertEqual(document["short"], ids.short_id("announcement", document["message"]))
        self.assertEqual((document["event"], document["status"], document["attempts"]), ("created", "published", 1))
        self.assertEqual(document["commit"], self.remote_head())
        [event] = self.events()
        self.assertEqual(schemas.validate(event), [])
        self.assertEqual((event["repo"], event["actor"]), ("acme/gart", {"kind": "agent", "via": "gvsd-cli"}))
        self.assertEqual(event["data"], {"channel": "announcement", "title": "gart 0.4", "version": "0.4"})
        self.assertEqual(git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip(),
                         f"announcement {document['short']} acme/gart 0.4")

    def test_title_body_and_text_output(self):
        code, out, err = self.run_cli("announce", "1.2.3", "--title", "Big one", "--body", " Notes ", cwd=self.gart)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, rf"^gvsd: N-[0-9a-z]{{6}} announced version 1\.2\.3 \(commit [0-9a-f]{{7}}\)\n$")
        [event] = self.events()
        self.assertEqual(event["data"], {"channel": "announcement", "title": "Big one", "version": "1.2.3",
                                         "body": "Notes"})

    def test_the_acting_repo_from_the_origin_of_the_folder(self):
        self.assertEqual(self.succeeds("announce", "2", cwd=self.grun)["status"], "published")
        self.assertEqual(self.events()[0]["repo"], "acme/galivelop-grun")

    def test_a_version_already_announced_is_a_duplicate(self):
        self.succeeds("announce", "0.4", cwd=self.gart)
        self.pushed += 1
        for again in ("0.4", "0.4.0"):
            with self.subTest(again=again):
                message = self.error("duplicate", "announce", again, cwd=self.gart)
                self.assertIn("already announced 0.4", message)
        self.assert_no_commit()
        self.assertEqual(self.succeeds("announce", "0.4", cwd=self.grun)["status"], "published")  # otro Repo
        self.assertEqual(self.succeeds("announce", "0.5", cwd=self.gart)["status"], "published")

    def test_an_invalid_version_is_a_usage_error(self):
        for version in ("v0.4", "x", "0.", "1..2", "-1", "0.4-rc1", " "):
            with self.subTest(version=version):
                self.error("usage", "announce", version, cwd=self.gart)
        self.error("usage", "announce", cwd=self.gart)
        self.error("usage", "announce", "0.4", "--title", " ", cwd=self.gart)
        self.assert_no_commit()

    def test_the_repo_has_to_be_registered(self):
        self.assertIn("gvsd repo add acme/new", self.error("unknown_repo", "announce", "1", "--repo", "acme/new"))
        self.assert_no_commit()

    def test_an_announcement_releases_a_waiting_request(self):
        message = self.send("--wait", "gart@0.4")["message"]
        self.assertEqual(self.state(message), "waiting")
        self.refused("waiting", "ack", message, cwd=self.gart)
        self.succeeds("announce", "0.4", cwd=self.gart)
        self.pushed += 1
        self.assertEqual(self.state(message), "open")
        self.assertEqual(self.step("ack", message, self.gart)["status"], "seen")


class PublishedTagsTest(DeliveryTestCase):
    def test_a_real_tag_in_the_remote_releases_the_wait(self):
        message = self.send("--wait", "gart@0.4")["message"]
        self.assertEqual(self.state(message), "waiting")
        self.publish("nightly")
        self.refused("waiting", "ack", message, cwd=self.gart)
        self.publish("v0.4")
        document = self.step("ack", message, self.gart)
        self.assertEqual(document["status"], "seen")

    def test_send_with_a_wait_already_tagged_is_open(self):
        self.publish("0.5")
        document = self.send("--wait", "gart@0.4")
        self.assertEqual(document["status"], "open")

    def test_a_wait_on_a_request_that_is_waiting_for_a_tag_that_is_there(self):
        opened = self.send()["message"]
        self.publish("v1.0")
        self.assertEqual(self.step("wait", opened, self.grun, "gart@1.0")["status"], "open")
        self.assertEqual(self.step("wait", self.send()["message"], self.grun, "gart@2.0")["status"], "waiting")

    def test_tags_are_read_only_for_pending_waits(self):
        launched, patch = recording()
        with patch:
            self.send()
            self.notify()
            self.succeeds("announce", "0.1", cwd=self.gart)
        self.pushed += 1
        self.assertFalse([command for command in launched if "ls-remote" in command and "--tags" in command])
        waiting = self.send("--wait", "gart@9")["message"]
        launched.clear()
        with patch:
            self.succeeds("withdraw", waiting, cwd=self.grun)  # sigue siendo una Espera pendiente al aplicarlo
        self.assertEqual(len([c for c in launched if "--tags" in c]), 1)

    def test_a_tag_read_that_times_out_leaves_the_wait_and_warns(self):
        message = self.send("--wait", "gart@0.4")["message"]
        self.publish("v0.4")
        with hanging("--tags"):
            code, out, err = self.run_cli("ack", message, "--json", cwd=self.gart)
        self.assertEqual(code, 1, out)
        error = json.loads(out)["error"]
        self.assertEqual((error["code"], error["reason"]), ("not_allowed", "waiting"))
        self.assertRegex(err, r"gvsd: warning: cannot read the tags of acme/gart: timed out after 10 s; ")
        self.assert_no_commit()
        self.assertEqual(self.step("ack", message, self.gart)["status"], "seen")  # y sin el fallo, vale



class DeliverFilesTest(DeliveryTestCase):
    """`deliver --files|--piece|--candidate|--without` (v0.5): todo sale del commit, nunca del disco."""

    PIECES = [{"key": "73", "description": "icono"}, {"key": "74", "description": "fondo"}]

    def setUp(self):
        super().setUp()
        self.assets = {}

    def sha256(self, data):
        return hashlib.sha256(data).hexdigest()

    def add(self, files, message="assets", links=None):
        """Escribe `files` ({ruta: bytes}) y enlaces, hace commit y lo sube; devuelve el sha."""
        for name, data in files.items():
            path = self.code / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        for name, target in (links or {}).items():
            (self.code / name).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(target, self.code / name)
        git.run("add", "-A", cwd=self.code)
        git.run("commit", "-q", "-m", message, cwd=self.code)
        git.run("push", "-q", "origin", "main", cwd=self.code)
        return git.run("rev-parse", "HEAD", cwd=self.code).stdout.strip()

    def request(self, pieces=None):
        """Una Petición `activo` aceptada; con `pieces=[]`, sin Piezas."""
        if pieces is None:
            pieces = self.PIECES
        extra = []
        if pieces:
            (self.grun / "piezas.json").write_text(json.dumps(pieces))
            extra = ["--pieces-file", "piezas.json"]
        message = self.send(*extra, type="activo")["message"]
        self.step("ack", message, self.gart)
        self.step("accept", message, self.gart, "--person")
        return message

    def deliver(self, message, sha, *extra, cwd=None):
        document = self.succeeds(*self.deliver_args(message, "--commit", sha, *extra), cwd=cwd or self.code)
        self.assert_one_commit()
        return [e for e in self.events() if e["id"] == document["event_id"]][0]

    def fails(self, code, text, message, sha, *extra, cwd=None):
        out = self.error(code, *self.deliver_args(message, "--commit", sha, *extra), cwd=cwd or self.code)
        self.assertIn(text, out)
        self.assert_no_commit()
        self.assertEqual(self.state(message), "accepted")
        return out

    def file(self, path, data, **extra):
        return {"path": path, "size": len(data), "sha256": self.sha256(data), **extra}

    # --- lo que se escribe ---

    def test_files_pieces_and_candidates_with_sizes_and_hashes_in_path_order(self):
        message = self.request()
        icon, fond, other = b"<svg/>", b"\x89PNG\r\n\x1a\n\xff\xfe\x00", b"zz"
        sha = self.add({"e/b-icon.svg": icon, "e/a-fond.png": fond, "e/c/other.bin": other})
        event = self.deliver(message, sha, "--piece", "73=e/b-icon.svg", "--candidate", "74=e/a-fond.png",
                             "--files", "e/c")
        self.assertEqual(schemas.validate(event), [])
        self.assertEqual(event["data"]["delivery"], {"commit": sha})
        self.assertEqual(event["data"]["files"], [
            self.file("e/a-fond.png", fond, piece="74", candidate=True), self.file("e/b-icon.svg", icon, piece="73"),
            self.file("e/c/other.bin", other)])
        self.assertEqual(self.state(message), "delivered")
        self.assertEqual(self.result().messages[message].files, event["data"]["files"])

    def test_a_file_reached_by_files_and_by_piece_appears_once_with_its_piece(self):
        message = self.request([{"key": "73", "description": "x"}])
        sha = self.add({"e/a.svg": b"a", "e/b.svg": b"b"})
        event = self.deliver(message, sha, "--files", "e", "--piece", "73=e/a.svg")
        self.assertEqual(event["data"]["files"], [self.file("e/a.svg", b"a", piece="73"), self.file("e/b.svg", b"b")])

    def test_the_hash_is_that_of_the_blob_bytes_not_of_the_checkout(self):
        message = self.request([{"key": "73", "description": "x"}])
        raw = b"a\r\nb\r\n\xff\xfe"
        git.run("config", "core.autocrlf", "false", cwd=self.code)
        self.add({"e/t.txt": raw})
        (self.code / ".gitattributes").write_bytes(b"*.txt text eol=lf\n")
        git.run("add", ".gitattributes", cwd=self.code)
        git.run("commit", "-q", "-m", "attributes", cwd=self.code)
        git.run("push", "-q", "origin", "main", cwd=self.code)
        sha = git.run("rev-parse", "HEAD", cwd=self.code).stdout.strip()
        git.run("config", "core.autocrlf", "true", cwd=self.code)
        (self.code / "e" / "t.txt").write_bytes(b"changed on disk\n")  # ni el disco ni los filtros cuentan
        event = self.deliver(message, sha, "--piece", "73=e/t.txt")
        self.assertEqual(event["data"]["files"], [self.file("e/t.txt", raw, piece="73")])

    def test_an_empty_file_and_a_file_of_several_megabytes(self):
        message = self.request([{"key": "73", "description": "x"}])
        big = os.urandom(1 << 20) * 5 + b"tail"
        sha = self.add({"e/empty": b"", "e/big.bin": big})
        event = self.deliver(message, sha, "--piece", "73=e/big.bin", "--files", "e/empty")
        self.assertEqual(event["data"]["files"], [self.file("e/big.bin", big, piece="73"), self.file("e/empty", b"")])

    def test_names_with_spaces_accents_and_glob_characters_are_literal(self):
        message = self.request([])
        names = ["w/a b.txt", "w/ñandú.txt", "w/br[a].txt", "w/-lead.txt", "-top.txt"]
        data = {name: name.encode() for name in names}
        data.update({"w/bra.txt": b"no", "w/other.txt": b"no"})
        sha = self.add(data)
        for name in names:
            with self.subTest(name=name):
                code, out, err = self.run_cli(*self.deliver_args(message, "--commit", sha, f"--files={name}", "--json"),
                                              cwd=self.code)
                self.assertEqual((code, err), (0, ""), out)
                self.pushed += 1
                event = [e for e in self.events() if e["id"] == json.loads(out)["event_id"]][0]
                self.assertEqual([f["path"] for f in event["data"]["files"]], [name])
                self.close_and_reopen(message)

    def close_and_reopen(self, message):
        self.succeeds("return", message, "--reason", "again", cwd=self.grun)
        self.pushed += 1

    def test_it_runs_from_a_subfolder_with_paths_from_the_root(self):
        message = self.request([])
        sha = self.add({"e/a.txt": b"a", "sub/x": b"x"})
        event = self.deliver(message, sha, "--files", "e", cwd=self.code / "sub")
        self.assertEqual([f["path"] for f in event["data"]["files"]], ["e/a.txt"])

    # --- sin opciones de archivos ---

    def test_without_file_options_the_event_is_the_same_even_with_pieces(self):
        message = self.request()
        event = self.deliver(message, self.pushed_sha)
        self.assertEqual(event["data"], {"delivery": {"commit": self.pushed_sha}})

    # --- lo que se rechaza ---

    def test_file_options_need_commit_and_without_needs_a_file_option(self):
        message = self.request()
        for args, text in [(("--version", "0.4", "--files", "e"), "need --commit"),
                           (("--file", "a.txt", "--piece", "73=e"), "need --commit"),
                           (("--version", "0.4", "--without", "73"), "need --commit")]:
            with self.subTest(args=args):
                self.assertIn(text, self.error("usage", *self.deliver_args(message, *args), cwd=self.code))
                self.assert_no_commit()
        self.assertIn("--without needs", self.error(
            "usage", *self.deliver_args(message, "--commit", self.pushed_sha, "--without", "73"), cwd=self.code))
        self.assert_no_commit()

    def test_a_key_without_equals_and_a_bad_path(self):
        message = self.request()
        for option, value, text in [("--piece", "73", "no key before"), ("--candidate", "=e/a", "no key before"),
                                    ("--piece", "73=../x", "relative"), ("--files", "/etc", "relative")]:
            with self.subTest(value=value):
                self.fails("usage", text, message, self.pushed_sha, option, value)

    def test_paths_that_are_not_in_the_commit_or_not_pushed(self):
        message = self.request([])
        sha = self.add({"e/a.txt": b"a"})
        self.fails("usage", "e/missing.txt is not in the commit", message, sha, "--files", "e/missing.txt")
        self.fails("usage", "e/a is not in the commit", message, sha, "--files", "e/a")  # no es prefijo de nombre
        (self.code / "e" / "local-only.txt").write_text("l")
        self.fails("usage", "e/local-only.txt is not in the commit", message, sha, "--files", "e/local-only.txt")
        local = self.commit("l.txt")
        self.not_pushed("not on any branch of origin", *self.deliver_args(message, "--commit", local, "--files", "l.txt"))

    def test_a_symlink_also_inside_a_folder_a_submodule_and_an_lfs_pointer(self):
        message = self.request([])
        pointer = (b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"a" * 64 + b"\nsize 12345\n")
        sha = self.add({"e/real.txt": b"r", "lfs/pointer.png": pointer,
                        "lfs/notes.md": b"We use Git LFS, version https://git-lfs.github.com/spec/v1 here\n"},
                       links={"e/link.txt": "real.txt", "top-link": "e"})
        git.run("update-index", "--add", "--cacheinfo", f"160000,{sha},mod/sub", cwd=self.code)
        git.run("commit", "-q", "-m", "submodule", cwd=self.code)
        git.run("push", "-q", "origin", "main", cwd=self.code)
        sha = git.run("rev-parse", "HEAD", cwd=self.code).stdout.strip()
        self.fails("usage", "e/link.txt is a symbolic link", message, sha, "--files", "e")
        self.fails("usage", "top-link is a symbolic link", message, sha, "--files", "top-link")
        self.fails("usage", "mod/sub is a submodule", message, sha, "--files", "mod")
        self.fails("usage", "lfs/pointer.png is a Git LFS pointer", message, sha, "--files", "lfs")
        event = self.deliver(message, sha, "--files", "lfs/notes.md")  # solo menciona LFS: es un texto normal
        self.assertEqual([f["path"] for f in event["data"]["files"]], ["lfs/notes.md"])

    def commit_tree(self, names):
        """Un commit subido con esos nombres, que el disco de la máquina puede no admitir."""
        oid = git.run("rev-parse", "HEAD:pushed.txt", cwd=self.code).stdout.strip()
        git.run("rm", "-r", "-q", "--cached", "--ignore-unmatch", "w", cwd=self.code)
        config = ["core.protectNTFS=false", "core.protectHFS=false", "core.ignoreCase=false"]
        for name in names:
            git.run("update-index", "--add", "--cacheinfo", f"100644,{oid},{name}", cwd=self.code, config=config)
        git.run("commit", "-q", "-m", "names", cwd=self.code, config=config)
        git.run("push", "-q", "origin", "main", cwd=self.code)
        return git.run("rev-parse", "HEAD", cwd=self.code).stdout.strip()

    def test_paths_that_fetch_would_always_refuse_are_not_delivered(self):
        message = self.request()
        for names, text in (((":top",), "':'"), (("aux.svg",), "'aux.svg' is a reserved name in Windows"),
                            (("st*r.txt",), "'*'"), (("end.",), "ends in a dot or a space"),
                            (("end ",), "ends in a dot or a space"), (("Icon.png", "icon.png"), "are the same file"),
                            (("a", "A/b"), "needs a folder with that name")):
            with self.subTest(names=names):
                sha = self.commit_tree(["w/ok.png", *(f"w/{name}" for name in names)])
                said = self.fails("usage", text, message, sha, "--piece", "73=w/ok.png", "--files", "w",
                                  "--without", "74")
                for name in names:
                    self.assertIn(f"w/{name}", said)
        event = self.deliver(message, sha, "--piece", "73=w/ok.png", "--without", "74")  # solo cuenta lo que se entrega
        self.assertEqual([f["path"] for f in event["data"]["files"]], ["w/ok.png"])

    def test_a_name_that_is_not_utf8(self):
        message = self.request([])
        try:
            os.mkdir(self.code / "d")
            with open(os.path.join(os.fsencode(self.code), b"d/e\xff.txt"), "wb") as handle:
                handle.write(b"x")
        except OSError:
            self.skipTest("this file system does not take a name that is not UTF-8")
        git.run("add", "-A", cwd=self.code)
        git.run("commit", "-q", "-m", "latin", cwd=self.code)
        git.run("push", "-q", "origin", "main", cwd=self.code)
        sha = git.run("rev-parse", "HEAD", cwd=self.code).stdout.strip()
        self.fails("usage", "not UTF-8", message, sha, "--files", "d")

    def test_more_than_a_thousand_files(self):
        message = self.request([])
        sha = self.add({f"many/{n:04}.txt": b"x" for n in range(1001)})
        self.fails("usage", "1001 files: a delivery carries at most 1000", message, sha, "--files", "many")

    def test_the_same_file_under_two_pieces_is_a_usage_error(self):
        message = self.request()
        sha = self.add({"e/a.svg": b"a"})
        self.fails("usage", "e/a.svg is given for the piece '74' (--piece) and for the piece '73' (--piece)", message,
                   sha, "--piece", "73=e/a.svg", "--piece", "74=e")

    def test_the_same_file_as_piece_and_candidate_says_which_options_clash(self):
        message = self.request()
        sha = self.add({"e/a.svg": b"a"})
        self.fails("usage", "e/a.svg is given for the piece '73' (--candidate) and for the piece '73' (--piece)",
                   message, sha, "--candidate", "73=e/a.svg", "--piece", "73=e", "--without", "74")

    def test_a_piece_key_the_request_does_not_have_is_bad_content_before_git(self):
        message = self.request()
        sha = self.add({"e/a.svg": b"a"})
        with mock.patch.object(delivery.Checker, "_fetch", side_effect=AssertionError("git was used")):
            out = self.refused("bad_content", *self.deliver_args(message, "--commit", sha, "--piece", "99=e/a.svg"),
                               cwd=self.code)
        self.assertIn("the piece '99', which the request does not have", out)

    def test_pieces_without_a_file_are_missing_pieces_before_git(self):
        message = self.request()
        sha = self.add({"e/a.svg": b"a"})
        with mock.patch.object(delivery.Checker, "_fetch", side_effect=AssertionError("git was used")):
            out = self.fails("missing_piece", "no file for the pieces 74", message, sha, "--piece", "73=e/a.svg")
        self.assertNotIn("73:", out)
        self.fails("missing_piece", "pieces 73, 74", message, sha, "--files", "e")  # --files solo no es de ninguna Pieza

    def test_without_knowingly_leaves_a_piece_out(self):
        message = self.request()
        sha = self.add({"e/a.svg": b"a"})
        event = self.deliver(message, sha, "--piece", "73=e/a.svg", "--without", "74")
        self.assertEqual(event["data"]["files"], [self.file("e/a.svg", b"a", piece="73")])

    def test_without_with_an_unknown_key_or_one_that_has_a_file(self):
        message = self.request()
        sha = self.add({"e/a.svg": b"a"})
        self.fails("usage", "no piece with that key", message, sha, "--piece", "73=e/a.svg", "--without", "74",
                   "--without", "x")
        self.fails("usage", "also has a file", message, sha, "--piece", "73=e/a.svg", "--without", "73")

    def test_a_request_without_pieces_takes_files_and_refuses_without(self):
        message = self.request([])
        sha = self.add({"e/a.svg": b"a"})
        self.fails("usage", "no piece with that key", message, sha, "--files", "e", "--without", "73")
        event = self.deliver(message, sha, "--files", "e")
        self.assertEqual(len(event["data"]["files"]), 1)

    # --- el ciclo entero ---

    def test_the_whole_cycle_with_return_and_a_second_delivery(self):
        message = self.request()
        first = self.add({"e/73.svg": b"v1", "e/74-a.png": b"p1"})
        self.deliver(message, first, "--piece", "73=e/73.svg", "--candidate", "74=e/74-a.png")
        shown = self.succeeds("show", message, cwd=self.grun)
        self.assertEqual(shown["message"]["status"] if "message" in shown else shown["status"], "delivered")
        self.assertEqual(schemas.validate(shown), [])
        self.succeeds("return", message, "--reason", "73: no se lee", cwd=self.grun)
        self.pushed += 1
        self.assertEqual(self.state(message), "accepted")
        second = self.add({"e/73.svg": b"v2"}, message="v2")
        event = self.deliver(message, second, "--piece", "73=e/73.svg", "--without", "74")
        self.assertEqual(event["data"]["files"], [self.file("e/73.svg", b"v2", piece="73")])
        shown = self.succeeds("show", message, cwd=self.grun)
        self.assertEqual(schemas.validate(shown), [])
        self.assertEqual([f["path"] for f in shown["files"]], ["e/73.svg"])
        self.assertEqual(len(shown["returns"]), 1)
        self.step("close", message, self.grun)
        self.assertEqual(self.state(message), "closed")


if __name__ == "__main__":
    unittest.main()
