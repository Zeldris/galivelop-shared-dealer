import json
import os
import time
import unittest
from unittest import mock

from gvsd import core, datarepo, git, ids, members, ops, schemas, views
from gvsd.datarepo import DataRepo
from tests import test_cli_repos as base_repos
from tests.test_cli_messages import SHORT, MessagesTestCase
from tests.test_members import entry, member
from tests.test_versions import recording

ULID_A = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
ULID_B = "01ARZ3NDEKTSV4RRFFQ69G5FAW"
OLD = "2020-01-01T00:00:00.000Z"


def network(launched):
    """Las órdenes de git que tocan la red (el Repo de datos o las etiquetas)."""
    return [args for args in launched if "fetch" in args or "ls-remote" in args or "clone" in args or "push" in args]


class ReadTestCase(MessagesTestCase):
    def read_json(self, kind, *args, **kwargs):
        return self.validated(self.succeeds(*args, **kwargs), kind)

    def seed_event(self, name, event, message=ULID_A, event_id=ULID_B, at=None, repo="acme/gart", data=None,
                   **extra):
        """Un evento escrito a mano en el remoto (también inválido), en su sitio."""
        document = {"kind": "gvsd.event/1", "id": event_id, "message": message, "event": event,
                    "at": at or ids.now_instant(), "repo": repo, "actor": {"kind": "agent", "via": "t"},
                    "data": data or {}, **extra}
        self.seed({datarepo.event_path(message, event_id, event): document}, mark=False)
        self.pushed += 1


class InboxTest(ReadTestCase):
    def test_json_and_text(self):
        message = self.send(title="Need it")["message"]
        document = self.read_json("gvsd.inbox/1", "inbox", cwd=self.gart)
        self.assertEqual((document["repo"], len(document["items"])), ("acme/gart", 1))
        item = document["items"][0]
        self.assertEqual((item["id"], item["action"], item["role"], item["status"]), (message, "ack", "destination", "open"))
        self.assertNotIn("stale", document)
        self.assertNotIn("ack", document)
        self.assertEqual(self.read_json("gvsd.inbox/1", "inbox", cwd=self.grun)["items"], [])
        code, out, err = self.run_cli("inbox", cwd=self.gart)
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0], "gvsd: inbox of acme/gart: 1 pending")
        self.assertRegex(lines[1], rf"^{SHORT}  ack      request/contrato  from acme/galivelop-grun  Need it$")
        code, out, err = self.run_cli("inbox", cwd=self.grun)
        self.assertEqual(out, "gvsd: inbox of acme/galivelop-grun: nothing pending\n")

    def test_acting_repo_by_option_and_unknown_short(self):
        self.send()
        self.assertEqual(len(self.read_json("gvsd.inbox/1", "inbox", "--repo", "gart")["items"]), 1)
        self.assertEqual(len(self.read_json("gvsd.inbox/1", "inbox", "--repo", "acme/unregistered")["items"]), 0)
        self.error("unknown_repo", "inbox", "--repo", "nope")
        self.error("not_in_repo", "inbox")

    def test_announcements_of_subscriptions_only_in_text(self):
        self.succeeds("subscribe", "gart", "--repo", "grun")
        self.succeeds("announce", "0.4", "--title", "Gart 0.4", "--repo", "gart")
        self.hand(ULID_A, "created", "acme/gart", {"channel": "announcement", "title": "Old", "version": "0.1"},
                  at=OLD)
        self.hand(ULID_B, "created", "acme/stranger", {"channel": "announcement", "title": "Other", "version": "1"})
        self.pushed = self.commits()
        document = self.read_json("gvsd.inbox/1", "inbox", cwd=self.grun)
        self.assertEqual(document["items"], [])
        code, out, err = self.run_cli("inbox", cwd=self.grun)
        self.assertEqual(out.splitlines()[1], "announcements of the last 30 days:")
        self.assertRegex(out.splitlines()[2], r"^N-[0-9a-z]{6}  acme/gart 0\.4  Gart 0\.4$")
        self.assertEqual(len(out.splitlines()), 3)

    def test_waiting_request_is_not_in_the_inbox(self):
        self.send("--wait", "gart@0.4")
        self.assertEqual(self.succeeds("inbox", "--json", cwd=self.gart)["items"], [])

    def test_ack_is_one_commit_and_the_second_is_unchanged(self):
        first = self.send(title="One")["message"]
        second = self.notify(title="Two")["message"]
        self.send(title="Three", type="otro")  # y uno que no es de gart
        self.hand(ULID_A, "created", "acme/gart", {"channel": "notice", "to": "acme/galivelop-grun", "title": "Mine"})
        self.pushed = self.commits()
        document = self.read_json("gvsd.inbox/1", "inbox", "--ack", cwd=self.gart)
        self.assert_one_commit()
        self.assertEqual(document["ack"]["action"], "acked")
        self.assertEqual(len(document["ack"]["messages"]), 3)
        self.assertEqual(document["ack"]["commit"], self.remote_head())
        self.assertEqual(document["ack"]["attempts"], 1)
        statuses = {item["id"]: (item["status"], item["action"]) for item in document["items"]}
        self.assertEqual(statuses[first], ("seen", "decide"))
        self.assertNotIn(second, statuses)  # un Aviso con Acuse es final
        self.assertEqual(self.state(second), "seen")
        acks = [e for e in self.events() if e["event"] == "ack"]
        self.assertEqual(len(acks), 3)
        self.assertEqual({e["repo"] for e in acks}, {"acme/gart"})
        self.assertEqual(self.subject(), "ack " + ", ".join(m["short"] for m in document["ack"]["messages"]))
        again = self.read_json("gvsd.inbox/1", "inbox", "--ack", cwd=self.gart)
        self.assert_no_commit()
        self.assertEqual(again["ack"], {"action": "unchanged", "messages": [], "commit": None, "attempts": None})
        self.assertEqual(len(again["items"]), 2)

    def subject(self):
        from gvsd import git
        return git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()

    def test_ack_text_and_nothing_to_ack(self):
        self.send()
        code, out, err = self.run_cli("inbox", "--ack", cwd=self.gart)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out.splitlines()[0], r"^gvsd: acknowledged 1 message\(s\) \(commit [0-9a-f]{7}\)$")
        self.assertEqual(out.splitlines()[1], "gvsd: inbox of acme/gart: 1 pending")
        self.pushed = self.commits()
        code, out, err = self.run_cli("inbox", "--ack", cwd=self.gart)
        self.assertEqual(out.splitlines()[0], "gvsd: nothing to acknowledge in the inbox of acme/gart: nothing written")
        self.assert_no_commit()

    def test_ack_leaves_waiting_requests_alone(self):
        waiting = self.send("--wait", "gart@0.4")["message"]
        self.assertEqual(self.succeeds("inbox", "--ack", cwd=self.gart)["ack"]["action"], "unchanged")
        self.assertEqual(self.state(waiting), "waiting")
        self.assert_no_commit()

    def test_ack_from_an_unregistered_repo_is_unchanged_without_acks(self):
        self.send()
        document = self.succeeds("inbox", "--ack", "--repo", "acme/unregistered")
        self.assertEqual(document["ack"]["action"], "unchanged")
        self.assertEqual(document["items"], [])
        self.assert_no_commit()

    def test_ack_is_not_stale_when_only_the_first_fetch_fails(self):
        self.send()
        sync = datarepo.DataRepo._sync
        calls = []

        def flaky(repo, *args, **kwargs):
            calls.append(repo)
            if len(calls) == 1:
                raise datarepo._FetchFailed("down")
            return sync(repo, *args, **kwargs)

        with mock.patch.object(datarepo.DataRepo, "_sync", flaky):
            code, out, err = self.run_cli("inbox", "--ack", "--json", cwd=self.gart)
        self.assertEqual(code, 0, err)
        document = json.loads(out)
        self.assertEqual(document["ack"]["action"], "acked")
        self.assertNotIn("stale", document)
        self.assertNotIn("synced", document)
        self.assertNotIn("could not refresh", err)
        self.assertGreaterEqual(len(calls), 2)
        # un Anuncio que solo tiene el remoto (escrito desde otro clon) sale en el texto
        self.succeeds("subscribe", "grun", "--repo", "gart")
        self.pushed += 1
        self.send(title="Again")
        with mock.patch.dict(self.env, {"GVSD_HOME": str(self.root / "other-home")}):
            self.hand(ULID_A, "created", "acme/galivelop-grun",
                      {"channel": "announcement", "title": "Only remote", "version": "0.4"})
        calls.clear()
        with mock.patch.object(datarepo.DataRepo, "_sync", flaky):
            code, out, err = self.run_cli("inbox", "--ack", cwd=self.gart)
        self.assertEqual(code, 0, err)
        self.assertIn("Only remote", out)
        self.assertNotIn("could not refresh", err)

    def test_ack_with_nothing_pending_in_a_stale_copy_warns(self):
        self.succeeds("inbox", "--json", cwd=self.gart)
        os.rename(self.remote, self.remote + ".off")
        code, out, err = self.run_cli("inbox", "--ack", "--json", cwd=self.gart)
        os.rename(self.remote + ".off", self.remote)
        self.assertEqual(code, 0, err)
        document = json.loads(out)
        self.assertIs(document["stale"], True)
        self.assertEqual(document["ack"]["action"], "unchanged")
        self.assertIn("gvsd: warning: could not refresh", err)

    def test_ack_needs_a_known_repo_and_refreshing(self):
        self.send()
        self.error("unknown_repo", "inbox", "--ack", "--repo", "nobody")  # a short name nobody has
        self.assertIn("--no-refresh", self.error("usage", "inbox", "--ack", "--no-refresh", cwd=self.gart))
        self.assert_no_commit()


