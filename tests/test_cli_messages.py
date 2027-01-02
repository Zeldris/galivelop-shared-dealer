import io
import json
import os
import re
import threading
import unittest
from unittest import mock

from gvsd import cli, core, datarepo, git, ids, ops, schemas
from gvsd.datarepo import DataRepo, Write
from tests import test_datarepo
from tests.test_cli_repos import ReposTestCase

GRUN = "https://github.com/acme/galivelop-grun.git"
GART = "https://github.com/acme/gart.git"
STRANGER = "https://github.com/acme/stranger.git"
SHORT = r"[PA]-[0-9a-z]{6}"
FAR_FUTURE = "2099-01-01T00:00:00.000Z"


class MessagesTestCase(ReposTestCase):
    """Dos Repos dados de alta (`grun`, el Origen de lo que se envía, y `gart`, el Destino) sobre el mismo Repo de datos."""

    def setUp(self):
        super().setUp()
        self.succeeds("repo", "add", "acme/galivelop-grun")
        self.succeeds("repo", "add", "acme/gart")
        self.pushed = self.commits()
        # Con otra grafía (`Gart`): el alias de abajo reescribiría el `origin` si fuera igual a lo que completa
        # `home.complete_short`, y `git remote get-url` muestra el reescrito.
        self.grun = self.work("grun", "https://github.com/acme/Galivelop-Grun.git")
        self.gart = self.work("gart", "https://github.com/acme/Gart")
        # Las etiquetas de cada Repo (`https://github.com/acme/<nombre>[.git]`, lo que se consulta): remotos locales.
        self.grun_tags = self.tags_remote("galivelop-grun")
        self.gart_tags = self.tags_remote("gart")

    def tags_remote(self, name):
        """Un remoto local vacío que hace de `https://github.com/acme/<name>`, con y sin `.git`, y sin red."""
        bare = self.bare(f"{name}-tags.git")
        os.symlink(bare, self.root / f"{name}-tags")
        git.run("config", "--global", f"url.{self.root / (name + '-tags')}.insteadOf", f"https://github.com/acme/{name}")
        return bare

    # --- ayudas ---

    def send(self, *extra, title="Title", type="contrato"):
        document = self.succeeds("send", "gart", "--type", type, "--title", title, *extra, cwd=self.grun)
        self.pushed += 1
        return document

    def notify(self, *extra, title="Heads up"):
        document = self.succeeds("notify", "gart", "--title", title, *extra, cwd=self.grun)
        self.pushed += 1
        return document

    def step(self, name, message, cwd, *extra):
        """Una transición que tiene que valer: un commit más."""
        document = self.succeeds(name, message, *extra, cwd=cwd)
        self.assert_one_commit()
        return document

    def accepted(self):
        message = self.send()["message"]
        self.step("ack", message, self.gart)
        self.step("accept", message, self.gart, "--person")
        return message

    def delivered(self):
        message = self.accepted()
        self.hand(message, "deliver", "acme/gart", {"delivery": {"version": "0.4"}})
        return message

    def events(self):
        paths = [path for path in self.remote_files() if path.startswith("messages/")]
        return [json.loads(git.run("show", f"main:{path}", cwd=self.remote).stdout) for path in paths]

    def result(self):
        return core.compute(self.events())

    def state(self, message):
        return self.result().messages[message].effective_status

    def hand(self, message, event, repo, data, at=None, actor="agent", email=None):
        """Un evento escrito sin la CLI (lo que aún no tiene orden en B2: `deliver`, `announce`)."""
        document = {"kind": "gvsd.event/1", "id": ids.new_ulid(), "message": message, "event": event,
                    "at": at or ids.now_instant(), "repo": repo, "actor": {"kind": actor, "via": "test"}, "data": data}
        if email:
            document["actor"]["email"] = email
        repo_of_data = DataRepo.open(self.remote, env=self.env, cwd=self.root, query=self.query)
        path = datarepo.event_path(message, document["id"], event)
        repo_of_data.write(lambda snapshot: Write({path: document}, f"test {event}"))
        self.pushed += 1
        return document

    def refused(self, reason, *args, cwd):
        """La orden da `not_allowed` con el motivo del núcleo, en el mensaje y en `reason`, y no deja commit."""
        code, out, err = self.run_cli(*args, "--json", cwd=cwd)
        self.assertEqual((code, err), (1, ""), out)
        error = json.loads(out)["error"]
        self.assertEqual((error["code"], error.get("reason")), ("not_allowed", reason), error["message"])
        self.assertIn(f"({reason})", error["message"])
        self.assert_no_commit()
        return error["message"]


