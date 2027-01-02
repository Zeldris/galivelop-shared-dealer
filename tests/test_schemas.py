import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gart import SchemaError, kind_id
from gvsd import ids, schemas

U1 = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
U2 = "01ARZ3NDEKTSV4RRFFQ69G5FAW"
AT = "2026-12-05T15:32:07.123Z"


def event(name, data, **extra):
    doc = {"kind": "gvsd.event/1", "id": U1, "message": U2, "event": name, "at": AT, "repo": "zeldris/grun",
           "actor": {"kind": "agent", "via": "claude"}, "data": data}
    doc.update(extra)
    return doc


REQUEST = {"channel": "request", "to": "zeldris/gart", "title": "t", "request_type": "contrato"}
PROPOSAL = {"channel": "proposal", "to": "zeldris/flujo", "title": "t", "body": "b"}
CHANGE = {"channel": "change", "title": "t", "body": "b", "consumers": ["zeldris/gworld"],
          "contract": {"current": "grun.lock/1", "next": "grun.lock/2", "breaking": True},
          "draft": {"commit": "abc1234", "schema": "schemas/grun.lock.2.json"}}
VALID = {
    "created request": event("created", REQUEST),
    "created request wait": event("created", dict(REQUEST, body="b", wait={"repo": "zeldris/gart", "version": "0.4"})),
    "created notice": event("created", {"channel": "notice", "to": "zeldris/gart", "title": "t"}),
    "created announcement": event("created", {"channel": "announcement", "title": "t", "version": "0.4.1"}),
    "created proposal": event("created", PROPOSAL),
    "created proposal full": event("created", dict(PROPOSAL, repos=["zeldris/gart", "zeldris/grun"], commit="abc1234")),
    "defer": event("defer", {"reason": "luego"}),
    "apply": event("apply", {"version": "0.11.1"}),
    "ack": event("ack", {}),
    "accept": event("accept", {}),
    "reject": event("reject", {"reason": "no"}),
    "deliver commit": event("deliver", {"delivery": {"commit": "abc1234"}}),
    "deliver version": event("deliver", {"delivery": {"version": "0.4"}}),
    "deliver file": event("deliver", {"delivery": {"file": "docs/x.md"}}),
    "close": event("close", {}),
    "withdraw": event("withdraw", {"reason": "x"}),
    "reply": event("reply", {"text": "hola"}),
    "wait": event("wait", {"wait": {"repo": "zeldris/gart", "version": "0.4"}}),
    "created change": event("created", CHANGE),
    "agree": event("agree", {}),
    "agree reason": event("agree", {"reason": "x"}),
    "object": event("object", {"reason": "x"}),
    "reply objection": event("reply", {"text": "x", "objection": "zeldris/gworld"}),
    "publish commit": event("publish", {"commit": "abc1234"}),
    "publish version": event("publish", {"version": "0.5.0", "consumers": ["a/b"], "without": ["a/c"],
                                         "despite": ["a/d"], "reason": "x"}),
    "adapt commit": event("adapt", {"commit": "abc1234"}),
    "adapt version": event("adapt", {"version": "1"}),
    "adapt dropped": event("adapt", {"dropped": True}),
}
REPO = {"kind": "gvsd.repo/1", "repo": "zeldris/grun", "short": "grun", "added": AT, "subscriptions": ["zeldris/gart"]}
ITEM = {"id": U1, "short": "P-9g5fav", "channel": "request", "request_type": "contrato", "status": "open",
        "role": "destination", "action": "ack", "from": "zeldris/grun", "to": "zeldris/gart", "title": "t",
        "created": AT, "updated": AT, "replies": 0, "last_by": "zeldris/grun"}
REPOS = {"kind": "gvsd.repos/1", "repos": [REPO]}
INBOX = {"kind": "gvsd.inbox/1", "repo": "zeldris/gart", "at": AT, "items": [ITEM]}
INBOXES = {"kind": "gvsd.inboxes/1", "at": AT, "inboxes": [INBOX]}
MESSAGE = {"kind": "gvsd.message/1", "id": U1, "short": "P-9g5fav", "channel": "request", "request_type": "contrato",
           "status": "open", "from": "zeldris/grun", "to": "zeldris/gart", "title": "t", "body": "b", "created": AT,
           "updated": AT, "wait": {"repo": "zeldris/gart", "version": "0.4", "met": True},
           "delivery": {"commit": "abc1234"}, "replies": [{"repo": "zeldris/gart", "actor": "agent", "at": AT, "text": "x"}],
           "events": [{"id": U2, "event": "created", "at": AT, "repo": "zeldris/grun",
                       "actor": {"kind": "agent", "via": "t"}, "applied": True},
                      {"id": None, "applied": False, "reason": "invalid"}]}
ANNOUNCEMENT = {"kind": "gvsd.message/1", "id": U1, "short": "N-9g5fav", "channel": "announcement",
                "status": "published", "from": "zeldris/gart", "title": "t", "version": "0.4", "created": AT,
                "updated": AT, "replies": [], "events": []}