class InboxAllTest(ReadTestCase):
    """`inbox --all`: los Repos en el orden de `repo list` son gart, grun y gworld."""

    def setUp(self):
        super().setUp()
        self.succeeds("repo", "add", "acme/gworld")
        self.tags_remote("gworld")
        self.pushed = self.commits()

    def messages(self):
        """Algo en cada Buzón: de grun a gart, de gart a grun y un Anuncio al que grun está suscrito."""
        self.send(title="To gart")
        self.succeeds("notify", "grun", "--title", "To grun", cwd=self.gart)
        self.succeeds("notify", "gworld", "--title", "To gworld", cwd=self.gart)
        self.succeeds("subscribe", "gart", "--repo", "grun")
        self.succeeds("announce", "0.4", "--title", "Gart 0.4", "--repo", "gart")

    def assert_same_as_one_by_one(self, *extra):
        with mock.patch("gvsd.ids.now_instant", return_value=ids.now_instant()):
            listed = [entry["repo"] for entry in self.succeeds("repo", "list")["repos"]]
            document = self.read_json("gvsd.inboxes/1", "inbox", "--all", *extra, cwd=self.gart)
            single = [self.succeeds("inbox", "--repo", repo, *extra, cwd=self.gart) for repo in listed]
        self.assertEqual(document["inboxes"], single)
        self.assertEqual([box["repo"] for box in document["inboxes"]], listed)
        self.assertEqual({box["at"] for box in document["inboxes"]}, {document["at"]})
        return document

    def test_it_is_the_inbox_of_each_registered_repo(self):
        self.messages()
        document = self.assert_same_as_one_by_one()
        self.assertEqual([len(box["items"]) for box in document["inboxes"]], [1, 1, 1])
        self.assertNotIn("stale", document)
        self.assertEqual(self.assert_same_as_one_by_one("--no-refresh"), dict(document, at=mock.ANY, inboxes=mock.ANY))

    def test_text_is_that_of_each_inbox_with_its_announcements(self):
        self.messages()
        single = [self.run_cli("inbox", "--repo", repo, cwd=self.gart)[1] for repo in ("gart", "grun", "gworld")]
        code, out, err = self.run_cli("inbox", "--all", cwd=self.gart)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "".join(single))
        self.assertIn("announcements of the last 30 days:", out)

    def test_permissions_filter_it_like_each_inbox(self):
        self.messages()
        self.seed({members.path("t@invalid"): member("t@invalid", entry(OLD, "t@invalid", True,
                                                                       receives=["acme/gart"]))}, mark=False)
        git.run("config", "--global", "user.email", "t@invalid")
        self.pushed = self.commits()
        document = self.assert_same_as_one_by_one()
        self.assertEqual([len(box["items"]) for box in document["inboxes"]], [1, 0, 0])

    def test_one_fetch_of_the_data_repo_outside_a_checkout(self):
        self.send("--wait", "gart@9")
        self.succeeds("send", "gworld", "--type", "otro", "--title", "t", "--wait", "gworld@9", cwd=self.grun)
        self.succeeds("inbox", cwd=self.gart)  # el clon al día
        launched, patch = recording()
        with patch:
            document = self.read_json("gvsd.inboxes/1", "inbox", "--all")
        self.assertEqual(len(document["inboxes"]), 3)
        self.assertEqual(len([args for args in launched if "fetch" in args]), 1, launched)
        self.assertEqual(len([args for args in launched if "ls-remote" in args and "--tags" in args]), 2)

    def test_no_refresh_makes_no_network_call(self):
        self.send("--wait", "gart@9")
        self.succeeds("inbox", cwd=self.gart)
        launched, patch = recording()
        with patch:
            self.read_json("gvsd.inboxes/1", "inbox", "--all", "--no-refresh")
        self.assertEqual(network(launched), [])

    def test_stale_is_said_at_the_top_and_in_each_inbox(self):
        self.messages()
        self.unplug()
        code, out, err = self.run_cli("inbox", "--all", "--json", cwd=self.gart)
        self.assertEqual(code, 0, err)
        self.assertEqual(err.count("could not refresh"), 1)
        document = self.validated(json.loads(out), "gvsd.inboxes/1")
        self.assertIs(document["stale"], True)
        for box in document["inboxes"]:
            self.assertEqual((box["stale"], box["synced"]), (True, document["synced"]))

    def test_all_only_reads_and_covers_every_repo(self):
        self.send()
        self.pushed = self.commits()
        self.assertIn("--all only reads and --ack writes", self.error("usage", "inbox", "--all", "--ack", cwd=self.gart))
        self.assertIn("drop --repo", self.error("usage", "inbox", "--all", "--repo", "gart", cwd=self.gart))
        self.assert_no_commit()


class InboxAllWithoutReposTest(base_repos.ReposTestCase):
    def test_no_repos(self):
        document = self.validated(self.succeeds("inbox", "--all"), "gvsd.inboxes/1")
        self.assertEqual(document["inboxes"], [])
        self.assertEqual(self.run_cli("inbox", "--all"), (0, "gvsd: no repos registered: run gvsd repo add\n", ""))


