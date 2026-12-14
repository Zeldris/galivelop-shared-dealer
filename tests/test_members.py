import json
import unittest
from pathlib import Path

from gvsd import core, ids, members, ops, schemas
from gvsd.datarepo import Snapshot
from gvsd.errors import Refused
from tests.test_core import DEST, MSG, ORIGIN, OTHER, at, created, ev

ADMIN = "ana@example.org"
GUEST = "bob@example.net"
T0 = "2026-12-05T09:00:00.000Z"
T1 = "2026-12-05T09:30:00.000Z"
T2 = "2026-12-05T10:30:00.000Z"


def entry(when, by, admin=False, receives=(), sends=(), removed=False):
    item = {"at": when, "by": by, "admin": admin, "receives": list(receives),
            "sends": [{"from": a, "to": b} for a, b in sends]}
    if removed:
        item["removed"] = True
    return item


def member(email, *history):
    return {"kind": "gvsd.member/1", "email": email, "history": list(history)}


def signed(event, email):
    event["actor"]["email"] = email
    return event


def codes(problems):
    return [(p.code, p.event or p.path) for p in problems]


class Schema(unittest.TestCase):
    def test_a_valid_member_and_the_optional_email(self):
        self.assertEqual(schemas.validate(member(ADMIN, entry(T0, ADMIN, True, ["zeldris/*"], [("zeldris/*", "zeldris/*")]))), [])
        self.assertEqual(schemas.validate(signed(created(), ADMIN)), [])
        self.assertEqual(schemas.validate(created()), [])

    def test_rejects_bad_members(self):
        for doc in (member("Ana@Example.org", entry(T0, ADMIN, True)), member(ADMIN),
                    member(ADMIN, entry(T0, ADMIN, True, ["sin-barra"])),
                    member(ADMIN, dict(entry(T0, ADMIN), extra=1))):
            self.assertNotEqual(schemas.validate(doc), [], doc)
        self.assertNotEqual(schemas.validate(signed(created(), "sin arroba")), [])

    def test_data_from_before_reads_the_same(self):
        folder = Path(__file__).parent / "fixtures"
        files = sorted(folder.rglob("*.json")) if folder.is_dir() else []
        for file in files:
            doc = json.loads(file.read_text(encoding="utf-8"))
            if doc.get("kind") == "gvsd.event/1":
                self.assertEqual(schemas.validate(doc), [], file)


class Pure(unittest.TestCase):
    def test_path(self):
        self.assertEqual(members.path("Ana@Example.org"), "members/ana__at__example.org.json")

    def test_wildcard_and_pairs(self):
        p = members.Permissions(False, ("zeldris/*",), (("zeldris/gart", "zeldris/*"),))
        self.assertTrue(p.can_receive("zeldris/grun"))
        self.assertFalse(p.can_receive("otro/grun"))
        self.assertTrue(p.can_send("zeldris/gart", "zeldris/grun"))
        self.assertFalse(p.can_send("zeldris/grun", "zeldris/gart"))

    def test_permissions_at_an_instant(self):
        docs = [member(ADMIN, entry(T0, ADMIN, True, ["zeldris/*"], [("zeldris/*", "zeldris/*")])),
                member(GUEST, entry(T1, ADMIN, False, [DEST]), entry(T2, ADMIN, removed=True))]
        timeline = members.replay(docs)
        self.assertIsNone(timeline.at(GUEST, T0))
        self.assertEqual(timeline.at(GUEST, T1).receives, (DEST,))
        self.assertIsNone(timeline.at(GUEST, T2))
        self.assertTrue(timeline.at("ANA@example.org", T2).admin)
        self.assertEqual(timeline.ignored, [])

    def test_a_change_without_admin_is_ignored(self):
        docs = [member(ADMIN, entry(T0, ADMIN, True)),
                member(GUEST, entry(T1, ADMIN, False, [DEST]), entry(T2, GUEST, True))]
        timeline = members.replay(docs)
        self.assertFalse(timeline.at(GUEST, T2).admin)
        self.assertEqual([p.code for p in timeline.ignored], [members.NOT_ADMIN])
        self.assertIn("no era admin", timeline.ignored[0].message)

    def test_the_first_member_must_make_themself_admin(self):
        timeline = members.replay([member(GUEST, entry(T0, ADMIN, True))])
        self.assertFalse(timeline.active)
        self.assertIn("primer Miembro", timeline.ignored[0].message)


