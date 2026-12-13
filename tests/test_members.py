import json
import unittest
from pathlib import Path

from gvsd import members, schemas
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


if __name__ == "__main__":
    unittest.main()