class ListTest(ReadTestCase):
    def setUp(self):
        super().setUp()
        self.request = self.send(title="Request")["message"]
        self.notice = self.notify(title="Notice")["message"]
        self.closed = self.send(title="Closed", type="otro")["message"]
        self.step("withdraw", self.closed, self.grun)
        self.succeeds("announce", "0.4", "--repo", "gart")
        self.pushed += 1
        self.hand(ULID_A, "created", "acme/gart", {"channel": "announcement", "title": "Old", "version": "0.1"}, at=OLD)

    def titles(self, *args, **kwargs):
        document = self.read_json("gvsd.list/1", "list", *args, **kwargs)
        return [item["title"] for item in document["items"]]

    def test_default_hides_final_messages_and_old_announcements(self):
        self.assertEqual(self.titles(), ["Request", "Notice", "gart 0.4"])
        document = self.read_json("gvsd.list/1", "list")
        self.assertIs(document["stale"], False)
        self.assertEqual([i["created"] for i in document["items"]], sorted(i["created"] for i in document["items"]))

    def test_all_and_filters(self):
        self.assertEqual(self.titles("--all"), ["Old", "Request", "Notice", "Closed", "gart 0.4"])
        self.assertEqual(self.titles("--channel", "notice"), ["Notice"])
        self.assertEqual(self.titles("--channel", "request", "--all"), ["Request", "Closed"])
        self.assertEqual(self.titles("--channel", "announcement"), ["gart 0.4"])
        self.assertEqual(self.titles("--channel", "announcement", "--all"), ["Old", "gart 0.4"])
        self.assertEqual(self.titles("--status", "withdrawn"), ["Closed"])  # un estado final se pide sin --all
        self.assertEqual(self.titles("--status", "open"), ["Request", "Notice"])
        self.assertEqual(self.titles("--status", "published"), ["Old", "gart 0.4"])
        self.assertEqual(self.titles("--from", "grun"), ["Request", "Notice"])
        self.assertEqual(self.titles("--from", "ACME/Gart", "--all"), ["Old", "gart 0.4"])
        self.assertEqual(self.titles("--to", "gart"), ["Request", "Notice"])
        self.assertEqual(self.titles("--to", "grun", "--all"), [])
        self.assertEqual(self.titles("--from", "grun", "--channel", "notice", "--status", "open"), ["Notice"])
        self.error("unknown_repo", "list", "--from", "nope")
        self.error("usage", "list", "--status", "nope")
        self.error("usage", "list", "--channel", "nope")

    def test_status_waiting(self):
        waiting = self.send("--wait", "gart@9", title="Waits")["message"]
        self.assertEqual(self.titles("--status", "waiting"), ["Waits"])
        self.assertEqual(self.titles("--status", "open"), ["Request", "Notice"])
        self.assertIn(waiting, [i["id"] for i in self.succeeds("list")["items"]])

    def test_items_are_messages(self):
        item = self.succeeds("list", "--channel", "request")["items"][0]
        self.assertEqual((item["kind"], item["id"], item["status"]), ("gvsd.message/1", self.request, "open"))
        self.assertEqual([e["event"] for e in item["events"]], ["created"])

    def test_text_one_line_per_message(self):
        code, out, err = self.run_cli("list")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertRegex(lines[0], rf"^{SHORT}  open       request/contrato      acme/galivelop-grun -> acme/gart  Request$")
        self.assertRegex(lines[1], rf"^{SHORT}  open       notice                acme/galivelop-grun -> acme/gart  Notice$")
        self.assertRegex(lines[2], r"^N-[0-9a-z]{6}  published  announcement {10}acme/gart 0\.4  gart 0\.4$")
        code, out, err = self.run_cli("list", "--status", "seen")
        self.assertEqual(out, "gvsd: no messages\n")