class Audit(unittest.TestCase):
    def docs(self):
        return [member(ADMIN, entry(T0, ADMIN, True, ["zeldris/*"], [("zeldris/*", "zeldris/*")])),
                member(GUEST, entry(T1, ADMIN, False, [DEST], [(ORIGIN, DEST)]))]

    def test_no_members_nothing_to_check(self):
        self.assertEqual(members.audit([], [created(), ev("ack", 1, DEST)]), [])

    def test_events_from_before_the_first_member_pass(self):
        old = ev("created", 0, ORIGIN, created()["data"])
        old["at"] = "2026-12-04T10:00:00.000Z"
        self.assertEqual(members.audit(self.docs(), [old]), [])

    def test_permitted_events_pass(self):
        events = [signed(created(1), GUEST), signed(ev("ack", 2, DEST), GUEST), signed(ev("accept", 3, DEST, actor="person"), ADMIN)]
        self.assertEqual(members.audit(self.docs(), events), [])

    def test_event_outside_permissions_is_reported_with_its_reason(self):
        sent = signed(ev("created", 1, DEST, dict(created()["data"], to=ORIGIN)), GUEST)
        problems = members.audit(self.docs(), [sent])
        self.assertEqual(codes(problems), [(members.NOT_PERMITTED, sent["id"])])
        self.assertIn(f"no puede enviar de {DEST} a {ORIGIN}", problems[0].message)

    def test_receiving_needs_receives(self):
        first = signed(created(1), ADMIN)
        late = signed(ev("ack", 2, OTHER), GUEST)
        late["message"] = MSG
        problems = members.audit(self.docs(), [first, late])
        self.assertEqual(codes(problems), [(members.NOT_PERMITTED, late["id"])])
        self.assertIn(f"no puede recibir en {OTHER}", problems[0].message)

    def test_stranger_and_missing_email(self):
        stranger = signed(created(1), "eve@example.com")
        unsigned = ev("ack", 2, DEST)
        problems = members.audit(self.docs(), [stranger, unsigned])
        self.assertEqual(codes(problems), [(members.NOT_PERMITTED, stranger["id"]), (members.NO_EMAIL, unsigned["id"])])

    def test_permissions_at_the_instant_of_the_event(self):
        docs = [member(ADMIN, entry(T0, ADMIN, True, ["zeldris/*"], [("zeldris/*", "zeldris/*")])),
                member(GUEST, entry(T1, ADMIN, False, [DEST]), entry(T2, ADMIN, removed=True))]
        before = signed(ev("ack", 1, DEST), GUEST)
        before["at"] = "2026-12-05T09:45:00.000Z"
        after = signed(ev("reply", 2, DEST, {"text": "x"}), GUEST)
        after["at"] = "2026-12-05T11:00:00.000Z"
        problems = members.audit(docs, [signed(created(0), ADMIN), before, after])
        self.assertEqual(codes(problems), [(members.NOT_PERMITTED, after["id"])])

    def test_members_change_without_admin_is_reported(self):
        docs = self.docs() + [member("eve@example.com", entry(T2, GUEST, True))]
        self.assertEqual(codes(members.audit(docs, [])), [(members.NOT_ADMIN, "members/eve__at__example.com.json")])