class SendTest(MessagesTestCase):
    def test_json_document_and_event(self):
        document = self.send(title="Need a contract")
        self.assertEqual(set(document), {"message", "short", "event", "event_id", "status", "commit", "attempts"})
        self.assertRegex(document["short"], r"^P-[0-9a-z]{6}$")
        self.assertEqual(document["short"], ids.short_id("request", document["message"]))
        self.assertEqual((document["event"], document["status"], document["attempts"]), ("created", "open", 1))
        self.assertEqual(document["commit"], self.remote_head())
        self.assertEqual(self.commits(), self.pushed)  # `send` suma el commit de este mensaje a `pushed`
        [event] = self.events()
        self.assertEqual(schemas.validate(event), [])
        self.assertEqual(event["id"], document["event_id"])
        self.assertEqual((event["message"], event["repo"], event["actor"]),
                         (document["message"], "acme/galivelop-grun", {"kind": "agent", "via": "gvsd-cli"}))
        self.assertEqual(event["data"], {"channel": "request", "to": "acme/gart", "title": "Need a contract",
                                         "request_type": "contrato"})
        self.assertRegex(event["at"], r"^\d{4}-\d\d-\d\dT[\d:]+\.\d{3}Z$")
        self.assertEqual(self.subject(), f"request {document['short']} to acme/gart: Need a contract")

    def subject(self):
        return git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()

    def test_text_output(self):
        code, out, err = self.run_cli("send", "gart", "--type", "otro", "--title", "T", cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, rf"^gvsd: {SHORT} request sent to acme/gart \(now open, commit [0-9a-f]{{7}}\)\n$")

    def test_body_from_an_argument_a_file_and_stdin(self):
        (self.grun / "body.md").write_text("From a file\n\nTwo paragraphs\n", encoding="utf-8")
        self.send("--body", "  inline  ")
        self.send("--body-file", "body.md")
        stdin = io.StringIO("From stdin\n")
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(["send", "gart", "--type", "otro", "--title", "T", "--body-file", "-", "--json"],
                        env=self.env, cwd=self.grun, query=self.query, stdout=out, stderr=err, stdin=stdin)
        self.assertEqual((code, err.getvalue()), (0, ""), out.getvalue())
        bodies = sorted(event["data"].get("body") for event in self.events())
        self.assertEqual(bodies, ["From a file\n\nTwo paragraphs", "From stdin", "inline"])

    def test_every_request_type(self):
        for request_type in ops.REQUEST_TYPES:
            with self.subTest(type=request_type):
                self.send(type=request_type)
        self.assertEqual(sorted(event["data"]["request_type"] for event in self.events()), sorted(ops.REQUEST_TYPES))

    def test_request_types_are_the_schema_enum(self):
        schema = json.loads((test_datarepo.ROOT / "gvsd" / "schemas" / "gvsd.event.1.schema.json").read_text())
        created = schema["allOf"][0]["then"]["properties"]["data"]["allOf"][0]["then"]["properties"]
        self.assertEqual(list(ops.REQUEST_TYPES), created["request_type"]["enum"])

    def test_bad_arguments_write_nothing(self):
        (self.grun / "empty.md").write_text("  \n", encoding="utf-8")
        (self.grun / "body.md").write_text("x", encoding="utf-8")
        base = ("send", "gart", "--type", "otro", "--title", "T")
        self.assertIn("title is empty", self.error("usage", "send", "gart", "--type", "otro", "--title", " ", cwd=self.grun))
        self.assertIn("body is empty", self.error("usage", *base, "--body-file", "empty.md", cwd=self.grun))
        self.assertIn("not both", self.error("usage", *base, "--body", "x", "--body-file", "body.md", cwd=self.grun))
        self.assertIn("cannot read the body", self.error("usage", *base, "--body-file", "none.md", cwd=self.grun))
        self.error("usage", "send", "gart", "--type", "nope", "--title", "T", cwd=self.grun)
        self.error("usage", "send", "gart", "--title", "T", cwd=self.grun)  # sin --type
        self.error("usage", "send", "gart", "--type", "otro", cwd=self.grun)  # sin --title
        self.error("usage", "send", "--type", "otro", "--title", "T", cwd=self.grun)  # sin destino
        self.error("usage", *base, "--no-refresh", cwd=self.grun)
        self.assert_no_commit()

    def test_wait_arguments(self):
        base = ("send", "gart", "--type", "version", "--title", "T")
        for bad in ("gart", "gart@", "@0.4", "gart@v0.4", "gart@0.4-rc1", "gart@0..4", "gart@x"):
            with self.subTest(wait=bad):
                self.assertIn("<repo>@<version>", self.error("usage", *base, "--wait", bad, cwd=self.grun))
        self.assertIn("gvsd repo add acme/new", self.error("unknown_repo", *base, "--wait", "acme/new@0.4", cwd=self.grun))
        self.error("unknown_repo", *base, "--wait", "nope@0.4", cwd=self.grun)
        self.assert_no_commit()

    def test_wait_leaves_the_request_waiting(self):
        document = self.send("--wait", "GART@0.4")
        self.assertEqual(document["status"], "waiting")
        [event] = self.events()
        self.assertEqual(event["data"]["wait"], {"repo": "acme/gart", "version": "0.4"})
        self.assertEqual(self.state(document["message"]), "waiting")

    def test_destination_by_full_name_and_short_name(self):
        self.succeeds("send", "ACME/Gart", "--type", "otro", "--title", "T", cwd=self.grun)
        self.succeeds("send", "gart", "--type", "otro", "--title", "T", cwd=self.grun)
        self.assertEqual({event["data"]["to"] for event in self.events()}, {"acme/gart"})

    def test_via_option_and_variable(self):
        self.succeeds("send", "gart", "--type", "otro", "--title", "a", "--via", "session-1", cwd=self.grun)
        self.env["GVSD_VIA"] = "from-env"
        self.succeeds("send", "gart", "--type", "otro", "--title", "b", cwd=self.grun)
        self.assertEqual({event["data"]["title"]: event["actor"]["via"] for event in self.events()},
                         {"a": "session-1", "b": "from-env"})

    def test_acting_repo_option_replaces_the_origin(self):
        document = self.succeeds("send", "gart", "--type", "otro", "--title", "T", "--repo", "grun")
        self.assertEqual(self.events()[0]["repo"], "acme/galivelop-grun")
        self.assertEqual(document["status"], "open")

    def test_unregistered_repos_name_the_missing_command(self):
        stranger = self.work("stranger", STRANGER)
        base = ("--type", "otro", "--title", "T")
        self.assertIn("gvsd repo add acme/stranger", self.error("unknown_repo", "send", "gart", *base, cwd=stranger))
        self.assertIn("gvsd repo add acme/new", self.error("unknown_repo", "send", "acme/new", *base, cwd=self.grun))
        self.assertIn("gvsd repo add acme/stranger", self.error("unknown_repo", "send", "acme/stranger", *base, cwd=self.grun))
        self.error("unknown_repo", "send", "nope", *base, cwd=self.grun)
        self.assertIn("gvsd repo add acme/stranger", self.error("unknown_repo", "notify", "gart", "--title", "T", cwd=stranger))
        self.assert_no_commit()

    def test_to_itself_is_not_allowed(self):
        for target in ("grun", "acme/galivelop-grun", "ACME/Galivelop-Grun"):
            with self.subTest(target=target):
                message = self.error("not_allowed", "send", target, "--type", "otro", "--title", "T", cwd=self.grun)
                self.assertIn("itself", message)
        self.error("not_allowed", "notify", "grun", "--title", "T", cwd=self.grun)
        self.assert_no_commit()

    def test_not_in_a_repo(self):
        self.error("not_in_repo", "send", "gart", "--type", "otro", "--title", "T", cwd=self.work("none"))

    def test_without_network_nothing_is_written(self):
        self.unplug()
        self.error("network", "send", "gart", "--type", "otro", "--title", "T", cwd=self.grun)
        self.plug()
        self.assert_no_commit()
        self.assertEqual(self.events(), [])