class ShowTest(ReadTestCase):
    def test_full_message(self):
        message = self.send("--body", "The body", title="Need it")["message"]
        self.step("ack", message, self.gart)
        self.succeeds("reply", message, "Looking", "--repo", "gart")
        self.pushed += 1
        self.hand(message, "reject", "acme/gart", {"reason": "agent cannot"})  # un agente: se ignora
        document = self.read_json("gvsd.message/1", "show", message, cwd=self.gart)
        self.assertEqual((document["id"], document["status"], document["body"]), (message, "seen", "The body"))
        self.assertEqual([(r["repo"], r["text"]) for r in document["replies"]], [("acme/gart", "Looking")])
        self.assertEqual([(e["event"], e["applied"]) for e in document["events"]],
                         [("created", True), ("ack", True), ("reply", True), ("reject", False)])
        self.assertEqual(document["events"][-1]["reason"], "not_person")
        self.assertNotIn("delivery", document)
        self.assertNotIn("stale", document)

    def test_invalid_event_sharing_an_id_with_an_ignored_valid_one(self):
        message = self.notify()["message"]
        bad = {"kind": "gvsd.event/1", "id": ULID_B, "message": message, "event": "ack", "repo": "acme/gart",
               "data": {}}  # sin `at` ni `actor`
        self.seed({datarepo.event_path(message, ULID_B, "ack"): bad}, mark=False)
        self.seed_event("accept", "accept", message=message, event_id=ULID_B)
        document = self.read_json("gvsd.message/1", "show", message, cwd=self.gart)
        by_event = {e.get("event", "?"): e for e in document["events"] if e["id"] == ULID_B}
        self.assertEqual(by_event["accept"]["reason"], "channel_not_allowed")
        self.assertEqual((by_event["?"]["applied"], by_event["?"]["reason"]), (False, "invalid"))
        code, out, err = self.run_cli("list", "--json", cwd=self.gart)
        self.assertEqual((code, err), (0, ""))

    def test_duplicate_id_marks_only_the_repeated_event(self):
        message = self.send("--body", "The body")["message"]
        first = self.read_json("gvsd.message/1", "show", message, cwd=self.gart)["events"][0]["id"]
        self.seed_event("again", "reply", message=message, event_id=first, data={"text": "dup"})
        document = self.read_json("gvsd.message/1", "show", message, cwd=self.gart)
        self.assertEqual(document["body"], "The body")
        self.assertEqual([(e["event"], e["applied"], e.get("reason")) for e in document["events"]],
                         [("created", True, None), ("reply", False, "duplicate_id")])

    def test_delivery_and_wait(self):
        message = self.delivered()
        document = self.read_json("gvsd.message/1", "show", message)
        self.assertEqual((document["status"], document["delivery"]), ("delivered", {"version": "0.4"}))
        waiting = self.send("--wait", "gart@0.4")["message"]
        document = self.read_json("gvsd.message/1", "show", waiting)
        self.assertEqual((document["status"], document["wait"]), ("waiting", {"repo": "acme/gart", "version": "0.4", "met": False}))
        self.succeeds("announce", "0.4", "--repo", "gart")
        document = self.read_json("gvsd.message/1", "show", waiting)
        self.assertEqual((document["status"], document["wait"]["met"]), ("open", True))

    def test_message_wait(self):
        target = self.send(title="First")["message"]
        message = self.send(title="Second")["message"]
        short = self.succeeds("show", target)["short"]

        def shown():
            document = self.read_json("gvsd.message/1", "show", message)
            code, out, err = self.run_cli("show", message, cwd=self.grun)
            self.assertEqual((code, err), (0, ""))
            line = next(l for l in out.splitlines() if l.startswith("waits for "))
            return (document["status"], document.get("back_to"), document["wait"], line)

        self.hand(message, "wait", "acme/gart", {"wait": {"message": target}})
        pending = {"message": target, "short": short, "status": "open", "met": False}
        self.assertEqual(shown(), ("waiting", "open", pending, f"waits for {short} (open, pending); back to open"))
        self.assertEqual([i["wait"] for i in self.succeeds("list", "--status", "waiting")["items"]], [pending])

        self.hand(target, "ack", "acme/gart", {})
        self.hand(target, "accept", "acme/gart", {}, actor="person")
        self.hand(target, "deliver", "acme/gart", {"delivery": {"version": "0.4"}})
        met = dict(pending, status="delivered", met=True)
        self.assertEqual(shown(), ("open", None, met, f"waits for {short} (delivered, met)"))

        self.hand(target, "withdraw", "acme/galivelop-grun", {})
        fell = dict(pending, status="withdrawn", fell=True)
        self.assertEqual(shown(), ("open", None, fell, f"waits for {short} (withdrawn, fell)"))
        box = self.read_json("gvsd.inbox/1", "inbox", cwd=self.gart)
        self.assertEqual([i.get("wait_fell") for i in box["items"]], [{"message": target, "short": short, "status": "withdrawn"}])
        boxes = self.read_json("gvsd.inboxes/1", "inbox", "--all")["inboxes"]
        self.assertEqual([i["wait_fell"]["status"] for b in boxes for i in b["items"]], ["withdrawn"])
        note = f"Second  (wait fell: {short} withdrawn)"
        # `--ack`, lo que corre el gancho de inicio, lo enseña y no lo borra.
        for args in (("--all",), ("--ack",), ()):
            code, out, err = self.run_cli("inbox", *args, cwd=self.gart)
            self.assertEqual((code, err), (0, ""), args)
            self.assertIn(note, out, args)

    def test_version_wait_says_where_it_goes_back(self):
        message = self.send("--wait", "gart@9")["message"]
        self.hand(message, "wait", "acme/gart", {"wait": {"repo": "acme/gart", "version": "9"}})
        self.assertEqual(self.succeeds("show", message)["back_to"], "open")
        code, out, err = self.run_cli("show", message, cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("waits for acme/gart@9 (not published yet); back to open", out.splitlines())

    def test_message_wait_on_a_message_the_reader_does_not_get(self):
        target, message = ids.new_ulid(), ids.new_ulid()
        data = {"channel": "request", "to": "acme/gart", "title": "t", "request_type": "contrato"}
        events = [{"kind": "gvsd.event/1", "id": ids.new_ulid(), "message": m, "event": event, "at": f"2026-12-05T10:00:0{n}.000Z",
                   "repo": "acme/grun", "actor": {"kind": "agent", "via": "t"}, "data": d}
                  for n, (m, event, d) in enumerate(((target, "created", data), (message, "created", data),
                                                     (message, "wait", {"wait": {"message": target}})))]
        result = core.compute(events)
        waiting = result.messages.pop(message)
        result.messages = {message: waiting}
        document = views.message_document(waiting, result, events[1:])
        self.assertEqual(schemas.validate(document), [])
        self.assertEqual(document["wait"], {"message": target, "met": False})
        self.assertIn(f"waits for {target} (pending); back to open", views.show_lines(document))

    def test_announcement_and_notice(self):
        self.succeeds("announce", "0.4", "--repo", "gart", "--body", "Notes")
        announcement = self.succeeds("list")["items"][0]
        document = self.read_json("gvsd.message/1", "show", announcement["short"][2:])
        self.assertEqual((document["channel"], document["version"], document["body"]), ("announcement", "0.4", "Notes"))
        self.assertNotIn("to", document)
        notice = self.notify()["message"]
        self.assertEqual(self.read_json("gvsd.message/1", "show", notice)["channel"], "notice")

    def test_text(self):
        message = self.send("--body", "The body", title="Need it", type="contrato")["message"]
        self.succeeds("reply", message, "Hello", "--repo", "gart")
        code, out, err = self.run_cli("show", message)
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertRegex(lines[0], rf"^{SHORT}  open  request/contrato$")
        self.assertEqual(lines[1:3], ["from acme/galivelop-grun to acme/gart", "Need it"])
        self.assertIn("The body", lines)
        self.assertIn("thread:", lines)
        self.assertRegex(out, r"  acme/gart \(agent\): Hello\n")
        self.assertRegex(out, r"created  +acme/galivelop-grun \(agent, gvsd-cli\)\n")

    def test_pieces_files_and_returns(self):
        pieces = [{"key": "73", "description": "icono", "format": "svg", "width": 32, "height": 32},
                  {"key": "74", "description": "fondo"}, {"key": "75", "description": "ancho", "width": 32},
                  {"key": "76", "description": "alto", "height": 16, "format": "png"}]
        sha = "b" * 64
        files = [{"path": "e/73.svg", "size": 120, "sha256": sha, "piece": "73"},
                 {"path": "e/74a.png", "size": 9, "sha256": sha, "piece": "74", "candidate": True}]
        plain = self.send(title="Plain")["message"]
        self.assertFalse({"pieces", "files", "returns"} & set(self.read_json("gvsd.message/1", "show", plain)))
        self.hand(ULID_A, "created", "acme/galivelop-grun",
                  {"channel": "request", "to": "acme/gart", "title": "Assets", "request_type": "activo", "pieces": pieces})
        self.hand(ULID_A, "ack", "acme/gart", {})
        self.hand(ULID_A, "accept", "acme/gart", {}, actor="person")
        self.hand(ULID_A, "deliver", "acme/gart", {"delivery": {"commit": "c" * 40}, "files": files})
        document = self.read_json("gvsd.message/1", "show", ULID_A[-6:].lower())
        self.assertEqual((document["pieces"], document["files"], "returns" in document), (pieces, files, False))
        code, out, err = self.run_cli("show", ULID_A[-6:].lower())
        self.assertEqual((code, err), (0, ""))
        self.assertIn("  73: icono 32x32, format svg", out)
        self.assertIn("  75: ancho, width 32\n", out)
        self.assertIn("  76: alto, height 16, format png\n", out)
        self.assertIn("  e/74a.png  9 bytes  [candidate of 74]", out)
        self.hand(ULID_A, "return", "acme/galivelop-grun", {"reason": "el trazo no se lee"}, actor="person")
        document = self.read_json("gvsd.message/1", "show", ULID_A[-6:].lower())
        self.assertEqual((document["status"], "files" in document, "delivery" in document, document["returns"][0]["reason"]),
                         ("accepted", False, False, "el trazo no se lee"))
        self.assertEqual(document["events"][-1]["event"], "return")
        code, out, err = self.run_cli("show", ULID_A[-6:].lower())
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"returns:\n  \S+  acme/galivelop-grun \(person\): el trazo no se lee\n")
        self.assertRegex(out, r"return   +acme/galivelop-grun \(person, test\)\n")
        listed = self.read_json("gvsd.list/1", "list")
        self.assertEqual([i["returns"][0]["reason"] for i in listed["items"] if "returns" in i], ["el trazo no se lee"])
        self.assertEqual(self.run_cli("check")[0], 0)

    def test_ids_unknown_and_ambiguous(self):
        message = self.send()["message"]
        short = ids.short_id("request", message)
        for given in (message, message.lower(), short, short.upper(), message[-6:], message[-6:].lower()):
            self.assertEqual(self.succeeds("show", given)["id"], message, given)
        self.assertIn("no message has the id", self.error("unknown_message", "show", "P-zzzzzz"))
        self.error("unknown_message", "show", ULID_A)
        self.error("usage", "show", "nope")
        self.hand(ULID_A[:-6] + message[-6:], "created", "acme/galivelop-grun",
                  {"channel": "notice", "to": "acme/gart", "title": "Twin"})
        text = self.error("ambiguous_id", "show", message[-6:])
        self.assertIn(message, text)
        self.assertIn(ULID_A[:-6] + message[-6:], text)
        self.assertEqual(self.succeeds("show", short)["id"], message)  # la letra desambigua