class UnreadableMembersCloseThePermissions(unittest.TestCase):
    """LEV-2: un documento bajo `members/` que no se pudo leer no deja el Repo «sin Miembros»."""

    NOW = at(5)

    def snapshot(self, people, problems):
        events = [created(1)]
        return Snapshot(events, {ORIGIN: {}, DEST: {}}, people, problems, None, False, None)

    def admin(self):
        return {ADMIN: member(ADMIN, entry(T0, ADMIN, True, ["zeldris/*"], [("zeldris/*", "zeldris/*")]))}

    def assert_closed(self, snapshot, path):
        event = signed(created(5), ADMIN)
        with self.assertRaises(Refused) as caught:
            ops.authorize(snapshot, event)
        self.assertEqual(caught.exception.code, members.NOT_PERMITTED)
        self.assertIn(f"{path} cannot be read", caught.exception.message)
        with self.assertRaises(Refused) as caught:
            ops.authorize_repo(snapshot, ORIGIN, lambda: None, self.NOW, "register or rename")
        self.assertIn(f"{path} cannot be read", caught.exception.message)
        # Lectura: como quien no es Miembro, nada (y sin pedir el correo).
        self.assertEqual(ops.restrict(snapshot, None, self.NOW).events, [])
        self.assertEqual(ops.restrict(snapshot, ADMIN, self.NOW).events, [])

    def test_only_an_unreadable_member(self):
        path = members.path("adm@example.org")
        self.assert_closed(self.snapshot({}, [(path, "invalid")]), path)

    def test_an_unknown_file_under_members(self):
        self.assert_closed(self.snapshot({}, [("members/notes.txt", "unknown_file")]), "members/notes.txt")

    def test_without_members_nothing_is_closed(self):
        snapshot = self.snapshot({}, [("repos/x.json", "invalid")])
        ops.authorize(snapshot, signed(created(5), ADMIN))
        self.assertIs(ops.restrict(snapshot, None, self.NOW), snapshot)

    def test_a_readable_admin_still_works_and_the_unreadable_one_is_no_member(self):
        other = members.path(GUEST)
        snapshot = self.snapshot(self.admin(), [(other, "bad_json")])
        ops.authorize(snapshot, signed(created(5), ADMIN))
        ops.authorize_repo(snapshot, ORIGIN, lambda: ADMIN, self.NOW, "register or rename")
        self.assertEqual(len(ops.restrict(snapshot, ADMIN, self.NOW).events), 1)
        with self.assertRaises(Refused) as caught:
            ops.authorize(snapshot, signed(created(5), GUEST))
        self.assertIn(f"{GUEST} is not a member", caught.exception.message)
        self.assertEqual(ops.restrict(snapshot, GUEST, self.NOW).events, [])


if __name__ == "__main__":
    unittest.main()


class OneEmailPattern(unittest.TestCase):
    def test_both_schemas_and_the_code_share_one_pattern(self):
        folder = Path(__file__).parent.parent / "gvsd" / "schemas"
        event = json.loads((folder / "gvsd.event.1.schema.json").read_text(encoding="utf-8"))
        message = json.loads((folder / "gvsd.message.1.schema.json").read_text(encoding="utf-8"))
        member_ = json.loads((folder / "gvsd.member.1.schema.json").read_text(encoding="utf-8"))
        found = [event["properties"]["actor"]["properties"]["email"],
                 message["properties"]["events"]["items"]["properties"]["actor"]["properties"]["email"],
                 member_["$defs"]["email"]]
        for spec in found:
            self.assertEqual((spec["pattern"], spec["maxLength"]), (members.EMAIL_PATTERN, members.EMAIL_MAX))

    def test_what_breaks_a_windows_file_name_is_not_an_email(self):
        for bad in ("a|b@example.org", "a:b@example.org", "a*b@example.org", "a?b@example.org", 'a"b@example.org',
                    "a<b@example.org", "a>b@example.org", "dev/ops@example.org", "dev\\ops@example.org"):
            self.assertFalse(members.valid(bad), bad)
            self.assertNotEqual(schemas.validate(signed(created(), bad)), [], bad)
            self.assertNotEqual(schemas.validate(member(bad, entry(T0, bad, True))), [], bad)
            with self.assertRaisesRegex(ValueError, "not a valid email"):
                members.path(bad)

    def test_a_reserved_windows_name_has_no_member_path(self):
        with self.assertRaisesRegex(ValueError, "Windows cannot use"):
            members.path("con.x@example.org")

    def test_the_same_file_for_two_emails_is_known(self):
        self.assertEqual(members.path("x@y__at__example.org"), members.path("x__at__y@example.org"))