class PiecesFileTest(MessagesTestCase):
    PIECES = [{"key": "73", "description": "icono", "format": "svg", "width": 32, "height": 32, "path": "src/73.svg"},
              {"key": "a.b_c-1", "description": "fondo"}]

    def put(self, content, name="piezas.json", binary=False):
        path = self.grun / name
        if binary:
            path.write_bytes(content)
        else:
            path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return name

    def asset(self, *extra, **kw):
        return self.run_cli("send", "gart", "--type", kw.get("type", "activo"), "--title", "T", *extra, "--json",
                            cwd=self.grun)

    def bad(self, content, text, binary=False, **kw):
        name = self.put(content, binary=binary)
        code, out, err = self.asset("--pieces-file", name, **kw)
        self.assertEqual((code, err), (1, ""), out)
        error = json.loads(out)["error"]
        self.assertEqual(error["code"], "usage", error["message"])
        self.assertIn(text, error["message"])
        self.assert_no_commit()
        self.assertEqual(self.events(), [])

    def test_pieces_are_written_in_the_created_event(self):
        name = self.put(self.PIECES)
        code, out, err = self.asset("--pieces-file", name)
        self.assertEqual((code, err), (0, ""), out)
        self.pushed += 1
        [event] = self.events()
        self.assertEqual(schemas.validate(event), [])
        self.assertEqual(event["data"]["pieces"], self.PIECES)
        self.assertEqual(self.result().messages[event["message"]].pieces, self.PIECES)

    def test_without_the_option_the_event_is_the_same_as_before(self):
        self.send(type="activo")
        [event] = self.events()
        self.assertEqual(event["data"], {"channel": "request", "to": "acme/gart", "title": "Title",
                                         "request_type": "activo"})

    def test_stdin_bom_and_blank_borders(self):
        stdin = io.StringIO("\ufeff  " + json.dumps(self.PIECES[1:]) + "\n")
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(["send", "gart", "--type", "activo", "--title", "T", "--pieces-file", "-", "--json"],
                        env=self.env, cwd=self.grun, query=self.query, stdout=out, stderr=err, stdin=stdin)
        self.assertEqual((code, err.getvalue()), (0, ""), out.getvalue())
        self.assertEqual(self.events()[0]["data"]["pieces"], self.PIECES[1:])
        self.pushed += 1
        self.put(b"\xef\xbb\xbf" + json.dumps(self.PIECES[1:]).encode(), "bom.json", binary=True)
        self.assertEqual(self.asset("--pieces-file", "bom.json")[0], 0)

    def test_both_from_stdin_is_usage(self):
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(["send", "gart", "--type", "activo", "--title", "T", "--body-file", "-", "--pieces-file", "-",
                         "--json"], env=self.env, cwd=self.grun, query=self.query, stdout=out, stderr=err,
                        stdin=io.StringIO("[]"))
        error = json.loads(out.getvalue())["error"]
        self.assertEqual((code, error["code"]), (1, "usage"))
        self.assertIn("cannot both be read from stdin", error["message"])
        self.assert_no_commit()

    def test_a_text_that_is_not_utf8_is_usage_with_its_piece(self):
        for name in ("description", "format", "path"):
            piece = dict({"key": "a", "description": "x"}, **{name: "\ud800"})
            self.bad(json.dumps([piece]), f"piece 0 (a): {name} cannot be written as UTF-8")

    def test_an_object_with_many_keys_takes_linear_time(self):
        class Key(str):  # cuenta las comparaciones: un tope de tiempo fallaría con la máquina cargada
            compared = 0
            __hash__ = str.__hash__

            def __eq__(self, other):
                Key.compared += 1
                return str.__eq__(self, other)
        pairs = [(Key(f"k{n}"), n) for n in range(2000)]
        self.assertEqual(len(cli._no_duplicates(pairs)), 2000)
        self.assertLess(Key.compared, 20000)

    def test_other_type_is_usage(self):
        self.bad(self.PIECES, "goes with --type activo, not contrato", type="contrato")

    def test_unreadable_and_bad_json(self):
        code, out, err = self.asset("--pieces-file", "none.json")
        self.assertIn("cannot read the pieces from none.json", json.loads(out)["error"]["message"])
        self.assertEqual(json.loads(out)["error"]["code"], "usage")
        self.bad(b"\xff\xfe[", "cannot read the pieces", binary=True)
        self.bad("[{", "not valid JSON")
        self.bad("", "not valid JSON")
        self.bad('[{"key": "a", "description": "x", "width": NaN}]', "NaN is not valid JSON")
        self.bad('[{"key": "a", "description": "x", "width": Infinity}]', "Infinity is not valid JSON")
        self.bad('[{"key": "a", "key": "b", "description": "x"}]', "'key' is repeated in an object")
        self.bad("[" * 200000, "not valid JSON")
        self.bad('[{"key": "a", "description": "x", "width": ' + "9" * 6000 + "}]", "not valid JSON")

    def test_shapes_that_are_not_pieces(self):
        self.bad({"key": "a", "description": "x"}, "must be a JSON array")
        self.bad("null", "must be a JSON array")
        self.bad([], "must be from 1 to 1000, not 0")
        self.bad([{"key": "a%d" % n, "description": "x"} for n in range(1001)], "not 1001")
        self.bad(["a"], "piece 0 is not an object")
        self.bad([{"key": "a", "description": "x"}, 3], "piece 1 is not an object")

    def test_invalid_pieces_say_which(self):
        ok = {"key": "a", "description": "x"}
        self.bad([{"description": "x"}], "piece 0 has no valid key")
        self.bad([ok, {"key": "A", "description": "x"}], "piece 1 has no valid key")
        self.bad([{"key": "a" * 65, "description": "x"}], "piece 0 has no valid key")
        self.bad([{"key": "a\n", "description": "x"}], "piece 0 has no valid key")
        self.bad([{"key": 7, "description": "x"}], "piece 0 has no valid key")
        self.bad([{"key": "a"}], "piece 0 (a) needs a description")
        self.bad([dict(ok, description=" ")], "piece 0 (a): description must be a text that is not blank")
        self.bad([dict(ok, description=3)], "description must be a text")
        self.bad([dict(ok, format="")], "piece 0 (a): format must be a text")
        self.bad([dict(ok, path=None)], "piece 0 (a): path must be a text")
        self.bad([dict(ok, extra=1)], "piece 0 (a) has an unknown property 'extra'")
        for name in ("width", "height"):
            for value in (0, -1, 1.5, True, "3", None, 9007199254740992):
                self.bad([dict(ok, **{name: value})], f"piece 0 (a): {name} must be a whole number from 1 to")
        self.bad([ok, dict(ok, description="y")], "the key 'a' is repeated: pieces 0 and 1")

    def test_limits_are_accepted(self):
        pieces = [{"key": "a" * 64, "description": "x", "width": 9007199254740991, "height": 1}]
        self.assertEqual(self.asset("--pieces-file", self.put(pieces))[0], 0)
        self.pushed += 1
        many = [{"key": "k%d" % n, "description": "x"} for n in range(1000)]
        self.assertEqual(self.asset("--pieces-file", self.put(many, "many.json"))[0], 0)


