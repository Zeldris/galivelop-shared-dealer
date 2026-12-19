import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gvsd import change, consumes, datarepo, git, ids, ops, schemas
from gvsd.datarepo import DataRepo, Snapshot, Write
from gvsd.errors import GvsdError
from tests.test_cli_messages import FAR_FUTURE, MessagesTestCase

OWNER_NAME = consumes.namespaces()["grun"]
OWNER, GWORLD, GVOICE = f"acme/{OWNER_NAME}", "acme/gworld", "acme/gvoice"
PATH = "schemas/grun.lock.2.json"
T0, T1, T2 = (f"2026-12-17T10:00:00.{n:03d}Z" for n in (0, 1, 2))


class PlanTest(unittest.TestCase):
    def bad(self, text, *args):
        with self.assertRaises(GvsdError) as caught:
            change.plan(*args)
        self.assertEqual(caught.exception.code, "usage")
        self.assertIn(text, caught.exception.message)

    def test_what_changes(self):
        for args, following, breaking in ((("grun.lock/1", None, False), "grun.lock/1", False),
                                          (("grun.lock/1", "grun.lock/2", False), "grun.lock/2", True),
                                          (("grun.lock/1", "grun.lock/3", True), "grun.lock/3", True),
                                          (("grun.lock/0", None, False), "grun.lock/0", False),
                                          (("grun.lock/0", None, True), "grun.lock/0", True),
                                          (("grun.lock/0", "grun.lock/1", False), "grun.lock/1", True)):
            with self.subTest(args=args):
                self.assertEqual(change.plan(*args), {"current": args[0], "next": following, "breaking": breaking})

    def test_a_contract_id_has_the_length_of_the_event(self):
        long = "grun.l" + "o" * 190 + "/1"
        self.assertEqual(len(long), 198)
        change.plan(long, None, False)
        for args in ((long + "000", None, False), ("grun.lock/1", "grun.l" + "o" * 195 + "/2", False)):
            with self.subTest(args=args):
                self.bad("more than 200 characters", *args)

    def test_what_is_usage(self):
        self.bad("not a contract id", "grun.lock", None, False)
        self.bad("not a contract id", "grun.lock/1", "lock/2", False)
        self.bad("needs a higher version", "grun.lock/1", None, True)
        self.bad("not another version of", "grun.lock/1", "grun.other/2", False)
        self.bad("not a higher version than", "grun.lock/1", "grun.lock/1", False)
        self.bad("not a higher version than", "grun.lock/2", "grun.lock/1", False)
        self.bad("not a higher version than", "grun.lock/0", "grun.lock/0", True)