class HiddenAnnouncement(unittest.TestCase):
    """Una Espera cumplida solo por un Anuncio que el correo no ve cuenta igual para él que para los demás."""

    def snapshot(self):
        act = {"kind": "agent", "via": "cli", "email": "ext@example.org"}
        events = [
            ops._event(ids.new_ulid(), "01J00000000000000000000001", "created", "2026-12-13T10:00:00.000Z", "acme/c",
                       act, {"channel": "announcement", "title": "v1", "version": "1.0"}),
            ops._event(ids.new_ulid(), "01J00000000000000000000002", "created", "2026-12-13T10:00:01.000Z", "ext/x",
                       act, {"channel": "request", "request_type": "otro", "to": "acme/b", "title": "t",
                             "wait": {"repo": "acme/c", "version": "1.0"}}),
        ]
        adm = member("adm@example.org", entry("2026-12-13T09:00:00.000Z", "adm@example.org", True, ["acme/*"]))
        ext = member("ext@example.org", entry("2026-12-13T09:00:01.000Z", "adm@example.org", False, ["ext/x"],
                                              [("ext/x", "acme/b")]))
        return Snapshot(events, {}, {"adm@example.org": adm, "ext@example.org": ext}, [], None, False, None)

    def test_the_state_does_not_depend_on_who_looks(self):
        snapshot, mid = self.snapshot(), "01J00000000000000000000002"
        at_ = "2026-12-13T11:00:00.000Z"
        everyone = core.compute(snapshot.events, {}).messages[mid].effective_status
        self.assertEqual(everyone, "open")
        seen, result = ops.compute_visible(snapshot, "ext@example.org", at_)
        self.assertNotIn("01J00000000000000000000001", result.messages)  # el Anuncio sigue oculto
        self.assertEqual(result.messages[mid].effective_status, everyone)


class ChangeAfterAhead(unittest.TestCase):
    """`replay` ordena por `at`: un cambio nuevo no puede quedar antes de lo que ya hay con un reloj atrasado."""

    def test_a_change_goes_after_the_last_entry_of_the_target_and_the_author(self):
        ahead = "2026-12-20T00:00:00.000Z"
        adm = member("adm@example.org", entry(T0, "adm@example.org", True, ["acme/*"]))
        other = member("other@example.org", entry(T1, "adm@example.org", True, ["acme/*"]),
                       entry(ahead, "adm@example.org", True, ["acme/*"]))
        snapshot = Snapshot([], {}, {"adm@example.org": adm, "other@example.org": other}, [], None, False, None)
        outcome = {}
        write = ops.members_change("set", "adm@example.org", "other@example.org", outcome, receives=["acme/x"],
                                   now=lambda: T2)(snapshot)
        history = write.files[members.path("other@example.org")]["history"]
        self.assertEqual(history[-1]["at"], "2026-12-20T00:00:00.001Z", "the new entry must come 1 ms after the last")
        self.assertEqual(members.replay([adm, write.files[members.path("other@example.org")]])
                         .at("other@example.org", "2026-12-20T00:00:00.001Z").receives, ("acme/x",))