class ReturnTest(MessagesTestCase):
    def test_return_the_delivery(self):
        message = self.delivered()
        document = self.step("return", message, self.grun, "--reason", "  el trazo no se lee  ")
        self.assertEqual((document["event"], document["status"]), ("return", "accepted"))
        event = [e for e in self.events() if e["event"] == "return"][0]
        self.assertEqual((event["repo"], event["data"], schemas.validate(event)),
                         ("acme/galivelop-grun", {"reason": "el trazo no se lee"}, []))
        shown = self.succeeds("show", message, cwd=self.grun)
        self.assertEqual((shown["status"], shown["returns"][0]["reason"], "delivery" in shown),
                         ("accepted", "el trazo no se lee", False))
        self.assertEqual(self.subject(), f"return {document['short']}")

    def subject(self):
        return git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()

    def test_text_output(self):
        message = self.delivered()
        code, out, err = self.run_cli("return", message, "--reason", "x", cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, rf"^gvsd: {SHORT} return written \(now accepted, commit [0-9a-f]{{7}}\)\n$")

    def test_the_reason_is_mandatory_and_not_blank(self):
        message = self.delivered()
        code, out, err = self.run_cli("return", message, "--json", cwd=self.grun)
        self.assertNotEqual(code, 0)
        self.assertIn("--reason", out + err)
        self.assertIn("reason is empty", self.error("usage", "return", message, "--reason", "  ", cwd=self.grun))
        self.assert_no_commit()
        self.assertEqual(self.state(message), "delivered")

    def test_from_the_destination_or_out_of_state(self):
        message = self.accepted()
        reason = self.refused("invalid_transition", "return", message, "--reason", "x", cwd=self.grun)
        self.assertIn("return is not valid from accepted", reason)
        self.hand(message, "deliver", "acme/gart", {"delivery": {"version": "0.4"}})
        reason = self.refused("wrong_repo", "return", message, "--reason", "x", cwd=self.gart)
        self.assertIn("gart", reason)
        self.step("return", message, self.grun, "--reason", "x")
        self.refused("invalid_transition", "return", message, "--reason", "y", cwd=self.grun)  # ya no está entregada
        self.hand(message, "deliver", "acme/gart", {"delivery": {"version": "0.5"}})
        self.step("close", message, self.grun)
        self.refused("after_final", "return", message, "--reason", "z", cwd=self.grun)
        notice = self.notify()["message"]
        self.refused("channel_not_allowed", "return", notice, "--reason", "x", cwd=self.grun)
        self.assertEqual(core.compute(self.events()).ignored, [])


class NotifyTest(MessagesTestCase):
    def test_json_text_and_event(self):
        document = self.notify(title="Heads up")
        self.assertRegex(document["short"], r"^A-[0-9a-z]{6}$")
        self.assertEqual((document["event"], document["status"]), ("created", "open"))
        [event] = self.events()
        self.assertEqual(schemas.validate(event), [])
        self.assertEqual(event["data"], {"channel": "notice", "to": "acme/gart", "title": "Heads up"})
        subject = git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()
        self.assertEqual(subject, f"notice {document['short']} to acme/gart: Heads up")
        code, out, err = self.run_cli("notify", "gart", "--title", "Again", "--body", "More", cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, rf"^gvsd: A-[0-9a-z]{{6}} notice sent to acme/gart \(now open, commit [0-9a-f]{{7}}\)\n$")
        self.assertEqual(sorted(e["data"].get("body", "") for e in self.events()), ["", "More"])

    def test_notice_has_no_request_options(self):
        self.error("usage", "notify", "gart", "--title", "T", "--type", "otro", cwd=self.grun)
        self.error("usage", "notify", "gart", "--title", "T", "--wait", "gart@1", cwd=self.grun)
        self.error("usage", "notify", "gart", cwd=self.grun)

    def test_ack_and_withdraw(self):
        first, second = self.notify()["message"], self.notify(title="Other")["message"]
        document = self.step("ack", first, self.gart)
        self.assertEqual((document["status"], document["event"]), ("seen", "ack"))
        self.assertEqual(self.step("withdraw", second, self.grun)["status"], "withdrawn")
        self.assertEqual((self.state(first), self.state(second)), ("seen", "withdrawn"))

    def test_notice_transitions_that_do_not_exist(self):
        message = self.notify()["message"]
        self.refused("wrong_repo", "ack", message, cwd=self.grun)
        self.refused("wrong_repo", "withdraw", message, cwd=self.gart)
        for name in ("accept", "reject"):
            self.refused("channel_not_allowed", name, message, "--person", cwd=self.gart)
        self.refused("channel_not_allowed", "close", message, cwd=self.grun)
        self.refused("channel_not_allowed", "reply", message, "text", cwd=self.gart)
        self.refused("channel_not_allowed", "wait", message, "gart@0.4", cwd=self.grun)
        self.step("ack", message, self.gart)
        self.refused("after_final", "withdraw", message, cwd=self.grun)
        self.refused("after_final", "ack", message, cwd=self.gart)