class LateTest(ReadTestCase):
    """El Retraso en `inbox`, `list` y `show`, con los días del Repo de datos."""

    def stuck(self, title="Stuck", at=OLD):
        self.hand(ULID_A, "created", "acme/galivelop-grun",
                  {"channel": "request", "to": "acme/gart", "title": title, "request_type": "contrato"}, at=at)
        self.hand(ULID_A, "deadline", "acme/galivelop-grun", {"deadline": "2020-01-10"}, at=at)
        self.pushed = self.commits()

    MARKS = [{"type": "overdue", "since": "2020-01-11T00:00:00.000Z"},
             {"type": "idle", "since": "2020-01-08T00:00:00.000Z"}]

    def test_inbox_show_and_list_carry_it(self):
        self.stuck()
        for cwd in (self.gart, self.grun):
            document = self.read_json("gvsd.inbox/1", "inbox", cwd=cwd)
            self.assertEqual([(i["id"], i["late"]) for i in document["late"]], [(ULID_A, self.MARKS)])
        self.assertEqual(self.read_json("gvsd.message/1", "show", ULID_A[-6:].lower())["late"], self.MARKS)
        self.assertEqual(self.read_json("gvsd.list/1", "list")["items"][0]["late"], self.MARKS)
        boxes = self.read_json("gvsd.inboxes/1", "inbox", "--all")["inboxes"]
        self.assertEqual([len(box.get("late", [])) for box in boxes], [1, 1])

    def test_text(self):
        self.stuck()
        why = "overdue since 2020-01-11T00:00:00.000Z, idle since 2020-01-08T00:00:00.000Z"
        out = self.run_cli("inbox", cwd=self.grun)[1].splitlines()
        self.assertEqual(out[:2], ["gvsd: inbox of acme/galivelop-grun: nothing pending, 1 late", "late:"])
        self.assertRegex(out[2], rf"^{SHORT}  Stuck  \({why}\)$")
        self.assertTrue(self.run_cli("list")[1].splitlines()[0].endswith(f"Stuck  (late: {why})"))
        self.assertIn(f"late: {why}", self.run_cli("show", ULID_A[-6:].lower())[1].splitlines())

    def test_a_title_cannot_forge_a_line(self):
        self.stuck("Stuck\nP-000000  forged")
        out = self.run_cli("inbox", cwd=self.grun)[1].splitlines()
        self.assertEqual(len(out), 3)

    def test_idle_days_come_from_the_data_repo(self):
        three_days_ago = ids.format_instant((int(time.time()) - 3 * 86400) * 1000)
        self.hand(ULID_A, "created", "acme/galivelop-grun",
                  {"channel": "request", "to": "acme/gart", "title": "t", "request_type": "contrato"}, at=three_days_ago)
        self.assertNotIn("late", self.read_json("gvsd.inbox/1", "inbox", cwd=self.gart))
        self.succeeds("settings", "--idle-days", "2")
        box = self.read_json("gvsd.inbox/1", "inbox", cwd=self.gart)["late"][0]
        shown = self.read_json("gvsd.message/1", "show", ULID_A[-6:].lower())
        listed = self.read_json("gvsd.list/1", "list")["items"][0]
        for document in (box, shown, listed):
            self.assertEqual([m["type"] for m in document["late"]], ["idle"])

    def test_ack_gives_the_delays_left_after_it(self):
        self.stuck()
        document = self.read_json("gvsd.inbox/1", "inbox", "--ack", cwd=self.gart)
        self.assertEqual([m["type"] for m in document["late"][0]["late"]], ["overdue"])
        self.assertEqual(document["ack"]["action"], "acked")
        again = self.read_json("gvsd.inbox/1", "inbox", "--ack", cwd=self.gart)
        self.assertEqual((again["ack"]["action"], len(again["late"])), ("unchanged", 1))

    def test_permissions_hide_the_delay_with_the_message(self):
        self.stuck()
        self.seed({members.path("t@invalid"): member("t@invalid", entry(OLD, "t@invalid", True,
                                                                       receives=["acme/nobody"]))}, mark=False)
        git.run("config", "--global", "user.email", "t@invalid")
        self.assertNotIn("late", self.read_json("gvsd.inbox/1", "inbox", "--repo", "gart"))