LIST = {"kind": "gvsd.list/1", "at": AT, "stale": False, "items": [MESSAGE, ANNOUNCEMENT]}


class SchemasTest(unittest.TestCase):
    def rejects(self, doc, text):
        errors = schemas.validate(doc)
        self.assertTrue(any(text in e for e in errors), (text, errors))

    def test_valid_events(self):
        for name, doc in VALID.items():
            self.assertEqual(schemas.validate(doc), [], name)

    def test_valid_repo_and_inbox(self):
        self.assertEqual(schemas.validate(REPO), [])
        self.assertEqual(schemas.validate(INBOX), [])
        self.assertEqual(schemas.validate(dict(INBOX, items=[])), [])
        notice = dict(ITEM, channel="notice", short="A-9g5fav")
        del notice["request_type"]
        self.assertEqual(schemas.validate(dict(INBOX, items=[notice])), [])

    def test_proposal_events(self):
        self.rejects(event("created", dict(PROPOSAL, extra=1)), 'unknown property "extra"')
        self.rejects(event("created", dict(PROPOSAL, request_type="otro")), 'unknown property "request_type"')
        self.rejects(event("created", dict(PROPOSAL, pieces=[{"key": "a", "description": "x"}])),
                     'unknown property "pieces"')
        self.rejects(event("created", dict(PROPOSAL, wait={"repo": "a/b", "version": "1"})), 'unknown property "wait"')
        self.rejects(event("created", {k: v for k, v in PROPOSAL.items() if k != "to"}), 'missing required property "to"')
        self.rejects(event("created", {k: v for k, v in PROPOSAL.items() if k != "title"}),
                     'missing required property "title"')
        self.rejects(event("created", dict(PROPOSAL, repos=[])), "at least 1")
        self.rejects(event("created", dict(PROPOSAL, repos=["no-repo"])), "does not match")
        self.rejects(event("created", dict(PROPOSAL, commit="XYZ")), "does not match")
        self.rejects(event("apply", {}), 'missing required property "version"')
        self.rejects(event("apply", {"version": "x"}), "does not match")
        self.rejects(event("apply", {"version": "1", "extra": 1}), 'unknown property "extra"')
        self.rejects(event("defer", {"reason": ""}), "at least 1 characters")
        self.rejects(event("defer", {"extra": 1}), 'unknown property "extra"')

    def test_consulta_event_message_and_inbox(self):
        consulta = dict(REQUEST, request_type="consulta")
        full = dict(consulta, body="how?", paths=["src/a.rs", "docs"], commit="abc1234", deadline="2027-02-28")
        for doc in (event("created", consulta), event("created", full),
                    event("deliver", {"delivery": {"answer": "see src/a.rs"}})):
            self.assertEqual(schemas.validate(doc), [])
        for name, value in (("paths", ["a"]), ("commit", "abc1234"), ("deadline", "2027-02-28")):
            self.rejects(event("created", dict(REQUEST, **{name: value})), "no value is allowed")
            self.rejects(event("created", dict(REQUEST, request_type="activo", **{name: value})), "no value is allowed")
        self.rejects(event("created", dict(consulta, pieces=[{"key": "a", "description": "x"}])), "no value is allowed")
        self.rejects(event("created", dict(consulta, deadline="28/02/2027")), "does not match")
        self.rejects(event("created", dict(consulta, paths=[])), "at least 1")
        self.rejects(event("created", dict(consulta, commit="XYZ")), "does not match")
        self.rejects(event("deliver", {"delivery": {"answer": ""}}), "at least 1 characters")
        self.rejects(event("deliver", {"delivery": {"answer": "x", "commit": "abc1234"}}), "at most 1")
        self.rejects(event("deliver", {"delivery": {"answer": "x"}, "files": [
            {"path": "a", "size": 1, "sha256": "a" * 64}]}), "no value is allowed")
        message = dict(MESSAGE, request_type="consulta", status="delivered", delivery={"answer": "see src/a.rs"},
                       paths=["src/a.rs"], commit="abc1234", deadline="2027-02-28")
        del message["wait"]
        self.assertEqual(schemas.validate(message), [])
        for name, value in (("paths", ["a"]), ("commit", "abc1234")):
            self.rejects(dict(message, request_type="contrato", **{name: value}), "no value is allowed")
        item = dict(ITEM, request_type="consulta", deadline="2027-02-28")
        self.assertEqual(schemas.validate(dict(INBOX, items=[item])), [])
        self.rejects(dict(INBOX, items=[dict(item, deadline="soon")]), "does not match")

    def test_deadline_of_any_request(self):
        self.assertEqual(schemas.validate(event("deadline", {"deadline": "2027-02-28"})), [])
        self.rejects(event("deadline", {}), 'missing required property "deadline"')
        self.rejects(event("deadline", {"deadline": "28/02/2027"}), "does not match")
        self.rejects(event("deadline", {"deadline": "2027-02-28", "extra": 1}), 'unknown property "extra"')
        self.rejects(event("created", dict(PROPOSAL, deadline="2027-02-28")), 'unknown property "deadline"')
        message = dict(MESSAGE, request_type="contrato", deadline="2027-02-28",
                       events=[{"id": U1, "event": "deadline", "applied": True}])
        self.assertEqual(schemas.validate(message), [])
        self.rejects(dict(message, channel="notice"), "no value is allowed")

    def test_proposal_message_and_inbox(self):
        message = {"kind": "gvsd.message/1", "id": U1, "short": "R-9g5fav", "channel": "proposal", "status": "deferred",
                   "from": "zeldris/grun", "to": "zeldris/flujo", "title": "t", "body": "b", "created": AT, "updated": AT,
                   "repos": ["zeldris/gart"], "commit": "abc1234", "reason": "luego", "replies": [],
                   "events": [{"id": U2, "event": "defer", "applied": True}]}
        for status in ("open", "seen", "accepted", "deferred", "rejected", "applied", "withdrawn"):
            self.assertEqual(schemas.validate(dict(message, status=status)), [], status)
        self.assertEqual(schemas.validate(dict(message, status="applied", applied_version="0.11.1")), [])
        self.assertEqual(schemas.validate(dict(LIST, items=[message])), [])
        self.rejects(dict(message, short="X-9g5fav"), "does not match")
        self.rejects({k: v for k, v in message.items() if k != "to"}, 'missing required property "to"')
        for name in ("repos", "commit", "reason", "applied_version"):
            self.rejects(dict(MESSAGE, **{name: ["a/b"] if name == "repos" else "1"}), "no value is allowed here")
        for name, value in (("request_type", "contrato"), ("wait", {"repo": "a/b", "version": "1", "met": True}),
                            ("delivery", {"version": "1"}), ("returns", []), ("files", []), ("pieces", [])):
            self.rejects(dict(message, **{name: value}), "no value is allowed here")
        for status in ("waiting", "delivered", "closed", "published"):
            self.rejects(dict(message, status=status), "must be one of")
        for status in ("applied", "deferred"):
            self.rejects(dict(MESSAGE, status=status), "must be one of")
        item = dict(ITEM, channel="proposal", short="R-9g5fav", status="deferred", action="apply")
        del item["request_type"]
        self.assertEqual(schemas.validate(dict(INBOX, items=[item])), [])
        self.rejects(dict(INBOX, items=[dict(item, action="deliver")]), "must be one of")
        self.rejects(dict(INBOX, items=[dict(item, status="delivered")]), "must be one of")
        self.rejects(dict(INBOX, items=[dict(item, request_type="otro")]), "no value is allowed here")
        self.rejects(dict(INBOX, items=[dict(ITEM, status="deferred")]), "must be one of")

    def test_repos(self):
        self.assertEqual(schemas.validate(REPOS), [])
        self.assertEqual(schemas.validate(dict(REPOS, repos=[])), [])
        self.assertEqual(schemas.validate(dict(REPOS, stale=True, synced=AT)), [])
        self.rejects(dict(REPOS, stale=False), "must be exactly true")
        self.rejects(dict(REPOS, synced="ayer"), "does not match the expected format")
        self.rejects(dict(REPOS, extra=1), 'unknown property "extra"')
        self.rejects({"kind": "gvsd.repos/1"}, 'missing required property "repos"')
        self.rejects(dict(REPOS, repos=[dict(REPO, short="Grun!")]), "/repos/0/short: does not match")
        self.rejects(dict(REPOS, repos=[dict(REPO, kind="gvsd.repos/1")]), "must be exactly")

    def test_message_and_list(self):
        for doc in (MESSAGE, ANNOUNCEMENT, dict(MESSAGE, stale=True, synced=AT), LIST,
                    dict(LIST, items=[], stale=True, synced=AT)):
            self.assertEqual(schemas.validate(doc), [], doc["kind"])
        self.rejects(dict(ANNOUNCEMENT, to="zeldris/grun"), "no value is allowed here")
        self.rejects({k: v for k, v in ANNOUNCEMENT.items() if k != "version"}, 'missing required property "version"')
        self.rejects({k: v for k, v in MESSAGE.items() if k != "to"}, 'missing required property "to"')
        self.rejects(dict(MESSAGE, status="done"), "must be one of")
        self.rejects(dict(MESSAGE, stale=False), "must be exactly true")
        self.rejects(dict(MESSAGE, delivery={}), "at least 1 properties")
        self.rejects(dict(MESSAGE, wait={"repo": "zeldris/gart", "version": "0.4"}), 'missing required property "met"')
        self.rejects(dict(LIST, items=[dict(MESSAGE, extra=1)]), 'unknown property "extra"')
        self.rejects({k: v for k, v in LIST.items() if k != "stale"}, 'missing required property "stale"')
        self.assertEqual(schemas.validate(dict(INBOX, stale=True, synced=AT, ack={
            "action": "acked", "messages": [{"message": U1, "short": "P-9g5fav"}], "commit": "a" * 40, "attempts": 1})), [])
        self.assertEqual(schemas.validate(dict(INBOX, ack={"action": "unchanged", "messages": [], "commit": None,
                                                           "attempts": None})), [])
        self.rejects(dict(INBOX, ack={"action": "x", "messages": [], "commit": None, "attempts": None}), "must be one of")

    def test_data_mark(self):
        mark = {"kind": "gvsd.data/1", "created": AT}
        self.assertEqual(schemas.validate(mark), [])
        self.rejects({"kind": "gvsd.data/1"}, 'missing required property "created"')
        self.rejects(dict(mark, created="2026-12-05"), "does not match the expected format")
        self.rejects(dict(mark, extra=1), 'unknown property "extra"')

    def test_settings(self):
        settings = {"kind": "gvsd.settings/1", "idle_days": 7}
        for days in (1, 7, 365):
            self.assertEqual(schemas.validate(dict(settings, idle_days=days)), [])
        self.rejects(dict(settings, idle_days=0), "at least 1")
        self.rejects(dict(settings, idle_days=366), "at most 365")
        for days in (True, 7.5, "7"):
            self.rejects(dict(settings, idle_days=days), "integer")
        self.rejects({"kind": "gvsd.settings/1"}, 'missing required property "idle_days"')
        self.rejects(dict(settings, extra=1), 'unknown property "extra"')
        self.assertEqual(schemas.validate({"idle_days": 7}), ['/: missing "kind"'])

    def test_foreign_namespace_in_folder_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(shutil.copytree(schemas.FOLDER, Path(tmp) / "schemas"))
            (folder / "grun.nope.0.schema.json").write_text('{"$id": "grun.nope/0"}', encoding="utf-8")
            with mock.patch.object(schemas, "FOLDER", folder), mock.patch.object(schemas, "_registry", None):
                with self.assertRaisesRegex(SchemaError, "not to the owner 'gvsd'"):
                    schemas.registry()

    def test_kind(self):
        doc = copy.deepcopy(VALID["ack"])
        del doc["kind"]
        self.rejects(doc, 'missing "kind"')
        self.rejects(dict(doc, kind="gvsd.nope/1"), "unknown kind")
        self.rejects([], "must be an object")

    def test_ulid_over_48_bits_rejected(self):
        for field in ("message", "id"):
            self.rejects(event("ack", {}, **{field: "Z" * 26}), "does not match the expected format")
        self.assertEqual(schemas.validate(event("ack", {}, id="7" + "Z" * 25)), [])
        self.rejects(dict(INBOX, items=[dict(ITEM, id="8" + "0" * 25)]), "does not match the expected format")

    def test_inboxes_holds_inbox_documents(self):
        self.assertEqual(schemas.validate(INBOXES), [])
        self.assertEqual(schemas.validate(dict(INBOXES, inboxes=[], stale=True, synced=AT)), [])
        self.rejects(dict(INBOXES, inboxes=[dict(INBOX, items=[dict(ITEM, action="x")])]), "must be one of")
        self.rejects({"kind": "gvsd.inboxes/1", "inboxes": []}, 'missing required property "at"')
        self.rejects(dict(INBOXES, ack={}), "ack")

    def test_late_in_inbox_and_message(self):
        marks = [{"type": "overdue", "since": AT}, {"type": "idle", "since": AT}]
        item = {k: v for k, v in ITEM.items() if k not in ("action", "replies", "last_by")}
        item.update(status="waiting", late=marks)
        self.assertEqual(schemas.validate(dict(INBOX, late=[item])), [])
        self.assertEqual(schemas.validate(dict(MESSAGE, late=marks)), [])
        self.rejects(dict(INBOX, late=[]), "late")
        self.rejects(dict(INBOX, late=[dict(item, action="ack")]), "action")
        self.rejects(dict(INBOX, items=[dict(ITEM, late=marks)]), "late")
        self.rejects(dict(MESSAGE, late=[{"type": "stuck", "since": AT}]), "must be one of")

    def test_message_wait_and_back_to(self):
        wait = {"message": U2, "short": "P-9g5fav", "status": "rejected", "met": False, "fell": True}
        self.assertEqual(schemas.validate(dict(MESSAGE, wait=wait)), [])
        self.assertEqual(schemas.validate(dict(MESSAGE, wait={"message": U2, "met": False})), [])
        for status in ("open", "seen", "accepted"):
            self.assertEqual(schemas.validate(dict(MESSAGE, status="waiting", back_to=status)), [], status)
        self.rejects(dict(MESSAGE, status="waiting"), 'missing required property "back_to"')
        self.rejects(dict(MESSAGE, back_to="open"), "no value is allowed here")
        self.rejects(dict(MESSAGE, status="waiting", back_to="delivered"), "must be one of")
        for name, value in (("repo", "a/b"), ("version", "1")):
            self.rejects(dict(MESSAGE, wait=dict(wait, **{name: value})), "no value is allowed here")
        for name in ("short", "status", "fell"):
            version = {"repo": "a/b", "version": "1", "met": False, name: wait[name]}
            self.rejects(dict(MESSAGE, wait=version), "no value is allowed here")
        self.rejects(dict(MESSAGE, wait=dict(wait, fell=False)), "must be exactly")
        self.rejects(dict(MESSAGE, wait={"message": U2}), 'missing required property "met"')

    def test_wait_fell_in_the_inbox(self):
        fell = {"message": U2, "short": "P-aaaaaa", "status": "withdrawn"}
        self.assertEqual(schemas.validate(dict(INBOX, items=[dict(ITEM, wait_fell=fell)])), [])
        self.assertEqual(schemas.validate(dict(INBOXES, inboxes=[dict(INBOX, items=[dict(ITEM, wait_fell=fell)])])), [])
        self.rejects(dict(INBOX, items=[dict(ITEM, wait_fell=dict(fell, status="delivered"))]), "must be one of")
        self.rejects(dict(INBOX, items=[dict(ITEM, wait_fell={"message": U2, "short": "P-aaaaaa"})]), 'missing required property "status"')
        notice = dict(ITEM, channel="notice", wait_fell=fell)
        del notice["request_type"]
        self.rejects(dict(INBOX, items=[notice]), "no value is allowed here")

    def test_ulid_pattern_matches_ids(self):
        folder = Path(schemas.__file__).parent / "schemas"
        for name in ("gvsd.event.1.schema.json", "gvsd.inbox.1.schema.json"):
            with self.subTest(schema=name):
                doc = json.loads((folder / name).read_text(encoding="utf-8"))
                defs = doc.get("$defs") or doc.get("definitions")
                self.assertEqual(defs["ulid"]["pattern"], ids.ULID_PATTERN)

    def test_event_rejections(self):
        self.rejects(event("explode", {}), "must be one of")
        self.rejects(event("created", {"channel": "request", "to": "zeldris/gart", "title": "t"}),
                     'missing required property "request_type"')
        self.rejects(event("created", dict(REQUEST, request_type="raro")), "must be one of")
        self.rejects(event("created", {"channel": "announcement", "title": "t", "version": "1", "to": "zeldris/gart"}),
                     'unknown property "to"')
        self.rejects(event("created", {"channel": "announcement", "title": "t"}), 'missing required property "version"')
        self.rejects(event("created", {"channel": "notice", "to": "zeldris/gart"}), 'missing required property "title"')
        self.rejects(event("deliver", {"delivery": {"commit": "abc1234", "file": "x"}}), "at most 1 properties")
        self.rejects(event("deliver", {"delivery": {}}), "at least 1 properties")
        self.rejects(event("deliver", {}), 'missing required property "delivery"')
        self.rejects(event("reply", {}), 'missing required property "text"')
        self.rejects(event("wait", {}), 'missing required property "wait"')
        self.rejects(event("ack", {"x": 1}), 'unknown property "x"')

    def test_assets_valid(self):
        piece = {"key": "73", "description": "d", "format": "svg", "width": 32, "height": 32, "path": "src/a.svg"}
        files = [{"path": "a", "size": 0, "sha256": "f" * 64}, {"path": "b", "size": 3, "sha256": "0" * 64, "piece": "73",
                                                                  "candidate": True},
                 {"path": "c", "size": 3, "sha256": "0" * 64, "candidate": False}]
        for doc in (event("created", dict(REQUEST, request_type="activo", pieces=[piece, {"key": "a", "description": "x"}])),
                    event("created", dict(REQUEST, request_type="activo",
                                          pieces=[{"key": "a" * 64, "description": "x"}])),
                    event("created", dict(REQUEST, request_type="activo",
                                          pieces=[{"key": "a", "description": "x"}] * 1000)),
                    event("deliver", {"delivery": {"commit": "c" * 40}, "files": files}),
                    event("deliver", {"delivery": {"commit": "c" * 64}, "files": files}),
                    event("return", {"reason": "no vale"})):
            self.assertEqual(schemas.validate(doc), [])

    def test_assets_rejections(self):
        ok = {"path": "a", "size": 1, "sha256": "a" * 64}
        pieces = lambda items, **kw: event("created", dict(REQUEST, request_type=kw.get("t", "activo"), pieces=items))
        deliver = lambda files, delivery=None: event("deliver", {"delivery": delivery or {"commit": "c" * 40},
                                                                  "files": files})
        piece = {"key": "a", "description": "x"}
        self.rejects(pieces([piece], t="otro"), "no value is allowed here")
        self.rejects(event("created", dict(REQUEST, request_type="activo", pieces=[])), "at least 1")
        self.rejects(pieces([piece] * 1001), "at most 1000")
        self.rejects(pieces([dict(piece, key="a" * 65)]), "does not match")
        self.rejects(pieces([dict(piece, key="A")]), "does not match")
        self.rejects(pieces([{"key": "a"}]), 'missing required property "description"')
        self.rejects(pieces([dict(piece, width=0)]), "must be at least 1")
        self.rejects(deliver([]), "at least 1")
        self.rejects(deliver([ok] * 1001), "at most 1000")
        self.rejects(deliver([ok], {"version": "0.4"}), "no value is allowed here")
        self.rejects(deliver([ok], {"file": "x"}), "no value is allowed here")
        for size in (7, 39, 41, 63):
            self.rejects(deliver([ok], {"commit": "c" * size}), "does not match")
            self.assertEqual(schemas.validate(event("deliver", {"delivery": {"commit": "c" * size}})), [])
        self.rejects(deliver([dict(ok, size=-1)]), "must be at least 0")
        self.rejects(deliver([dict(ok, size=True)]), "integer")
        self.rejects(deliver([dict(ok, size=1.5)]), "integer")
        self.rejects(deliver([dict(ok, sha256="A" * 64)]), "does not match")
        self.rejects(deliver([dict(ok, sha256="a" * 63)]), "does not match")
        self.rejects(deliver([dict(ok, path=3)]), "string")
        self.rejects(deliver([dict(ok, path="")]), "at least 1")
        self.rejects(deliver([dict(ok, candidate=True)]), 'missing required property "piece"')
        self.rejects(deliver([dict(ok, candidate="si", piece="a")]), "boolean")
        self.rejects(deliver([dict(ok, piece="A")]), "does not match")
        self.rejects(deliver([dict(ok, extra=1)]), 'unknown property "extra"')
        self.rejects(event("return", {}), 'missing required property "reason"')
        self.rejects(event("return", {"reason": ""}), "at least 1")
        self.rejects(event("return", {"reason": "x", "y": 1}), 'unknown property "y"')

    def test_integer_maximum(self):
        big, over = 9007199254740991, 9007199254740992
        piece = lambda **kw: event("created", dict(REQUEST, request_type="activo",
                                                   pieces=[dict({"key": "a", "description": "x"}, **kw)]))
        file_ = lambda n: event("deliver", {"delivery": {"commit": "c" * 40},
                                            "files": [{"path": "a", "size": n, "sha256": "a" * 64}]})
        for doc in (piece(width=big, height=big), file_(big)):
            self.assertEqual(schemas.validate(doc), [])
        for doc in (piece(width=over), piece(height=over), file_(over)):
            self.rejects(doc, "at most 9007199254740991")
        msg = dict(MESSAGE, pieces=[{"key": "a", "description": "x", "width": over}])
        self.rejects(msg, "at most 9007199254740991")
        msg = dict(MESSAGE, files=[{"path": "a", "size": over, "sha256": "a" * 64}])
        self.rejects(msg, "at most 9007199254740991")

    def test_shared_defs_match_between_event_and_message(self):
        load = lambda n: json.loads((Path(schemas.__file__).parent / "schemas" / f"gvsd.{n}.1.schema.json").read_text("utf-8"))
        ev_defs, msg_defs = load("event")["$defs"], load("message")["$defs"]
        for name in ("pieces", "files", "pieceKey", "sha256"):
            self.assertEqual(ev_defs[name], msg_defs[name], name)

    def test_every_commit_of_an_event_shares_its_definition(self):
        text = (Path(schemas.__file__).parent / "schemas" / "gvsd.event.1.schema.json").read_text("utf-8")
        self.assertEqual(text.count(json.loads(text)["$defs"]["commit"]["pattern"]), 1)
        for commit in ("c" * 6, "c" * 65, "C" * 7, 1234567):
            self.assertNotEqual(schemas.validate(event("deliver", {"delivery": {"commit": commit}})), [], commit)

    def test_message_with_assets(self):
        doc = dict(MESSAGE, pieces=[{"key": "a", "description": "x"}], files=[{"path": "a", "size": 1, "sha256": "a" * 64,
                                                                              "piece": "a"}],
                   returns=[{"repo": "zeldris/grun", "actor": "person", "at": AT, "reason": "r"}])
        doc["events"] = doc["events"] + [{"id": U1, "event": "return", "applied": True, "at": AT, "repo": "zeldris/grun",
                                          "actor": {"kind": "agent", "via": "t"}}]
        self.assertEqual(schemas.validate(doc), [])
        self.assertEqual(schemas.validate(dict(LIST, items=[doc])), [])
        self.rejects(dict(MESSAGE, returns=[{"repo": "zeldris/grun", "actor": "person", "at": AT}]),
                     'missing required property "reason"')
        self.rejects(dict(MESSAGE, files=[{"path": "a", "size": 1, "sha256": "x"}]), "does not match")

    def test_malformed_nested(self):
        self.rejects(event("created", dict(REQUEST, wait={"repo": "zeldris/gart"})), 'missing required property "version"')
        self.rejects(event("created", {"channel": "notice", "to": "zeldris/gart", "title": "t", "extra": 1}),
                     'unknown property "extra"')

    def test_non_string_key_does_not_raise(self):
        self.rejects({"kind": "gvsd.event/1", 1: 2}, "cannot be validated")

    def test_format_rejections(self):
        self.rejects(event("ack", {}, id="01ARZ3NDEKTSV4RRFFQ69G5FAI"), "does not match the expected format")
        self.rejects(event("ack", {}, id="abc"), "does not match the expected format")
        self.rejects(event("ack", {}, at="2026-12-05T15:32:07Z"), "does not match the expected format")
        self.rejects(event("ack", {}, repo="grun"), "does not match the expected format")
        self.rejects(event("ack", {}, repo="Zeldris/grun"), "/repo: does not match the expected format")  # Q-28
        self.rejects(dict(REPO, subscriptions=["zeldris/Gart"]), "does not match the expected format")
        self.rejects(dict(INBOX, repo="zeldris/GART"), "/repo: does not match the expected format")
        self.rejects(event("wait", {"wait": {"repo": "a/b", "version": "v0.4"}}), "does not match the expected format")
        self.rejects(event("ack", {}, extra=1), 'unknown property "extra"')

    def test_wait_is_a_version_or_a_message_never_both(self):
        target = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
        self.assertEqual(schemas.validate(event("wait", {"wait": {"message": target}})), [])
        for mixed in ({"repo": "a/b"}, {"version": "1"}, {"repo": "a/b", "version": "1"}):
            self.assertTrue(schemas.validate(event("wait", {"wait": dict(mixed, message=target)})), mixed)
        self.assertEqual(schemas.validate(event("wait", {"wait": None})), [])
        self.assertTrue(schemas.validate(event("created", dict(REQUEST, wait=None))))
        self.rejects(event("wait", {"wait": {}}), 'missing required property "repo"')
        self.rejects(event("wait", {"wait": {"message": "abc"}}), "does not match the expected format")
        self.rejects(event("created", dict(REQUEST, wait={"message": target})), 'unknown property "message"')

    def test_repo_and_inbox_rejections(self):
        self.rejects(dict(INBOX, items=[dict(ITEM, channel="notice", short="A-9g5fav")]), "no value is allowed here")
        self.rejects(dict(REPO, short="Grun!"), "does not match the expected format")
        self.rejects(dict(REPO, subscriptions=["grun"]), "does not match the expected format")
        self.rejects(dict(INBOX, items=[dict(ITEM, status="waiting")]), "must be one of")
        bad = dict(ITEM)
        del bad["request_type"]
        self.rejects(dict(INBOX, items=[bad]), 'missing required property "request_type"')


    def test_change_rejections(self):
        created = lambda **extra: event("created", dict(CHANGE, **extra))
        for name in ("title", "body", "contract", "draft", "consumers"):
            data = dict(CHANGE)
            del data[name]
            self.rejects(event("created", data), f'missing required property "{name}"')
        self.rejects(created(to="zeldris/gart"), 'unknown property "to"')
        self.rejects(created(consumers=[]), "at least 1")
        self.assertEqual(schemas.validate(created(consumers=[f"a/r{n}" for n in range(200)])), [])
        self.rejects(created(consumers=[f"a/r{n}" for n in range(201)]), "at most 200")
        self.rejects(created(consumers=["Zeldris/gart"]), "does not match")
        self.rejects(created(draft={"commit": "xyz", "schema": "a"}), "does not match")
        self.rejects(created(draft={"commit": "abc1234"}), 'missing required property "schema"')
        for bad in ("grun.lock", "grun.lock/01", "Grun.lock/1", "lock/1"):
            self.rejects(created(contract=dict(CHANGE["contract"], next=bad)), "does not match")
        self.rejects(created(contract=dict(CHANGE["contract"], next="grun.lock/" + "1" * 191)), "at most 200")
        self.rejects(created(contract=dict(CHANGE["contract"], breaking="si")), "boolean")
        self.rejects(event("object", {}), 'missing required property "reason"')
        self.rejects(event("agree", {"x": 1}), 'unknown property "x"')
        self.rejects(event("reply", {"text": "x", "objection": "gworld"}), "does not match")
        self.rejects(event("publish", {}), 'missing required property "version"')
        self.rejects(event("publish", {"commit": "abc1234", "version": "1"}), "no value is allowed here")
        self.rejects(event("publish", {"version": "1", "despite": ["a/b"]}), "reason")
        for name in ("consumers", "without", "despite"):
            self.rejects(event("publish", {"version": "1", "reason": "x", name: []}), "at least 1")
        self.rejects(event("adapt", {}), "at least 1 properties")
        self.rejects(event("adapt", {"commit": "abc1234", "version": "1"}), "at most 1 properties")
        self.rejects(event("adapt", {"version": "1", "dropped": True}), "at most 1 properties")
        self.rejects(event("adapt", {"dropped": False}), "/data/dropped")

    def test_contract_id_is_the_one_of_gart_and_of_the_declarations(self):
        load = lambda n: json.loads((Path(schemas.__file__).parent / "schemas" / f"gvsd.{n}.1.schema.json").read_text("utf-8"))
        contract = load("event")["$defs"]["contractId"]
        self.assertEqual(contract["pattern"], kind_id.PATTERN)
        self.assertEqual(contract, load("consumes")["$defs"]["contract"]["properties"]["id"])

    def test_change_in_the_inbox(self):
        item = {k: v for k, v in ITEM.items() if k != "request_type"}
        item.update(channel="change", short="C-9g5fav")
        inbox = lambda base, **extra: dict(INBOX, items=[dict(base, **extra)])
        for status, action in (("open", "ack"), ("open", "answer"), ("open", "publish"), ("published", "adapt")):
            self.assertEqual(schemas.validate(inbox(item, status=status, action=action)), [])
        self.rejects(inbox(item, request_type="contrato"), "no value is allowed here")
        self.rejects(inbox(item, action="deliver"), "must be one of")
        self.rejects(inbox(item, status="accepted"), "must be one of")
        # Lo nuevo no entra en los otros Canales.
        self.rejects(inbox(ITEM, status="published"), "must be one of")
        self.rejects(inbox(ITEM, action="adapt"), "must be one of")