class MaxConsumersTest(unittest.TestCase):
    def test_the_limit_is_the_max_items_of_repos_in_the_event(self):
        folder = Path(change.__file__).parent / "schemas"
        schema = json.loads((folder / "gvsd.event.1.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["$defs"]["repos"]["maxItems"], change.MAX_CONSUMERS)
        self.assertEqual(schema["$defs"]["contractId"]["maxLength"], change.MAX_CONTRACT)
        self.assertRegex("a" * change.MIN_COMMIT, schema["$defs"]["commit"]["pattern"])
        self.assertNotRegex("a" * (change.MIN_COMMIT - 1), schema["$defs"]["commit"]["pattern"])


class SchemaContentTest(unittest.TestCase):
    def bad(self, code, text, path, content):
        with self.assertRaises(GvsdError) as caught:
            change.check_schema(path, content, "grun.lock/2")
        self.assertEqual(caught.exception.code, code, caught.exception.message)
        self.assertIn(text, caught.exception.message)

    def test_json_needs_the_id(self):
        change.check_schema("a.json", b'{"$id": "grun.lock/2"}', "grun.lock/2")
        change.check_schema("a.json", b'\xef\xbb\xbf{"$id": "grun.lock/2"}', "grun.lock/2")
        self.bad("wrong_schema", 'its $id is "grun.lock/1"', "a.json", b'{"$id": "grun.lock/1"}')
        self.bad("wrong_schema", "its $id is 7", "a.json", b'{"$id": 7}')
        self.bad("wrong_schema", "it has no $id", "a.JSON", b"{}")
        self.bad("wrong_schema", "it has no $id", "a.json", b"[]")
        self.bad("wrong_schema", "it has no $id", "a.schema", b"{}")  # es JSON aunque no se llame así

    def test_a_json_that_cannot_be_read_is_usage(self):
        for content in (b"", b"{", b'{"$id": "\xff"}', b"[" * 200000):
            with self.subTest(content=content[:10]):
                self.bad("usage", "not valid JSON in UTF-8", "a.json", content)

    def test_what_is_not_json_is_not_checked(self):
        for content in (b"# Lock 2\n", b"\xff\x00", b"42", b""):
            change.check_schema("lock.md", content, "grun.lock/2")


class ChangeTestCase(MessagesTestCase):
    """El Dueño de `grun.*` con su código en un checkout, y dos Repos que declaran `grun.lock/1`."""

    def setUp(self):
        super().setUp()
        self.succeeds("repo", "add", OWNER, "--short", "owner")
        self.succeeds("repo", "add", GWORLD)
        self.succeeds("repo", "add", GVOICE)
        self.tags_remote(OWNER_NAME)
        self.code = self.work("owner-code", f"https://github.com/acme/{OWNER_NAME}")
        for args in (("checkout", "-q", "-b", "main"), ("config", "user.name", "t"),
                     ("config", "user.email", "t@invalid")):
            git.run(*args, cwd=self.code)
        self.draft = self.commit({PATH: '{"$id": "grun.lock/2"}', "schemas/grun.lock.1.json": '{"$id": "grun.lock/1"}',
                                  "lock.md": "# Lock 2", "bad.json": "{"})
        self.push()
        self.declare(GWORLD)
        self.declare(GVOICE)
        self.pushed = self.commits()

    def declare(self, repo, contract="grun.lock/1"):
        self.succeeds("consumes", "add", contract, "--repo", repo)
        self.pushed += 1

    def commit(self, files):
        for name, text in files.items():
            (self.code / name).parent.mkdir(parents=True, exist_ok=True)
            (self.code / name).write_text(text, encoding="utf-8")
        git.run("add", "-A", cwd=self.code)
        git.run("commit", "-q", "-m", "x", cwd=self.code)
        return git.run("rev-parse", "HEAD", cwd=self.code).stdout.strip()

    def push(self):
        git.run("push", "-q", "origin", "main", cwd=self.code)

    def args(self, *extra, contract="grun.lock/1", to="grun.lock/2", commit=None, schema=PATH, repo="owner"):
        return ("change", contract, *(("--to", to) if to else ()), "--title", "Lock 2", "--commit",
                commit or self.draft, "--schema", schema, "--repo", repo,
                *(() if {"--body", "--body-file"} & set(extra) else ("--body", "why")), *extra)

    def change(self, *extra, **kwargs):
        document = self.succeeds(*self.args(*extra, **kwargs), cwd=self.code)
        self.assert_one_commit()
        return document

    def data(self, document):
        return next(e for e in self.events() if e["id"] == document["event_id"])["data"]

    def bad(self, code, text, *args, cwd=None):
        """Un error con su código y su motivo, sin commit; devuelve el mensaje."""
        status, out, err = self.run_cli(*args, "--json", cwd=cwd or self.code)
        self.assertEqual(status, 1, out)
        error = json.loads(out)["error"]
        self.assertEqual(error["code"], code, error["message"])
        self.assertIn(text, error["message"])
        self.assert_no_commit()
        return error

    def message(self, document):
        return self.result().messages[document["message"]]

    def write_file(self, path, document):
        DataRepo.open(self.remote, env=self.env, cwd=self.root, query=self.query).write(
            lambda snapshot: Write({path: document}, "test"))
        self.pushed += 1


class CreateTest(ChangeTestCase):
    def test_the_event(self):
        document = self.change(commit=self.draft[:8])
        self.assertEqual(set(document), {"message", "short", "event", "event_id", "status", "commit", "attempts"})
        self.assertRegex(document["short"], "^C-[0-9a-z]{6}$")
        self.assertEqual((document["event"], document["status"]), ("created", "open"))
        [event] = self.events()
        self.assertEqual(schemas.validate(event), [])
        self.assertEqual((event["repo"], event["actor"]["kind"]), (OWNER, "agent"))
        self.assertEqual(event["data"], {
            "channel": "change", "title": "Lock 2", "body": "why", "consumers": [GVOICE, GWORLD],
            "contract": {"current": "grun.lock/1", "next": "grun.lock/2", "breaking": True},
            "draft": {"commit": self.draft, "schema": PATH}})

    def test_a_draft_commit_has_seven_digits_at_least(self):
        for short in ("abcd", "abcde", "abcdef"):
            with self.subTest(commit=short):
                self.bad("usage", "7 to 64 hexadecimal digits", *self.args(commit=short))
        self.bad("usage", "more than 200 characters", *self.args(contract="grun.l" + "o" * 195 + "/1", to=None))
        self.change(commit=self.draft[:7])

    def test_text_and_body_file(self):
        (self.code / "b.md").write_text("from a file", encoding="utf-8")
        status, out, err = self.run_cli(*self.args("--body-file", "b.md"), cwd=self.code)
        self.assertEqual((status, err), (0, ""))
        self.assertRegex(out, rf"^gvsd: C-\w{{6}} contract change sent to its consumers: {GVOICE}, {GWORLD} \(now open, ")
        self.assertEqual(self.events()[0]["data"]["body"], "from a file")

    def test_the_body_is_required(self):
        self.bad("usage", "needs a body", *(word for word in self.args() if word not in ("--body", "why")))

    def test_compatible_and_provisional(self):
        document = self.change(to=None, schema="schemas/grun.lock.1.json")
        self.assertEqual(self.data(document)["contract"],
                         {"current": "grun.lock/1", "next": "grun.lock/1", "breaking": False})
        self.bad("wrong_schema", "not the schema of grun.lock/1", *self.args(to=None))
        self.declare(GWORLD, "grun.plan/0")
        document = self.change("--breaking", contract="grun.plan/0", to=None, schema="lock.md")
        self.assertEqual(self.data(document)["contract"],
                         {"current": "grun.plan/0", "next": "grun.plan/0", "breaking": True})
        self.bad("usage", "needs a higher version", *self.args("--breaking", to=None))

    def test_not_owner_names_the_real_one(self):
        self.bad("not_owner", f"belongs to {OWNER}, not to acme/gart", *self.args(repo="gart"))
        self.declare(GWORLD, "gimg.prompt/1")
        error = self.bad("not_owner", consumes.namespaces()["gimg"], *self.args(contract="gimg.prompt/1", to=None))
        self.assertNotIn("acme/" + consumes.namespaces()["gimg"], error["message"])  # no está dado de alta

    def test_a_namespace_outside_the_table_warns(self):
        self.declare(GWORLD, "other.thing/1")
        self.declare(OWNER, "other.thing/1")  # el propio Dueño no es Consumidor de su cambio
        status, out, err = self.run_cli(*self.args("--json", contract="other.thing/1", to=None, schema="lock.md"),
                                        cwd=self.code)
        self.assertEqual(status, 0, out)
        self.assertEqual(err.count("warning"), 1, err)
        self.assertIn("'other' is not in the table", err)
        self.assertEqual(self.data(json.loads(out))["consumers"], [GWORLD])

    def test_also(self):
        document = self.change("--also", "gart", "--also", "acme/gart", "--also", "gworld")
        self.assertEqual(self.data(document)["consumers"], ["acme/gart", GVOICE, GWORLD])
        self.bad("unknown_repo", "gvsd repo add acme/nobody", *self.args("--also", "acme/nobody"))
        self.bad("unknown_repo", "no repo has the short name", *self.args("--also", "nobody"))
        error = self.bad("not_allowed", "cannot be its consumer", *self.args("--also", "owner"))
        self.assertEqual(error["reason"], "same_repo")

    def test_no_consumers(self):
        self.bad("no_consumers", "--also", *self.args(contract="grun.plan/1", to=None, schema="lock.md"))
        self.write_file(consumes.path("acme/gone"), {"kind": "gvsd.consumes/1", "repo": "acme/gone",
                                                     "contracts": [{"id": "grun.plan/1", "added": T0}]})
        self.bad("no_consumers", "acme/gone declares grun.plan/1 but is not registered",
                 *self.args(contract="grun.plan/1", to=None, schema="lock.md"))
        self.change("--also", "gart", contract="grun.other/1", to=None, schema="lock.md")

    def test_one_that_declares_without_being_registered_is_left_out_with_a_warning(self):
        self.write_file(consumes.path("acme/gone"), {"kind": "gvsd.consumes/1", "repo": "acme/gone",
                                                     "contracts": [{"id": "grun.lock/1", "added": T0}]})
        status, out, err = self.run_cli(*self.args("--json"), cwd=self.code)
        self.assertEqual((status, err.count("warning")), (0, 1), err)
        self.assertIn("acme/gone declares grun.lock/1 but is not registered", err)
        self.assertEqual(self.data(json.loads(out))["consumers"], [GVOICE, GWORLD])

    def test_declared_files_that_cannot_be_read_are_said(self):
        snapshot = Snapshot(repos={GWORLD: {}}, consumes={}, problems=[("consumes/acme__x.json", "invalid")], events=[],
                            members={}, stale=False, synced=None, head="")
        self.assertEqual(change._consumers("grun.lock/1", OWNER, (), snapshot)[0], [])
        self.assertIn("consumes/acme__x.json is invalid", change._consumers("grun.lock/1", OWNER, (), snapshot)[1][0])

    def test_too_many_consumers(self):
        repos = [f"acme/r{n}" for n in range(201)]
        with mock.patch.object(change, "_consumers", return_value=(repos, [])):
            error = self.bad("not_allowed", "at most 200", *self.args())
        self.assertEqual(error["reason"], "bad_content")

    def test_two_changes_of_the_same_contract(self):
        self.assertNotEqual(self.change()["message"], self.change()["message"])

    def test_the_commit_is_on_the_remote(self):
        local = self.commit({"later.txt": "x"})
        self.bad("not_pushed", "not on any branch of origin", *self.args(commit=local))
        self.bad("not_pushed", "is not a commit", *self.args(commit="dead" * 10))
        self.bad("usage", "not a commit id", *self.args(commit="main"))

    def test_the_schema_is_in_the_commit(self):
        self.bad("usage", "is not in the commit", *self.args(schema="nope.json"))
        self.bad("usage", "is a folder", *self.args(schema="schemas"))
        self.bad("usage", "not valid JSON", *self.args(schema="bad.json"))
        self.bad("wrong_schema", 'its $id is "grun.lock/1"', *self.args(schema="schemas/grun.lock.1.json"))
        for path in ("../x.json", "/etc/x.json", "C:\\x.json", ""):
            with self.subTest(path=path):
                self.bad("usage", "not a path relative", *self.args(schema=path))
        (self.code / PATH).write_text("{}")  # se lee del commit, no del disco
        self.change(schema="./schemas\\grun.lock.2.json")

    def test_a_symbolic_link_is_not_a_schema(self):
        # el enlace se escribe en el índice: Windows no siempre deja crearlo en el disco
        blob = git.run("rev-parse", f"HEAD:{PATH}", cwd=self.code).stdout.strip()
        git.run("update-index", "--add", "--cacheinfo", f"120000,{blob},link.json", cwd=self.code)
        git.run("commit", "-q", "-m", "link", cwd=self.code)
        self.push()
        head = git.run("rev-parse", "HEAD", cwd=self.code).stdout.strip()
        self.bad("usage", "is a symbolic link", *self.args(commit=head, schema="link.json"))

    def test_it_runs_in_a_checkout_of_the_owner(self):
        self.bad("not_in_repo", f"the draft is checked in a checkout of {OWNER}", *self.args(), cwd=self.gart)
        self.bad("not_in_repo", "run `change` from a checkout of the owner", *self.args(), cwd=self.work("none"))

    def test_the_consumers_are_decided_in_the_write(self):
        """Otro declara el contrato entre la lectura previa y la escritura: entra."""
        write, done = DataRepo.write, []

        def late(repo, op, *args):
            if not done:
                done.append(True)
                self.declare("acme/gart")
            return write(repo, op, *args)
        with mock.patch.object(DataRepo, "write", late):
            document = self.succeeds(*self.args(), cwd=self.code)
        self.assertEqual(self.data(document)["consumers"], ["acme/gart", GVOICE, GWORLD])

    def test_with_permissions_it_takes_sending_to_every_consumer(self):
        git.run("config", "user.email", "ana@example.org", cwd=self.code)
        self.succeeds("members", "add", "ana@example.org", cwd=self.code)
        self.succeeds("members", "add", "bob@example.org", "--sends", f"{OWNER}:{GWORLD}", cwd=self.code)
        self.pushed = self.commits()
        git.run("config", "user.email", "bob@example.org", cwd=self.code)
        self.bad("not_permitted", GVOICE, *self.args())
        git.run("config", "user.email", "ana@example.org", cwd=self.code)
        self.change()


class AnswerTest(ChangeTestCase):
    def test_the_cycle_of_the_answers(self):
        sent = self.change()
        short = sent["short"]
        for repo in ("gworld", "gvoice"):
            self.step("ack", short, None, "--repo", repo)
        self.step("agree", short, None, "--repo", "gvoice", "--person", "--reason", "fine")
        self.step("object", short, None, "--repo", "gworld", "--person", "--reason", "lee pid")
        self.assertEqual(self.message(sent).consumer(GWORLD).open_objection, True)
        answer = self.succeeds("reply", short, "--objection", "gworld", "pid stays", "--repo", "owner")
        self.assert_one_commit()
        self.assertEqual((answer["event"], answer["status"]), ("reply", "open"))
        self.assertEqual(self.data(answer), {"text": "pid stays", "objection": GWORLD})
        message = self.message(sent)
        self.assertEqual([(c.repo, c.response, c.reason, c.answered) for c in message.consumers],
                         [(GVOICE, "agreed", "fine", False), (GWORLD, "objected", "lee pid", True)])
        self.assertEqual({e["event"]: e["actor"]["kind"] for e in self.events()},
                         {"created": "agent", "ack": "agent", "agree": "person", "object": "person", "reply": "agent"})
        self.step("agree", short, None, "--repo", "gworld", "--person")  # cambia su respuesta
        self.assertTrue(self.succeeds("check")["ok"])

    def test_the_person_decides(self):
        short = self.change()["short"]
        for kind in ("agree", "object"):
            self.bad("usage", f"{kind} is the person's decision, not an agent's: ask the person and, if they decide, "
                              f"run it again with --person", kind, short, "--repo", "gworld", "--reason", "x")
        self.bad("usage", "--reason", "object", short, "--repo", "gworld", "--person")
        self.bad("usage", "reason is empty", "object", short, "--repo", "gworld", "--person", "--reason", " ")

    def test_close(self):
        sent = self.change()
        short = sent["short"]
        close = ("close", short, "--repo", "owner")
        self.refused("invalid_transition", *close, "--person", "--reason", "x", cwd=None)
        self.hand(sent["message"], "publish", OWNER, {"version": "1"})
        self.assertIn("run it again with --person", self.refused("not_person", *close, "--reason", "x", cwd=None))
        self.assertIn("(--reason)", self.refused("bad_content", *close, "--person", cwd=None))
        self.refused("wrong_repo", "close", short, "--repo", "gworld", "--person", "--reason", "x", cwd=None)
        self.assertEqual(self.step("close", short, None, "--repo", "owner", "--person", "--reason", "x")["status"],
                         "closed")

    def test_close_of_a_request_with_and_without_person(self):
        for extra, kind in (((), "agent"), (("--person",), "person")):
            message = self.delivered()
            document = self.step("close", message, self.grun, *extra)
            self.assertEqual(document["status"], "closed")
            event = next(e for e in self.events() if e["id"] == document["event_id"])
            self.assertEqual((event["actor"]["kind"], event["data"]), (kind, {}))
        self.refused("channel_not_allowed", "close", self.notify()["message"], "--person", cwd=self.grun)

    def test_reply_to_an_objection(self):
        sent = self.change()
        short = sent["short"]
        reply = ("reply", short, "text", "--objection")
        owner = ("--repo", "owner")
        self.assertIn(f"{GWORLD} has no objection to answer: its answer is pending",
                      self.refused("invalid_transition", *reply, "gworld", *owner, cwd=None))
        self.assertIn("acme/gart is not a consumer", self.refused("bad_content", *reply, "gart", *owner, cwd=None))
        self.bad("unknown_repo", "no repo has the short name", *reply, "nobody", *owner)
        self.assertIn(f"only the owner of the contract, {OWNER}, answers an objection",
                      self.refused("wrong_repo", *reply, "gworld", "--repo", "gworld", cwd=None))
        request = self.send()
        self.bad("usage", f"{request['short']} is a request", "reply", request["short"], "x", "--objection", "gworld",
                 "--repo", "grun")
        self.step("reply", short, None, "a plain one", "--repo", "gworld")

    def test_the_text_of_a_reply_may_go_after_an_option(self):
        message = self.send()["message"]
        for words, text in ((("late",), "late"), (("--", "-late"), "-late")):
            code, out, err = self.run_cli("reply", message, "--json", "--repo", "grun", *words)
            self.assertEqual((code, err), (0, ""), out)
            self.assert_one_commit()
            self.assertEqual(self.data(json.loads(out)), {"text": text})
        self.bad("usage", "unrecognized arguments", "reply", message, "--repo", "grun", "two", "words")
        self.bad("usage", "unrecognized arguments", "reply", message, "--repo", "grun", "--nope")
        self.bad("usage", "unrecognized arguments", "reply", message, "--repo", "grun", "--objetion")
        code, out, err = self.run_cli("reply", message, "--json", "--repo", "grun", "--via", "t", "- point one")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.data(json.loads(out)), {"text": "- point one"})
        self.assert_one_commit()
        self.bad("usage", "unrecognized arguments", "reply", message, "one", "--repo", "grun", "two")
        self.bad("usage", "give the reply", "reply", message, "--repo", "grun")

    def test_the_reason_of_each_refusal(self):
        person = ("--person", "--reason", "x")
        compatible = self.change(to=None, schema="lock.md")["short"]
        for kind in ("agree", "object"):
            self.assertIn("a compatible change asks for no answer", self.refused(
                "invalid_transition", kind, compatible, "--repo", "gworld", *person, cwd=None))
        sent = self.change()
        short = sent["short"]
        self.assertIn("has not acknowledged it yet", self.refused("invalid_transition", "agree", short, "--repo",
                                                                  "gworld", *person, cwd=None))
        self.assertIn("acme/gart cannot agree it: it is not a consumer", self.refused(
            "wrong_repo", "agree", short, "--repo", "gart", *person, cwd=None))
        for kind, other in (("accept", "agree"), ("reject", "object")):
            self.assertIn(f"does not exist in the change channel: use `gvsd {other}`", self.refused(
                "channel_not_allowed", kind, short, "--repo", "gworld", "--person", cwd=None))
        for args in (("deliver", short, "--version", "1"), ("return", short, "--reason", "x")):
            self.assertIn(f"{args[0]} does not exist in the change channel", self.refused(
                "channel_not_allowed", *args, "--repo", "gworld", cwd=None))
        request, notice = self.send()["short"], self.notify()["short"]
        for kind, other in (("agree", "accept"), ("object", "reject")):
            self.assertIn(f"does not exist in the request channel: use `gvsd {other}`", self.refused(
                "channel_not_allowed", kind, request, *person, cwd=self.gart))
            self.assertIn("does not exist in the notice channel", self.refused(
                "channel_not_allowed", kind, notice, *person, cwd=self.gart))
        self.hand(sent["message"], "ack", GWORLD, {})
        self.hand(sent["message"], "publish", OWNER, {"version": "1"}, at=FAR_FUTURE)
        # publicado con un reloj adelantado: el motivo es que está publicado, no se cuela antes por instante
        self.assertIn("agree is not valid from published", self.refused(
            "invalid_transition", "agree", short, "--repo", "gworld", *person, cwd=None))
        self.refused("clock", "close", short, "--repo", "owner", *person, cwd=None)


class ClockTest(ChangeTestCase):
    """Lo que no es posterior a lo último del Consumidor no se escribe (`docs/design/h1-nucleo.md`)."""

    def setUp(self):
        super().setUp()
        self.id = ids.new_ulid()
        self.hand(self.id, "created", OWNER, {
            "channel": "change", "title": "t", "body": "b", "consumers": [GVOICE, GWORLD], "draft": {"commit": "abc1234", "schema": "s"},
            "contract": {"current": "grun.lock/1", "next": "grun.lock/2", "breaking": True}}, at=T0)

    def op(self, kind, repo, at, **extra):
        actor = {"kind": "person", "via": "t"}
        DataRepo.open(self.remote, env=self.env, cwd=self.root, query=self.query).write(
            ops.transition(repo, self.id, kind, actor, {}, now=lambda: at, **extra))
        self.pushed += 1

    def late(self, kind, repo, at, expected="clock", why=None, **extra):
        with self.assertRaises(ops.NotAllowed) as caught:
            self.op(kind, repo, at, reason=why, **extra)
        self.assertEqual(caught.exception.reason, expected, caught.exception.message)
        self.assert_no_commit()
        return caught.exception.message

    def test_agree_and_object(self):
        self.op("ack", GWORLD, T1)
        for kind in ("agree", "object"):
            for at in (T0, T1):
                with self.subTest(kind=kind, at=at):
                    self.assertIn(f"the last event on {GWORLD} is dated {T1}", self.late(kind, GWORLD, at, why="x"))
        self.op("object", GWORLD, T2, reason="x")  # un milisegundo después ya vale

    def test_the_answer_to_an_objection(self):
        self.hand(self.id, "ack", GWORLD, {}, at=T0)
        self.hand(self.id, "object", GWORLD, {"reason": "x"}, at=T1, actor="person")
        for at in (T0, T1):
            self.assertIn(f"the last event on {GWORLD}", self.late("reply", OWNER, at, text="a", objection="gworld"))
        self.op("reply", OWNER, T1, text="plain")  # el Hilo no pierde nada por ir a la vez
        self.op("reply", OWNER, T2, text="a", objection="gworld")
        self.assertTrue(self.result().messages[self.id].consumer(GWORLD).answered)

    def objections(self):
        """La Objeción A del Consumidor, y la contestación del Dueño ya preparada (leída, sin escribir)."""
        self.hand(self.id, "ack", GWORLD, {}, at=T0)
        self.hand(self.id, "object", GWORLD, {"reason": "a"}, at=T1, actor="person")
        reply = ops.transition(OWNER, self.id, "reply", {"kind": "person", "via": "t"}, {}, now=lambda: "2026-12-17T10:00:00.009Z",
                               text="a", objection="gworld")
        repo = DataRepo.open(self.remote, env=self.env, cwd=self.root, query=self.query)
        reply(repo.read())
        return repo, reply

    def again(self, repo, at):
        """La Objeción B del mismo Consumidor, subida por otro clon."""
        document = {"kind": "gvsd.event/1", "id": ids.new_ulid(), "message": self.id, "event": "object", "at": at,
                    "repo": GWORLD, "actor": {"kind": "person", "via": "test"}, "data": {"reason": "b"}}
        with tempfile.TemporaryDirectory() as home:
            other = DataRepo(self.remote, Path(home), query=self.query)
            other.write(lambda snapshot: Write({datarepo.event_path(self.id, document["id"], "object"): document}, "b"))
        self.pushed += 1

    def test_a_new_objection_between_the_read_and_the_write(self):
        repo, reply = self.objections()
        self.again(repo, T2)
        with self.assertRaises(ops.NotAllowed) as caught:
            repo.write(reply)
        self.assertEqual(caught.exception.reason, "clock", caught.exception.message)
        self.assertIn("objected again", caught.exception.message)
        self.assertIn("gvsd show", caught.exception.message)
        self.assertFalse(self.result().messages[self.id].consumer(GWORLD).answered)
        self.assert_no_commit()

    def test_a_new_objection_before_the_retry_of_a_rejected_push(self):
        repo, reply = self.objections()
        real = DataRepo._push
        calls = []

        def rejected(this, commit, base):
            if this is repo and not calls:
                calls.append(commit)
                self.again(repo, T2)  # el otro clon sube por su cuenta (su `_push` es el de verdad)
                return False
            return real(this, commit, base)
        repo._sleep = lambda *_: None
        with mock.patch.object(DataRepo, "_push", rejected):
            with self.assertRaises(ops.NotAllowed) as caught:
                repo.write(reply)
        self.assertEqual((caught.exception.reason, len(calls)), ("clock", 1), caught.exception.message)
        self.assertIn("objected again", caught.exception.message)
        self.assertFalse(self.result().messages[self.id].consumer(GWORLD).answered)

    def test_a_change_that_is_not_the_objection_does_not_stop_the_retry(self):
        repo, reply = self.objections()
        self.hand(self.id, "ack", GVOICE, {}, at=T2)
        repo.write(reply)
        self.pushed += 1
        self.assertTrue(self.result().messages[self.id].consumer(GWORLD).answered)

    def test_what_another_consumer_did_does_not_block(self):
        self.op("ack", GWORLD, T1)
        self.hand(self.id, "ack", GVOICE, {}, at=FAR_FUTURE)
        self.op("agree", GWORLD, T2)

    def test_an_ack(self):
        self.op("ack", GWORLD, T2)
        self.late("ack", GWORLD, T1, expected="invalid_transition")  # quien ya dio Acuse: el reloj no es el motivo
        self.assertIn("the last event of the message", self.late("ack", GVOICE, "2026-12-17T09:00:00.000Z"))

    def test_the_cli_with_a_consumer_ahead(self):
        self.hand(self.id, "ack", GWORLD, {}, at=FAR_FUTURE)
        self.refused("clock", "agree", self.id, "--repo", "gworld", "--person", cwd=None)


if __name__ == "__main__":
    unittest.main()