class DeadlineTest(MessagesTestCase):
    def shown(self, message):
        return self.validated(self.succeeds("show", message, cwd=self.gart), "gvsd.message/1")

    def test_send_writes_it_apart_from_the_created_in_one_commit(self):
        message = self.send("--deadline", "9999-12-30")["message"]
        self.assertEqual(self.commits(), self.pushed)
        events = sorted(self.events(), key=lambda e: (e["at"], e["id"]))
        self.assertEqual([e["event"] for e in events], ["created", "deadline"])
        self.assertNotIn("deadline", events[0]["data"])
        self.assertEqual(events[1]["data"], {"deadline": "9999-12-30"})
        self.assertEqual(self.shown(message)["deadline"], "9999-12-30")
        # Lo que ve un `gvsd` anterior, que ignora el `deadline`: la Petición sigue ahí.
        old = core.compute(events[:1])
        self.assertEqual((old.messages[message].status, old.ignored), ("open", []))

    def test_a_consulta_keeps_it_in_its_only_event(self):
        self.send("--deadline", "9999-12-30", type="consulta")
        [event] = self.events()
        self.assertEqual((event["event"], event["data"]["deadline"]), ("created", "9999-12-30"))

    def test_it_applies_after_the_created_even_within_the_same_instant(self):
        repo_of_data = DataRepo.open(self.remote, env=self.env, cwd=self.root, query=self.query)
        outcome = {}
        # Ids que salen al revés: el orden no puede depender del azar del ULID.
        backwards = ["01J0000000000000000000000M", "01J00000000000000000000009", "01J00000000000000000000001"]
        with mock.patch.object(ids, "new_ulid", side_effect=backwards):
            op = ops.create("acme/galivelop-grun", "request", "acme/gart", "T", None, "contrato", None,
                            {"kind": "agent", "via": "test"}, outcome, deadline="9999-12-30",
                            now=lambda: "2027-01-01T00:00:00.000Z")
        repo_of_data.write(op)
        result = self.result()
        self.assertEqual((result.messages[outcome["message"]].deadline, result.ignored), ("9999-12-30", []))

    def test_one_that_a_later_dated_one_would_override_is_refused(self):
        message = self.send()["message"]
        self.hand(message, "deadline", "acme/galivelop-grun", {"deadline": "9999-12-30"}, at=FAR_FUTURE)
        text = self.refused("clock", "deadline", message, "9999-12-31", cwd=self.grun)
        self.assertIn("would override", text)

    def test_send_then_the_origin_moves_it(self):
        message = self.send("--deadline", "9999-12-30")["message"]
        self.assertEqual(self.shown(message)["deadline"], "9999-12-30")
        document = self.step("deadline", message, self.grun, "9999-12-31")
        self.assertEqual((document["event"], document["status"]), ("deadline", "open"))
        self.assertEqual(self.events()[-1]["data"], {"deadline": "9999-12-31"})
        self.assertEqual(self.shown(message)["deadline"], "9999-12-31")
        _, out, _ = self.run_cli("show", message, cwd=self.gart)
        self.assertIn("delivery wanted by: 9999-12-31", out)
        self.assertEqual(self.result().ignored, [])

    def test_in_waiting_and_delivered(self):
        waiting = self.send("--wait", "gart@9")["message"]
        self.assertEqual(self.step("deadline", waiting, self.grun, "9999-12-31")["status"], "waiting")
        message = self.accepted()
        self.hand(message, "deliver", "acme/gart", {"delivery": {"commit": "a" * 40}})
        self.assertEqual(self.step("deadline", message, self.grun, "9999-12-31")["status"], "delivered")

    def test_refused_for_its_reason(self):
        message = self.send()["message"]
        self.refused("wrong_repo", "deadline", message, "9999-12-31", cwd=self.gart)
        notice = self.notify()["message"]
        self.refused("channel_not_allowed", "deadline", notice, "9999-12-31", cwd=self.grun)
        for bad in ("2027-02-30", "2027-2-1", "soon", ""):
            text = self.error("usage", "deadline", message, bad, cwd=self.grun)
            self.assertIn("the date is a date like 2027-01-31", text)
        self.assertIn("--deadline is a date like", self.error(
            "usage", "send", "gart", "--type", "contrato", "--title", "T", "--deadline", "2027-02-30", cwd=self.grun))
        self.step("withdraw", message, self.grun)
        self.refused("after_final", "deadline", message, "9999-12-31", cwd=self.grun)