class CheckTest(ReadTestCase):
    def check(self, *args, **kwargs):
        code, out, err = self.run_cli("check", "--json", *args, **kwargs)
        self.assertEqual(err, "")
        return code, json.loads(out)

    def problems(self, *args):
        code, document = self.check(*args)
        self.assertEqual((code, document["ok"]), (1, False), document)
        self.assertEqual(set(document), {"ok", "problems", "stale"})
        return document["problems"]

    def test_clean_repo_is_ok(self):
        self.send()
        code, document = self.check()
        self.assertEqual((code, document), (0, {"ok": True, "problems": [], "stale": False}))
        code, out, err = self.run_cli("check")
        self.assertEqual((code, out, err), (0, "gvsd: check ok: no problems\n", ""))

    def seed_members(self, *documents):
        self.seed({members.path(d["email"]): d for d in documents}, mark=False)
        self.pushed += 1

    def test_without_members_nothing_changes_for_signed_or_unsigned_events(self):
        message = self.send()["message"]
        self.hand(message, "reply", "acme/gart", {"text": "x"}, actor="person")
        self.assertEqual(self.check()[0], 0)

    def test_event_without_email_once_permissions_are_active(self):
        self.send()  # sin members/ todavía: se escribe sin correo
        self.seed_members(member("ana@example.org", entry(OLD, "ana@example.org", True)))
        [problem] = self.problems()
        self.assertEqual(problem["code"], "no_email")
        self.assertIn("event", problem)

    def test_event_outside_the_permissions_of_its_email(self):
        message = self.send()["message"]
        self.seed_members(member("ana@example.org", entry(OLD, "ana@example.org", True)),
                          member("bob@example.net", entry(OLD, "ana@example.org", False, ["acme/gart"])))
        by_bob = self.hand(message, "reply", "acme/gart", {"text": "ok"}, email="bob@example.net")
        by_ana = self.hand(message, "withdraw", "acme/galivelop-grun", {}, email="bob@example.net")
        problems = {p["event"]: p for p in self.problems() if p["code"] == "not_permitted"}
        self.assertEqual(set(problems), {by_ana["id"]})
        self.assertIn("no puede enviar de acme/galivelop-grun a acme/gart", problems[by_ana["id"]]["message"])
        self.assertNotIn(by_bob["id"], problems)

    def test_member_change_without_admin(self):
        self.seed_members(member("ana@example.org", entry(OLD, "ana@example.org", True)),
                          member("bob@example.net", entry(OLD, "bob@example.net", True)))
        [problem] = self.problems()
        self.assertEqual((problem["code"], problem["path"]), ("not_admin", "members/bob__at__example.net.json"))
        self.assertIn("no era admin", problem["message"])

    def test_invalid_member_file(self):
        self.seed({"members/x.json": {"kind": "gvsd.member/1", "email": "x@y.z"}}, mark=False)
        self.pushed += 1
        [problem] = self.problems()
        self.assertEqual((problem["path"], problem["code"]), ("members/x.json", "invalid"))

    def test_ignored_event_with_its_reason(self):
        message = self.send()["message"]
        self.hand(message, "accept", "acme/gart", {}, actor="person")  # sin Acuse: invalid_transition
        [problem] = self.problems()
        self.assertEqual(problem["code"], "invalid_transition")
        self.assertIn("event", problem)
        self.assertNotIn("path", problem)
        self.assertIn("accept", problem["message"])
        code, out, err = self.run_cli("check")
        self.assertEqual((code, err), (1, ""))
        self.assertRegex(out, r"^gvsd: check found 1 problem\(s\)\n  event [0-9A-Z]{26}: invalid_transition: ")

    def test_duplicate_id_does_not_hide_the_applied_event(self):
        self.seed_event("created", "created", event_id=ULID_B, data={
            "channel": "notice", "to": "acme/ghost", "title": "t"})
        self.seed_event("again", "reply", event_id=ULID_B, data={"text": "dup"})
        problems = self.problems()
        self.assertEqual(sorted((p["code"], p["event"]) for p in problems),
                         [("duplicate_id", ULID_B), ("unregistered_repo", ULID_B)])

    def test_a_delivery_of_files_with_a_short_commit(self):
        self.hand(ULID_A, "created", "acme/galivelop-grun",
                  {"channel": "request", "to": "acme/gart", "title": "Assets", "request_type": "activo"})
        self.hand(ULID_A, "ack", "acme/gart", {})
        self.hand(ULID_A, "accept", "acme/gart", {}, actor="person")
        self.seed_event("short", "deliver", data={"delivery": {"commit": "abc1234"}, "files": [
            {"path": "a", "size": 1, "sha256": "b" * 64}]})
        [problem] = self.problems()
        self.assertEqual((problem["event"], problem["code"]), (ULID_B, "invalid"))
        self.assertIn("/data/delivery/commit: does not match", problem["message"])
        self.assertEqual(self.read_json("gvsd.message/1", "show", ULID_A)["status"], "accepted")

    def test_invalid_event(self):
        self.seed_event("bad", "ack", data={"x": 1})
        [problem] = self.problems()
        self.assertEqual((problem["event"], problem["code"]), (ULID_B, "invalid"))
        self.assertIn("unknown property", problem["message"])

    def test_event_without_created_and_repeated_created(self):
        self.seed_event("orphan", "ack")
        self.assertEqual([p["code"] for p in self.problems()], ["no_created"])
        message = self.send()["message"]
        self.hand(message, "created", "acme/galivelop-grun", {"channel": "notice", "to": "acme/gart", "title": "again"})
        self.assertEqual(sorted(p["code"] for p in self.problems()), ["no_created", "repeated_created"])

    def test_file_problems_of_the_snapshot(self):
        self.seed({"notes.txt": "x", "repos/bad.json": "{not json"}, mark=False)
        problems = {p["path"]: p["code"] for p in self.problems()}
        self.assertEqual(problems, {"notes.txt": "unknown_file", "repos/bad.json": "bad_json"})
        text = self.run_cli("check")[1]
        self.assertIn("  notes.txt: unknown_file: the data repo does not expect this file\n", text)

    def test_unregistered_repos_of_to_wait_and_subscriptions(self):
        message = self.send()["message"]
        self.hand(ULID_A, "created", "acme/galivelop-grun",
                  {"channel": "request", "request_type": "otro", "to": "acme/ghost", "title": "t",
                   "wait": {"repo": "acme/phantom", "version": "1"}})
        self.hand(message, "wait", "acme/galivelop-grun", {"wait": {"repo": "acme/shadow", "version": "1"}})
        self.succeeds("subscribe", "gart", "--repo", "grun")
        self.pushed += 1
        self.seed({datarepo.repo_path("acme/galivelop-grun"): {
            "kind": "gvsd.repo/1", "repo": "acme/galivelop-grun", "short": "grun", "added": ids.now_instant(),
            "subscriptions": ["acme/gart", "acme/lost"]}}, mark=False)
        self.pushed += 1
        messages = [p["message"] for p in self.problems() if p["code"] == "unregistered_repo"]
        self.assertEqual(len(messages), 4, messages)
        for text, fragment in zip(sorted(messages), sorted([
                "the destination acme/ghost is not registered: run `gvsd repo add acme/ghost`",
                "the awaited repo acme/phantom is not registered: run `gvsd repo add acme/phantom`",
                "the awaited repo acme/shadow is not registered: run `gvsd repo add acme/shadow`",
                "acme/galivelop-grun is subscribed to acme/lost, which is not registered: run `gvsd repo add acme/lost`"])):
            self.assertEqual(text, fragment)
        paths = [p["path"] for p in self.problems() if "path" in p]
        self.assertEqual(paths, [datarepo.repo_path("acme/galivelop-grun")])

    def test_stale(self):
        self.send()
        self.unplug()
        code, out, err = self.run_cli("check", "--json")
        document = json.loads(out)
        self.assertEqual((code, document["ok"], document["stale"]), (0, True, True))
        self.assertIn("synced", document)
        self.assertIn("could not refresh", err)


class StaleAndNoRefreshTest(ReadTestCase):
    def test_stale_reads_warn_and_say_so_in_json(self):
        message = self.send()["message"]
        self.unplug()
        for args, kind in ((("inbox",), "gvsd.inbox/1"), (("list",), "gvsd.list/1"),
                           (("show", message), "gvsd.message/1")):
            with self.subTest(command=args[0]):
                code, out, err = self.run_cli(*args, "--json", cwd=self.gart)
                self.assertEqual(code, 0, err)
                self.assertIn("gvsd: warning: could not refresh", err)
                document = self.validated(json.loads(out), kind)
                self.assertIs(document["stale"], True)
                self.assertRegex(document["synced"], r"^\d{4}-")
                self.assertIn(document["synced"], err)
                code, out, err = self.run_cli(*args, cwd=self.gart)
                self.assertEqual(code, 0)
                self.assertIn("could not refresh", err)
        self.plug()
        self.assertNotIn("stale", self.succeeds("inbox", cwd=self.gart))

    def test_no_refresh_makes_no_network_call(self):
        message = self.send("--wait", "gart@0.4")["message"]
        self.succeeds("inbox", cwd=self.gart)  # el clon al día
        for args in (("inbox",), ("list",), ("show", message), ("check",)):
            with self.subTest(command=args[0]):
                launched, patch = recording()
                with patch:
                    code, out, err = self.run_cli(*args, "--no-refresh", "--json", cwd=self.gart)
                self.assertEqual((code, err), (0, ""), out)
                self.assertTrue(launched)
                self.assertEqual(network(launched), [])
        # sin `--no-refresh` y con una Espera, sí se leen las etiquetas del Repo esperado
        launched, patch = recording()
        with patch:
            self.succeeds("list", cwd=self.gart)
        self.assertTrue([args for args in launched if "ls-remote" in args and "--tags" in args])

    def test_tags_are_read_only_for_repos_with_a_pending_wait(self):
        self.send()
        launched, patch = recording()
        with patch:
            self.succeeds("list", cwd=self.gart)
        self.assertEqual([args for args in launched if "--tags" in args], [])

    def test_no_refresh_without_a_clone_is_a_network_error(self):
        self.env["GVSD_HOME"] = str(self.root / "elsewhere")
        self.error("network", "list", "--no-refresh", "--data", self.remote, cwd=self.gart)

    def test_a_published_tag_ends_the_wait_in_every_read(self):
        message = self.send("--wait", "gart@0.4")["message"]
        self.assertEqual(self.succeeds("show", message)["status"], "waiting")
        from gvsd import git
        work = self.work("gart-code", "https://github.com/acme/gart-code")
        git.run("config", "user.name", "t", cwd=work)
        git.run("config", "user.email", "t@invalid", cwd=work)
        (work / "f").write_text("f")
        git.run("add", "f", cwd=work)
        git.run("commit", "-q", "-m", "f", cwd=work)
        git.run("tag", "v0.4", cwd=work)
        git.run("push", "-q", self.gart_tags, "v0.4", cwd=work)
        self.assertEqual(self.succeeds("show", message)["status"], "open")
        self.assertEqual(len(self.succeeds("inbox", cwd=self.gart)["items"]), 1)
        self.assertEqual(self.succeeds("show", message, "--no-refresh")["status"], "waiting")
        self.assertIs(self.succeeds("check")["ok"], True)