class AnnouncementsFollowTheSubscriber(unittest.TestCase):
    """Un Anuncio lo ve quien recibe en un Repo suscrito al Origen, no quien recibe en el Origen."""

    def setUp(self):
        act = {"kind": "agent", "via": "cli", "email": "adm@example.org"}
        self.events = [ops._event(ids.new_ulid(), "01J00000000000000000000001", "created", "2026-12-13T10:00:00.000Z",
                                  "acme/c", act, {"channel": "announcement", "title": "v1", "version": "1.0"})]
        self.adm = member("adm@example.org", entry("2026-12-13T09:00:00.000Z", "adm@example.org", True, ["acme/*"]))

    def seen_by(self, receives, subscriptions):
        ext = member("ext@example.org", entry("2026-12-13T09:00:01.000Z", "adm@example.org", False, receives))
        repos = {"acme/gart": {"kind": "gvsd.repo/1", "repo": "acme/gart", "subscriptions": subscriptions}}
        snapshot = Snapshot(self.events, repos, {"adm@example.org": self.adm, "ext@example.org": ext}, [], None,
                            False, None)
        return bool(ops.restrict(snapshot, "ext@example.org", "2026-12-13T11:00:00.000Z").events)

    def test_a_member_receiving_in_a_subscribed_repo_sees_it(self):
        self.assertTrue(self.seen_by(["acme/gart"], ["acme/c"]), "gart is subscribed to acme/c")

    def test_receiving_in_the_origin_or_in_an_unsubscribed_repo_does_not(self):
        self.assertFalse(self.seen_by(["acme/c"], []), "receiving in the origin is not subscribing")
        self.assertFalse(self.seen_by(["acme/gart"], []), "gart is not subscribed")


class FirstAddKeepsHistory(unittest.TestCase):
    def test_the_authors_old_history_is_kept_and_the_first_entry_is_added(self):
        old = entry(T0, "someone@example.org", False, ["acme/x"])  # no es admin de sí mismo: sin efecto, pero es historial
        snapshot = Snapshot([], {"acme/x": {}}, {"ana@example.org": member("ana@example.org", old)}, [], None,
                            False, None)
        outcome = {}
        write = ops.members_change("add", "ana@example.org", "bob@example.net", outcome,
                                   now=lambda: "2026-12-13T10:00:00.000Z")(snapshot)
        history = write.files[members.path("ana@example.org")]["history"]
        self.assertEqual(history[0], old, "the old entry must stay")
        self.assertEqual((len(history), history[-1]["admin"], history[-1]["by"]), (2, True, "ana@example.org"))
        self.assertTrue(outcome["activated"])


class FirstAddWithFutureHistory(unittest.TestCase):
    def test_first_entry_goes_after_an_older_entry_with_a_later_at(self):
        old = entry("2027-01-01T00:00:00.000Z", "someone@example.org", False, ["acme/x"])
        snapshot = Snapshot([], {"acme/x": {}}, {"ana@example.org": member("ana@example.org", old)}, [], None,
                            False, None)
        write = ops.members_change("add", "ana@example.org", "bob@example.net", {},
                                   now=lambda: "2026-12-13T10:00:00.000Z")(snapshot)
        history = write.files[members.path("ana@example.org")]["history"]
        self.assertGreater(history[-1]["at"], old["at"], "first must replay after the old entry")


class FirstAddWithAnUnreadableMember(unittest.TestCase):
    def test_an_unreadable_member_is_not_taken_for_no_members(self):
        # El único admin, con una fecha que no existe, sale de `snapshot.members`: el Repo no está «sin Miembros».
        snapshot = Snapshot([], {"acme/x": {}}, {}, [(members.path("adm@example.org"), "invalid")], None, False, None)
        with self.assertRaises(Refused) as caught:
            ops.members_change("add", "eve@example.org", "eve@example.org", {},
                               now=lambda: "2026-12-13T10:00:00.000Z")(snapshot)
        self.assertEqual(caught.exception.code, members.NOT_PERMITTED)
        self.assertIn("cannot be read", caught.exception.message)