class TransitionsTest(MessagesTestCase):
    def test_the_whole_cycle(self):
        sent = self.send()
        message, short = sent["message"], sent["short"]
        acked = self.step("ack", short, self.gart)
        self.assertEqual(set(acked), {"message", "short", "event", "event_id", "status", "commit", "attempts"})
        self.assertEqual((acked["message"], acked["short"], acked["event"], acked["status"]),
                         (message, short, "ack", "seen"))
        accepted = self.step("accept", short, self.gart, "--person")
        self.assertEqual((accepted["event"], accepted["status"]), ("accept", "accepted"))
        self.hand(message, "deliver", "acme/gart", {"delivery": {"commit": "a" * 40}})
        self.assertEqual(self.state(message), "delivered")
        closed = self.step("close", short, self.grun, "--reason", "works")
        self.assertEqual((closed["event"], closed["status"]), ("close", "closed"))
        events = {event["event"]: event for event in self.events()}
        self.assertEqual({name: (event["repo"], event["actor"]["kind"]) for name, event in events.items()},
                         {"created": ("acme/galivelop-grun", "agent"), "ack": ("acme/gart", "agent"),
                          "accept": ("acme/gart", "person"), "deliver": ("acme/gart", "agent"),
                          "close": ("acme/galivelop-grun", "agent")})
        self.assertEqual(events["close"]["data"], {"reason": "works"})
        self.assertEqual(events["ack"]["data"], {})
        for event in events.values():
            self.assertEqual(schemas.validate(event), [])
        self.assertEqual(core.compute(self.events()).ignored, [])

    def test_text_output_of_every_transition(self):
        cases = []
        message = self.send()["message"]
        cases.append((("ack", message), self.gart, "ack", "seen"))
        cases.append((("accept", message, "--person"), self.gart, "accept", "accepted"))
        other = self.send(title="Other")["message"]
        self.step("ack", other, self.gart)
        cases.append((("reject", other, "--person", "--reason", "no"), self.gart, "reject", "rejected"))
        third = self.send(title="Third")["message"]
        cases.append((("reply", third, "Hello"), self.grun, "reply", "open"))
        cases.append((("wait", third, "gart@2"), self.grun, "wait", "waiting"))
        cases.append((("withdraw", third), self.grun, "withdraw", "withdrawn"))
        for args, cwd, event, status in cases:
            with self.subTest(args=args):
                code, out, err = self.run_cli(*args, cwd=cwd)
                self.assertEqual((code, err), (0, ""))
                self.assertRegex(out, rf"^gvsd: P-[0-9a-z]{{6}} {event} written \(now {status}, commit [0-9a-f]{{7}}\)\n$")
        self.assertEqual(self.state(message), "accepted")

    def test_commit_messages_are_short_and_in_english(self):
        sent = self.send(title="A very long title " * 10 + "\nwith a second line")
        subject = git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()
        self.assertRegex(subject, rf"^request {sent['short']} to acme/gart: A very long title A very long title .*\.\.\.$")
        self.assertLess(len(subject), 100)
        short = sent["short"]
        for args, cwd, expected in ((("ack", short), self.gart, f"ack {short}"),
                                    (("reject", short, "--person"), self.gart, f"reject {short}")):
            self.succeeds(*args, cwd=cwd)
            self.pushed += 1
            self.assertEqual(git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip(), expected)
        other = self.send(title="Other")["short"]
        self.step("reply", other, self.grun, "hello")
        self.assertEqual(git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip(), f"reply {other}")
        self.succeeds("wait", other, "gart@0.4", cwd=self.grun)
        self.assertEqual(git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip(),
                         f"wait {other} for acme/gart@0.4")

    def test_accept_and_reject_are_the_persons_decision(self):
        message = self.send()["message"]
        self.step("ack", message, self.gart)
        for name in ("accept", "reject"):
            with self.subTest(name=name):
                text = self.error("usage", name, message, cwd=self.gart)
                self.assertIn("person's decision", text)
                self.assertIn("--person", text)
                code, out, err = self.run_cli(name, message, cwd=self.gart)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("gvsd: error [usage]", err)
        self.assert_no_commit()
        self.assertEqual(self.state(message), "seen")

    def test_person_reject_with_a_reason(self):
        message = self.send()["message"]
        self.step("ack", message, self.gart)
        document = self.step("reject", message, self.gart, "--person", "--reason", "out of scope")
        self.assertEqual(document["status"], "rejected")
        reject = [event for event in self.events() if event["event"] == "reject"][0]
        self.assertEqual((reject["actor"]["kind"], reject["data"]), ("person", {"reason": "out of scope"}))
        self.refused("after_final", "accept", message, "--person", cwd=self.gart)
        self.refused("after_final", "withdraw", message, cwd=self.grun)

    def test_the_person_flag_is_only_for_accept_and_reject(self):
        message = self.send()["message"]
        self.error("usage", "ack", message, "--person", cwd=self.gart)
        self.error("usage", "accept", message, "--person", "--reason", "x", cwd=self.gart)
        self.assert_no_commit()

    def test_withdraw_from_several_states(self):
        open_ = self.send()["message"]
        seen = self.send(title="seen")["message"]
        self.step("ack", seen, self.gart)
        accepted = self.accepted()
        delivered = self.delivered()
        waiting = self.send("--wait", "gart@9", title="waiting")["message"]
        for message, before in ((open_, "open"), (seen, "seen"), (accepted, "accepted"), (delivered, "delivered"),
                                (waiting, "waiting")):
            with self.subTest(before=before):
                self.assertEqual(self.state(message), before)
                document = self.step("withdraw", message, self.grun, "--reason", f"from {before}")
                self.assertEqual(document["status"], "withdrawn")
        self.refused("after_final", "withdraw", open_, cwd=self.grun)
        self.refused("after_final", "close", delivered, cwd=self.grun)
        self.refused("after_final", "ack", open_, cwd=self.gart)

    def test_reply_from_both_sides_keeps_the_status(self):
        sent = self.send()
        message = sent["message"]
        self.assertEqual(self.step("reply", message, self.grun, "Question?")["status"], "open")
        self.step("ack", message, self.gart)
        self.assertEqual(self.step("reply", message, self.gart, "Answer.")["status"], "seen")
        replies = self.result().messages[message].replies
        self.assertEqual([(r.repo, r.text) for r in replies], [("acme/galivelop-grun", "Question?"),
                                                                ("acme/gart", "Answer.")])
        for event in self.events():
            self.assertEqual(schemas.validate(event), [])

    def test_reply_text_from_a_file_and_stdin(self):
        message = self.send()["message"]
        (self.grun / "reply.md").write_text("From a file\n", encoding="utf-8")
        self.step("reply", message, self.grun, "--text-file", "reply.md")
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(["reply", message, "--text-file", "-", "--json"], env=self.env, cwd=self.grun,
                        query=self.query, stdout=out, stderr=err, stdin=io.StringIO("From stdin"))
        self.assertEqual((code, err.getvalue()), (0, ""), out.getvalue())
        self.assertEqual([reply.text for reply in self.result().messages[message].replies],
                         ["From a file", "From stdin"])

    def test_text_that_looks_like_an_option_goes_after_the_separator(self):
        """Lo que hace la app (h5-app.md §Llamar a `gvsd`): opciones primero, `--reason=<texto>` y `--` antes de los
        posicionales, así que un texto que empieza por `-` llega tal cual y no se lee como opción."""
        message = self.send()["message"]
        for args in (["reply", "--json", "--via", "gvsd-app", "--", message, "--help"],
                     ["reply", "--json", "--", message, "--text-file=/etc/hostname"],
                     ["withdraw", "--json", "--reason=-nope", "--", message]):
            code, out, err = self.run_cli(*args, cwd=self.grun)
            self.assertEqual((code, err), (0, ""), out)
            self.assertEqual(json.loads(out)["message"], message)
        replies = self.result().messages[message].replies
        self.assertEqual([reply.text for reply in replies], ["--help", "--text-file=/etc/hostname"])
        withdraw = [event for event in self.events() if event["event"] == "withdraw"]
        self.assertEqual([event["data"]["reason"] for event in withdraw], ["-nope"])

    def test_reply_arguments(self):
        message = self.send()["message"]
        (self.grun / "reply.md").write_text("x", encoding="utf-8")
        self.assertIn("reply as an argument", self.error("usage", "reply", message, cwd=self.grun))
        self.assertIn("not both", self.error("usage", "reply", message, "x", "--text-file", "reply.md", cwd=self.grun))
        self.assertIn("reply is empty", self.error("usage", "reply", message, "  ", cwd=self.grun))
        self.error("usage", "reply", cwd=self.grun)
        self.assert_no_commit()

    def test_reply_of_a_third_repo_is_wrong_repo(self):
        message = self.send()["message"]
        self.succeeds("repo", "add", "acme/stranger")
        self.pushed = self.commits()
        stranger = self.work("stranger", STRANGER)
        self.refused("wrong_repo", "reply", message, "hi", cwd=stranger)
        self.refused("wrong_repo", "ack", message, cwd=stranger)

    def test_reply_after_a_final_state(self):
        message = self.send()["message"]
        self.step("withdraw", message, self.grun)
        self.refused("after_final", "reply", message, "late", cwd=self.gart)

    def test_wait_on_an_open_request(self):
        message = self.send()["message"]
        document = self.step("wait", message, self.grun, "gart@0.4")
        self.assertEqual((document["event"], document["status"]), ("wait", "waiting"))
        wait = [event for event in self.events() if event["event"] == "wait"][0]
        self.assertEqual(wait["data"], {"wait": {"repo": "acme/gart", "version": "0.4"}})
        self.assertEqual(schemas.validate(wait), [])
        self.refused("waiting", "ack", message, cwd=self.gart)
        # y se cambia con otro `wait`
        self.assertEqual(self.step("wait", message, self.grun, "grun@1.0")["status"], "waiting")

    def test_a_wait_that_a_later_dated_one_would_override_is_refused(self):
        message = self.send()["message"]
        self.hand(message, "wait", "acme/galivelop-grun", {"wait": {"repo": "acme/gart", "version": "9"}},
                  at=FAR_FUTURE)
        text = self.refused("clock", "wait", message, "gart@0.4", cwd=self.grun)
        self.assertIn("would override", text)

    def test_wait_refusals(self):
        message = self.send()["message"]
        self.succeeds("repo", "add", "acme/third")
        self.pushed += 1
        third = self.work("third", "https://github.com/acme/Third")
        self.refused("wrong_repo", "wait", message, "gart@0.4", cwd=third)
        for bad in ("gart", "gart@v1", "@1"):
            self.assertIn("<repo>@<version>", self.error("usage", "wait", message, bad, cwd=self.grun))
        self.assertIn("gvsd repo add acme/new", self.error("unknown_repo", "wait", message, "acme/new@1", cwd=self.grun))
        self.error("unknown_repo", "wait", message, "nope@1", cwd=self.grun)
        self.assert_no_commit()
        self.step("ack", message, self.gart)
        self.step("accept", message, self.gart, "--person")
        self.hand(message, "deliver", "acme/gart", {"delivery": {"version": "0.4"}})
        self.refused("invalid_transition", "wait", message, "gart@0.4", cwd=self.grun)

    def test_the_destination_sets_a_wait_on_a_seen_request(self):
        message = self.send()["message"]
        self.step("ack", message, self.gart)
        self.assertEqual(self.step("wait", message, self.gart, "grun@1.0")["status"], "waiting")
        self.refused("waiting", "accept", message, "--person", cwd=self.gart)

    def test_send_with_a_wait_blocks_the_destination_until_the_version_is_announced(self):
        message = self.send("--wait", "gart@0.4")["message"]
        text = self.refused("waiting", "ack", message, cwd=self.gart)
        self.assertIn("acme/gart@0.4", text)
        self.assertEqual(self.state(message), "waiting")
        # una versión menor no la cumple; una mayor, sí
        announce = self.hand(ids.new_ulid(), "created", "acme/gart",
                             {"channel": "announcement", "title": "gart 0.3", "version": "0.3"})
        self.refused("waiting", "ack", message, cwd=self.gart)
        self.hand(ids.new_ulid(), "created", "acme/gart",
                  {"channel": "announcement", "title": "gart 0.4.1", "version": "0.4.1"})
        self.assertEqual(self.state(message), "open")
        self.assertEqual(self.step("ack", message, self.gart)["status"], "seen")
        self.assertEqual(announce["event"], "created")

    def test_invalid_transitions_carry_the_core_reason_and_leave_no_commit(self):
        message = self.send()["message"]
        self.refused("wrong_repo", "ack", message, cwd=self.grun)
        self.refused("invalid_transition", "accept", message, "--person", cwd=self.gart)
        self.refused("invalid_transition", "reject", message, "--person", cwd=self.gart)
        self.refused("wrong_repo", "accept", message, "--person", cwd=self.grun)
        self.refused("wrong_repo", "close", message, cwd=self.gart)
        self.refused("invalid_transition", "close", message, cwd=self.grun)
        self.refused("wrong_repo", "withdraw", message, cwd=self.gart)
        self.step("ack", message, self.gart)
        self.refused("invalid_transition", "ack", message, cwd=self.gart)
        self.refused("wrong_repo", "accept", message, "--person", cwd=self.grun)
        self.refused("invalid_transition", "close", message, cwd=self.grun)
        self.step("accept", message, self.gart, "--person")
        self.refused("invalid_transition", "accept", message, "--person", cwd=self.gart)
        self.refused("invalid_transition", "reject", message, "--person", cwd=self.gart)
        self.refused("invalid_transition", "ack", message, cwd=self.gart)
        self.refused("invalid_transition", "close", message, cwd=self.grun)
        self.assertEqual(core.compute(self.events()).ignored, [])

    def test_a_refusal_in_text_mode_goes_to_stderr(self):
        message = self.send()["message"]
        self.pushed = self.commits()
        code, out, err = self.run_cli("ack", message, cwd=self.grun)
        self.assertEqual((code, out), (1, ""))
        self.assertRegex(err, rf"^gvsd: error \[not_allowed\]: ack on P-[0-9a-z]{{6}} is not allowed \(wrong_repo\): ")
        self.assert_no_commit()

    def test_message_ids(self):
        sent = self.send()
        message, short = sent["message"], sent["short"]
        for given in (short, short.upper(), short[2:], short[2:].upper(), message, message.lower()):
            with self.subTest(given=given):
                self.assertEqual(self.succeeds("reply", given, "x", cwd=self.grun)["message"], message)
                self.pushed += 1
        self.assertEqual(len(self.result().messages[message].replies), 6)
        self.error("unknown_message", "ack", "P-000000", cwd=self.gart)
        self.error("unknown_message", "ack", "0" * 26, cwd=self.gart)
        self.error("unknown_message", "ack", "A-" + message[-6:].lower(), cwd=self.gart)  # otra letra de Canal
        self.error("usage", "ack", "nope", cwd=self.gart)
        self.assert_no_commit()

    def test_ambiguous_id(self):
        suffix = "ABCDEF"
        first = ids.new_ulid()[:20] + suffix
        second = ids.new_ulid()[:20] + suffix
        for message, title in ((first, "one"), (second, "two")):
            self.hand(message, "created", "acme/galivelop-grun",
                      {"channel": "request", "to": "acme/gart", "title": title, "request_type": "otro"})
        text = self.error("ambiguous_id", "ack", suffix.lower(), cwd=self.gart)
        self.assertIn(first, text)
        self.assertIn(second, text)
        self.assertEqual(self.succeeds("ack", first, cwd=self.gart)["message"], first)

    def test_unregistered_acting_repo(self):
        message = self.send()["message"]
        stranger = self.work("stranger", STRANGER)
        self.assertIn("gvsd repo add acme/stranger", self.error("unknown_repo", "ack", message, cwd=stranger))
        self.assertIn("gvsd repo add acme/stranger", self.error("unknown_repo", "reply", message, "x", cwd=stranger))
        self.assert_no_commit()

    def test_every_command_takes_the_common_options_but_no_refresh(self):
        for args in (("send", "gart", "--type", "otro", "--title", "t"), ("notify", "gart", "--title", "t"),
                     ("ack", "x"), ("accept", "x"), ("reject", "x"), ("close", "x"), ("withdraw", "x"),
                     ("reply", "x", "t"), ("wait", "x", "gart@1")):
            with self.subTest(args=args):
                parsed = cli._parser().parse_args([*args, "--json", "--data", "d", "--repo", "r", "--via", "v"])
                self.assertEqual((parsed.json, parsed.data, parsed.repo, parsed.via), (True, "d", "r", "v"))
                self.error("usage", *args, "--no-refresh", cwd=self.grun)
        self.assert_no_commit()