GRUN, GART, GWORLD = "acme/galivelop-grun", "acme/gart", "acme/gworld"
CHANGE = {"channel": "change", "title": "Lock 2", "body": "First line\nSecond line", "consumers": [GART, GWORLD],
          "contract": {"current": "grun.lock/1", "next": "grun.lock/2", "breaking": True},
          "draft": {"commit": "abc1234", "schema": "schemas/grun.lock.2.json"}}
CHANGE_SHORT = "C-9g5fav"
NASTY = "ok\nFAKE line\x1b[31m\x9b2J\u2028end\u202e\u2066\u200f\u061c"


class ChangeTest(ReadTestCase):
    """El Cambio de contrato en las lecturas y en las órdenes genéricas; sus eventos se escriben a mano."""

    def setUp(self):
        super().setUp()
        self.succeeds("repo", "add", GWORLD)
        self.pushed = self.commits()

    def change(self, **extra):
        return self.hand(ULID_A, "created", GRUN, dict(CHANGE, **extra))

    def text(self, *args, **kwargs):
        code, out, err = self.run_cli(*args, **kwargs)
        self.assertEqual((code, err), (0, ""), out)
        return out

    def op(self, kind, repo, actor="agent", **extra):
        outcome = {}
        written = DataRepo.open(self.remote, env=self.env, cwd=self.root, query=self.query).write(
            ops.transition(repo, CHANGE_SHORT, kind, {"kind": actor, "via": "t"}, outcome, **extra))
        self.pushed += 1
        return outcome, written

    def op_refused(self, reason_, text, *args, **extra):
        with self.assertRaises(ops.NotAllowed) as caught:
            self.op(*args, **extra)
        self.assertEqual(caught.exception.reason, reason_, caught.exception.message)
        self.assertIn(text, caught.exception.message)
        self.assert_no_commit()

    def test_show_before_and_after_publishing(self):
        self.change()
        self.hand(ULID_A, "ack", GART, {})
        self.hand(ULID_A, "object", GART, {"reason": "lee pid"}, actor="person")
        document = self.read_json("gvsd.message/1", "show", CHANGE_SHORT)
        self.assertEqual((document["contract"], document["draft"]), (CHANGE["contract"], CHANGE["draft"]))
        self.assertEqual(document["consumers"], [
            {"repo": GART, "response": "objected", "reason": "lee pid", "answered": False},
            {"repo": GWORLD, "response": "pending"}])
        self.assertFalse({"to", "published"} & set(document))
        out = self.text("show", CHANGE_SHORT)
        self.assertEqual(out.splitlines()[:5], [
            f"{CHANGE_SHORT}  open  change", f"from {GRUN} to 2 consumer(s)", "contract grun.lock/1 -> grun.lock/2 (breaking)",
            "draft: commit abc1234, schema schemas/grun.lock.2.json", "title: Lock 2"])
        self.assertIn("\nbody:\n  First line\n  Second line\n", out)
        self.assertIn(f"consumers:\n  {GART}: objected (not answered): lee pid\n  {GWORLD}: pending\n", out)
        self.hand(ULID_A, "reply", GRUN, {"text": "se queda", "objection": GART})
        published = self.hand(ULID_A, "publish", GRUN, {"version": "0.5.0", "without": [GWORLD], "despite": [GART],
                                                         "reason": "urge"}, actor="person")
        adapted = self.hand(ULID_A, "adapt", GWORLD, {"dropped": True})
        ignored = self.hand(ULID_A, "ack", GWORLD, {})
        document = self.read_json("gvsd.message/1", "show", CHANGE_SHORT)
        self.assertEqual(document["published"], {"version": "0.5.0", "at": published["at"], "without": [GWORLD],
                                                 "despite": [GART], "reason": "urge"})
        self.assertEqual(document["consumers"][1]["adapted"], {"dropped": True, "at": adapted["at"]})
        self.assertTrue(document["consumers"][0]["answered"])
        self.assertEqual([(e["id"], e["reason"]) for e in document["events"] if not e["applied"]],
                         [(ignored["id"], "invalid_transition")])
        out = self.text("show", CHANGE_SHORT)
        self.assertIn(f"published: version 0.5.0 at {published['at']}\n", out)
        self.assertIn(f"  {GART}: objected (answered), not adapted yet: lee pid\n"
                      f"  {GWORLD}: pending, no longer uses it at {adapted['at']}\n", out)
        self.assertIn(f"  {GRUN} (agent) answering {GART}: se queda\n", out.replace(document["replies"][0]["at"] + "  ", ""))
        self.assertEqual(document["replies"][0]["objection"], GART)
        self.assertIn(f"  without an answer from: {GWORLD}\n  despite the objection of: {GART}\n  reason: urge\n", out)
        self.assertNotIn("closed", document)
        self.assertIn("[ignored: invalid_transition]", out)

    def test_show_a_compatible_change(self):
        self.change(contract={"current": "grun.lock/1", "next": "grun.lock/1", "breaking": False})
        out = self.text("show", CHANGE_SHORT)
        self.assertIn("contract grun.lock/1 -> grun.lock/1 (compatible)", out)
        self.assertIn(f"  {GART}: no answer needed\n", out)

    def test_list_and_its_filters(self):
        self.send()
        self.change()
        for filters, count in (((), 2), (("--channel", "change"), 1), (("--channel", "notice"), 0), (("--to", "gworld"), 1),
                               (("--to", "gart"), 2), (("--to", "grun"), 0), (("--from", "grun"), 2),
                               (("--status", "published"), 0)):
            with self.subTest(filters=filters):
                self.assertEqual(len(self.read_json("gvsd.list/1", "list", *filters)["items"]), count)
        self.assertEqual(self.text("list", "--channel", "change"),
                         f"{CHANGE_SHORT}  open       change                {GRUN} grun.lock/1 -> grun.lock/2  Lock 2\n")

    def test_free_text_cannot_forge_lines_or_escapes(self):
        self.change(title=NASTY, body=NASTY, draft={"commit": "abc1234", "schema": NASTY})
        self.hand(ULID_A, "ack", GART, {})
        self.hand(ULID_A, "object", GART, {"reason": NASTY}, actor="person")
        self.hand(ULID_A, "reply", GART, {"text": NASTY})
        for args in (("show", CHANGE_SHORT), ("list",), ("inbox", "--repo", "gworld")):
            with self.subTest(args[0]):
                out = self.text(*args)
                self.assertIn("\\u001b[31m\\u009b2J\\u2028end\\u202e\\u2066\\u200f\\u061c", out)
                self.assertFalse([c for c in ("\x1b", "\x9b", "\u2028", "\u202e", "\u2066", "\u200f", "\u061c") if c in out])
                self.assertFalse([line for line in out.split("\n") if line.startswith("FAKE")], out)

    def test_the_reply_says_which_objection_it_answers(self):
        self.change()
        for repo in (GART, GWORLD):
            self.hand(ULID_A, "ack", repo, {})
            self.hand(ULID_A, "object", repo, {"reason": "no"}, actor="person")
        self.hand(ULID_A, "reply", GRUN, {"text": "a gart", "objection": GART})
        self.hand(ULID_A, "reply", GRUN, {"text": "suelta"})
        document = self.read_json("gvsd.message/1", "show", CHANGE_SHORT)
        self.assertEqual([r.get("objection") for r in document["replies"]], [GART, None])
        self.assertIn(f"{GRUN} (agent) answering {GART}: a gart\n", self.text("show", CHANGE_SHORT).replace("  ", " ", 0))

    def test_a_close_shows_its_instant_and_reason_and_an_ignored_one_does_not(self):
        self.change()
        self.hand(ULID_A, "close", GRUN, {"reason": "x"}, actor="person")  # aún no publicado: se ignora
        self.assertNotIn("closed", self.read_json("gvsd.message/1", "show", CHANGE_SHORT))
        self.hand(ULID_A, "publish", GRUN, {"version": "1"})
        closed = self.hand(ULID_A, "close", GRUN, {"reason": NASTY}, actor="person")
        document = self.read_json("gvsd.message/1", "show", CHANGE_SHORT)
        self.assertEqual(document["closed"], {"at": closed["at"], "reason": NASTY})
        self.assertNotIn("without", document["published"])
        out = self.text("show", CHANGE_SHORT)
        self.assertIn(f"closed at {closed['at']}: \"ok\\nFAKE line", out)

    def test_closed_by_the_last_adaptation_has_no_closed_field(self):
        self.change(consumers=[GART])
        self.hand(ULID_A, "publish", GRUN, {"version": "1"})
        self.hand(ULID_A, "adapt", GART, {"dropped": True})
        document = self.read_json("gvsd.message/1", "show", CHANGE_SHORT)
        self.assertEqual(document["status"], "closed")
        self.assertNotIn("closed", document)

    def test_via_cannot_forge_the_ignored_mark_and_a_normal_one_is_untouched(self):
        self.change()
        forged = "cli)  [ignored: wrong_repo]"
        self.hand(ULID_A, "ack", GART, {})
        document = self.read_json("gvsd.message/1", "show", CHANGE_SHORT)
        self.assertEqual([l for l in self.text("show", CHANGE_SHORT).splitlines() if "ack" in l][0].count("["), 0)
        self.assertEqual(views._via("cli-1_x.y z"), "cli-1_x.y z")
        self.assertEqual(views._via(forged), '"cli)  [ignored: wrong_repo]"')
        document["events"][0]["actor"]["via"] = forged
        line = [l for l in views.show_lines(document) if l.startswith("  20") and "created" in l][0]
        self.assertTrue(line.endswith(f'"{forged}")'), line)

    def test_ack_and_inbox_ack(self):
        self.change()
        document = self.succeeds("ack", CHANGE_SHORT, cwd=self.gart)
        self.assertEqual((document["short"], document["event"], document["status"]), (CHANGE_SHORT, "ack", "open"))
        self.pushed += 1
        self.assertIn("the answer of acme/gart is seen", self.refused("invalid_transition", "ack", CHANGE_SHORT,
                                                                       cwd=self.gart))
        self.refused("wrong_repo", "ack", CHANGE_SHORT, cwd=self.grun)
        document = self.read_json("gvsd.inbox/1", "inbox", "--ack", "--repo", "gworld")
        self.assertEqual([m["short"] for m in document["ack"]["messages"]], [CHANGE_SHORT])
        self.assertEqual([(i["action"], i["to"]) for i in document["items"]], [("decide", GWORLD)])

    def test_messages_of_what_is_not_allowed(self):
        self.change()
        self.op_refused("wrong_repo", f"{GRUN} cannot ack it: it is not a consumer", "ack", GRUN)
        self.op_refused("wrong_repo", f"only the owner of the contract, {GRUN}, can withdraw it", "withdraw", GART)
        self.op_refused("invalid_transition", "close is not valid from open", "close", GRUN, "person", reason="x")
        self.op_refused("not_person", "the person's decision", "close", GRUN, reason="x")
        self.hand(ULID_A, "publish", GRUN, {"version": "1"})
        self.op_refused("invalid_transition", "ack is not valid from published", "ack", GART)
        self.op_refused("invalid_transition", "withdraw is not valid from published", "withdraw", GRUN)
        self.op_refused("bad_content", "closing a contract change needs a reason (--reason)", "close", GRUN, "person")

    def test_ack_of_a_compatible_change(self):
        self.change(contract={"current": "grun.lock/1", "next": "grun.lock/1", "breaking": False})
        self.op_refused("invalid_transition", "a compatible change asks for no answer", "ack", GART)

    def test_close_and_withdraw(self):
        self.change()
        self.hand(ULID_A, "publish", GRUN, {"version": "1"})
        outcome, written = self.op("close", GRUN, "person", reason="enough")
        self.assertEqual((outcome["to"], views.written_document(outcome, written)["status"]), (None, "closed"))
        self.assertRegex(views.written_line(outcome, written),
                         rf"^gvsd: {CHANGE_SHORT} close written \(now closed, commit [0-9a-f]{{7}}\)$")
        created = dict(outcome, event="created", status="open")
        self.assertRegex(views.written_line(created, written), r"contract change sent to its consumers \(now open")

    def test_withdraw_by_the_cli(self):
        self.change()
        self.assertEqual(self.succeeds("withdraw", CHANGE_SHORT, cwd=self.grun)["status"], "withdrawn")

    def test_check_names_the_consumers_without_registration(self):
        self.change(consumers=[GART, "acme/ghost"])
        event = self.hand(ULID_A, "publish", GRUN, {"version": "1", "consumers": ["acme/late"]})
        code, out, err = self.run_cli("check", "--json")
        problems = json.loads(out)["problems"]
        self.assertEqual([p["code"] for p in problems], ["unregistered_repo"] * 2)
        self.assertIn("the consumer acme/ghost is not registered", problems[0]["message"])
        self.assertEqual(problems[1]["event"], event["id"])

    def test_an_invalid_created_is_no_message_and_check_says_why(self):
        self.change(consumers=[GART, GART])
        self.error("unknown_message", "show", CHANGE_SHORT)
        self.assertEqual(self.succeeds("list")["items"], [])
        code, out, err = self.run_cli("check", "--json")
        self.assertEqual([p["code"] for p in json.loads(out)["problems"]], ["bad_content"])


if __name__ == "__main__":
    unittest.main()