class ChangeMessageTest(unittest.TestCase):
    CHANGE = {"kind": "gvsd.message/1", "id": U1, "short": "C-9g5fav", "channel": "change", "status": "published",
              "from": "zeldris/grun", "title": "t", "body": "b", "created": AT, "updated": AT, "replies": [], "events": [],
              "contract": {"current": "grun.lock/1", "next": "grun.lock/2", "breaking": True},
              "draft": {"commit": "abc1234", "schema": "s.json"}, "published": {"version": "1", "at": AT},
              "consumers": [{"repo": "a/b", "response": "objected", "reason": "x", "answered": False},
                            {"repo": "a/c", "response": "pending", "adapted": {"dropped": True, "at": AT}}]}

    def test_valid_alone_and_in_a_list(self):
        self.assertEqual(schemas.validate(self.CHANGE), [])
        self.assertEqual(schemas.validate(dict(LIST, items=[self.CHANGE, MESSAGE])), [])

    def test_each_field_belongs_to_its_channel(self):
        for key in ("contract", "draft", "consumers"):
            self.assertTrue(any(key in e for e in schemas.validate({k: v for k, v in self.CHANGE.items() if k != key})))
        self.assertTrue(any("/to" in e for e in schemas.validate(dict(self.CHANGE, to="a/b"))))
        for key in ("contract", "draft", "published", "consumers"):
            for other in (MESSAGE, ANNOUNCEMENT):
                errors = schemas.validate(dict(other, **{key: self.CHANGE[key]}))
                self.assertTrue(any(f"/{key}" in e for e in errors), (key, errors))
        without_to = {k: v for k, v in MESSAGE.items() if k != "to"}
        self.assertTrue(any("to" in e for e in schemas.validate(without_to)))

    def test_rejects_bad_consumers_and_publication(self):
        for bad in ({"repo": "a/b", "response": "objected", "reason": "x"},
                    {"repo": "a/b", "response": "agreed", "answered": True}, {"repo": "a/b", "response": "maybe"},
                    {"repo": "a/b", "response": "seen", "adapted": {"commit": "abc1234", "version": "1", "at": AT}}):
            errors = schemas.validate(dict(self.CHANGE, consumers=[bad]))
            self.assertTrue(any("/consumers/0" in e for e in errors), (bad, errors))
        errors = schemas.validate(dict(self.CHANGE, published={"at": AT}))
        self.assertTrue(any("/published" in e for e in errors), errors)
        for bad in ({"at": AT, "version": "1", "commit": "abc1234"}, {"at": AT, "version": "1", "without": ["x"]},
                    {"at": AT, "version": "1", "reason": ""}):
            self.assertTrue(any("/published" in e for e in schemas.validate(dict(self.CHANGE, published=bad))), bad)

    def test_publication_reply_objection_and_closed(self):
        published = {"commit": "abc1234", "at": AT, "without": ["a/c"], "despite": ["a/b"], "reason": "r"}
        change = dict(self.CHANGE, published=published, closed={"at": AT, "reason": "r"},
                      replies=[{"repo": "a/o", "actor": "agent", "at": AT, "text": "t", "objection": "a/b"}])
        self.assertEqual(schemas.validate(change), [])
        for key, value in (("closed", {"at": AT}), ("closed", {"at": AT, "reason": "r", "x": 1}),
                           ("replies", [{"repo": "a/o", "actor": "agent", "at": AT, "text": "t", "objection": "no"}])):
            self.assertTrue(any(f"/{key}" in e for e in schemas.validate(dict(change, **{key: value}))), key)
        for other in (MESSAGE, ANNOUNCEMENT):
            self.assertTrue(any("/closed" in e for e in schemas.validate(dict(other, closed=change["closed"]))))
            reply = dict(other["replies"][0] if other["replies"] else MESSAGE["replies"][0], objection="a/b")
            self.assertTrue(any("/replies/0" in e for e in schemas.validate(dict(other, replies=[reply]))))


if __name__ == "__main__":
    unittest.main()