class ClockTest(MessagesTestCase):
    def test_an_event_that_would_invalidate_an_earlier_one_is_refused(self):
        message = self.send()["message"]
        # el reloj de otra máquina iba adelantado: su `ack` queda «en el futuro» de lo que escribimos ahora
        self.hand(message, "ack", "acme/gart", {}, at=FAR_FUTURE)
        text = self.refused("clock", "withdraw", message, cwd=self.grun)
        self.assertIn("clocks", text)
        self.assertEqual(self.state(message), "seen")


class RaceTest(MessagesTestCase):
    def other_home(self, name="gvsd-b"):
        return dict(self.env, GVSD_HOME=str(self.root / name))

    def run_with(self, env, *args, cwd):
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(list(args), env=env, cwd=cwd, query=self.query, gh=self.gh, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def seen(self):
        message = self.send()["message"]
        self.step("ack", message, self.gart)
        return message

    def test_the_remote_moves_between_the_read_and_the_push(self):
        """Determinista: otro clon da su `accept` mientras este ya leyó; tras el reintento, `not_allowed`."""
        message = self.seen()
        real, calls, inner = ops.transition, [], []

        def racing(*args, **kwargs):
            op = real(*args, **kwargs)

            def wrapped(snapshot):
                if not calls:
                    calls.append(1)
                    inner.append(self.run_with(self.other_home(), "accept", message, "--person", "--json",
                                               "--data", self.remote, cwd=self.gart))
                return op(snapshot)
            return wrapped

        with mock.patch.object(ops, "transition", racing):
            code, out, err = self.run_cli("accept", message, "--person", "--json", cwd=self.gart)
        self.assertEqual(inner[0][0], 0, inner)
        error = json.loads(out)["error"]
        self.assertEqual((code, err, error["code"], error["reason"]), (1, "", "not_allowed", "invalid_transition"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(sum(event["event"] == "accept" for event in self.events()), 1)
        self.assertEqual(self.state(message), "accepted")
        self.assertEqual(core.compute(self.events()).ignored, [])

    def test_two_accepts_at_once_from_two_clones(self):
        message = self.seen()
        self.pushed = self.commits()
        results, barrier = [], threading.Barrier(2)

        def accept(name):
            barrier.wait()
            results.append(self.run_with(self.other_home(name), "accept", message, "--person", "--json",
                                         "--data", self.remote, cwd=self.gart))

        threads = [threading.Thread(target=accept, args=(name,)) for name in ("gvsd-b", "gvsd-c")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(120)
        self.assertEqual(len(results), 2)
        codes = sorted(code for code, out, err in results)
        self.assertEqual(codes, [0, 1], results)
        [(_, out, err)] = [result for result in results if result[0] == 1]
        error = json.loads(out)["error"]
        self.assertEqual((err, error["code"], error["reason"]), ("", "not_allowed", "invalid_transition"))
        self.assertEqual(sum(event["event"] == "accept" for event in self.events()), 1)
        self.assertEqual(self.commits(), self.pushed + 1)
        self.assertEqual(self.state(message), "accepted")


if __name__ == "__main__":
    unittest.main()
