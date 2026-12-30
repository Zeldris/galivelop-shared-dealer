import json
import unittest
from pathlib import Path

from gvsd import core, ids, members, ops, schemas
from gvsd.datarepo import Snapshot
from gvsd.errors import Refused
from tests.test_core import (DEST, LATE, MSG, ORIGIN, OTHER, OWNER, USER_A, USER_B, adapt, agree, answer, at, change,
                             created, ev, objection, publish)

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


class ProposalPermissions(unittest.TestCase):
    """Una Propuesta sigue la regla de Petición y Aviso: el Origen envía al Destino y el Destino recibe."""

    FLOW = "zeldris/flujo"
    DATA = {"channel": "proposal", "to": FLOW, "title": "t", "body": "b"}

    def test_origin_sends_and_destination_receives(self):
        sender = members.Permissions(False, (), ((ORIGIN, self.FLOW),))
        receiver = members.Permissions(False, (self.FLOW,), ())
        nobody = members.Permissions(False, (), ())
        created_ev = ev("created", 0, ORIGIN, self.DATA)
        self.assertIsNone(members.denied(sender, created_ev, None, None))
        self.assertIn("no puede enviar de", members.denied(nobody, created_ev, None, None))
        ack = ev("ack", 1, self.FLOW)
        self.assertIsNone(members.denied(receiver, ack, self.DATA, ORIGIN))
        self.assertIn("no puede recibir en", members.denied(nobody, ack, self.DATA, ORIGIN))
        withdraw = ev("withdraw", 2, ORIGIN)
        self.assertIsNone(members.denied(sender, withdraw, self.DATA, ORIGIN))
        self.assertIn("no puede enviar de", members.denied(receiver, withdraw, self.DATA, ORIGIN))

    def test_can_see_follows_origin_and_destination(self):
        sender = members.Permissions(False, (), ((ORIGIN, self.FLOW),))
        receiver = members.Permissions(False, (self.FLOW,), ())
        stranger = members.Permissions(False, (), ())
        for perms, seen in ((sender, True), (receiver, True), (stranger, False)):
            self.assertEqual(members.can_see(perms, "proposal", ORIGIN, self.FLOW), seen)
        self.assertEqual(members.message_data(core.compute([ev("created", 0, ORIGIN, self.DATA)]).messages[MSG]),
                         {"channel": "proposal", "to": self.FLOW, "consumers": []})


class DeadlinePermissions(unittest.TestCase):
    """`deadline` es del Origen: pide `sends`, como lo demás suyo."""

    def test_it_needs_to_send_to_the_destination(self):
        data = {"channel": "request", "to": DEST, "title": "t", "request_type": "contrato"}
        move = ev("deadline", 1, ORIGIN, {"deadline": "2027-02-28"})
        self.assertIsNone(members.denied(members.Permissions(False, (), ((ORIGIN, DEST),)), move, data, ORIGIN))
        self.assertIn("no puede enviar de",
                      members.denied(members.Permissions(False, (ORIGIN, DEST), ()), move, data, ORIGIN))


class ChangePermissions(unittest.TestCase):
    """Un Cambio de contrato (v0.6): la misma regla al escribir (`ops.authorize`) y en `check` (`audit`)."""

    ALL = (USER_A, USER_B)

    def admin(self):
        return member(ADMIN, entry(T0, ADMIN, True, ["zeldris/*"], [("zeldris/*", "zeldris/*")]))

    def people(self, receives=(), sends=()):
        return [self.admin(), member(GUEST, entry(T1, ADMIN, False, receives, sends))]

    def judge(self, people, before, event):
        """Los motivos de `audit` sobre `event` (de GUEST), comprobando que escribirlo da lo mismo."""
        before = [signed(e, ADMIN) for e in before]
        event = signed(event, GUEST)
        audited = [p for p in members.audit(people, [*before, event]) if p.event == event["id"]]
        self.assertTrue(all(p.code == members.NOT_PERMITTED for p in audited), audited)
        snapshot = Snapshot(before, {}, {p["email"]: p for p in people}, [], None, False, None)
        found = core.compute(before).messages.get(MSG)
        given = ({"channel": "change", "to": None, "consumers": [c.repo for c in found.consumers]}, found.origin) \
            if found else ()
        try:
            ops.authorize(snapshot, event, *given)
            written = []
        except Refused as refused:
            self.assertEqual(refused.code, members.NOT_PERMITTED)
            written = [refused.message.partition(" is not permitted: ")[2]]
        self.assertEqual([p.message.partition(": ")[2] for p in audited], written)
        return written

    def test_the_owner_needs_to_send_to_every_consumer(self):
        owner_events = ([], change(1)), ([change(1)], publish(2)), ([change(1)], ev("withdraw", 2, OWNER)), \
            ([change(1), publish(2)], ev("close", 3, OWNER, {"reason": "x"}, actor="person")), \
            ([change(1)], ev("reply", 2, OWNER, {"text": "x"})), \
            ([change(1), ev("ack", 2, USER_A), objection(3, USER_A)], answer(4, USER_A))
        for before, event in owner_events:
            with self.subTest(event=event["event"]):
                some = self.people(sends=[(OWNER, USER_A)])
                self.assertEqual(self.judge(some, before, event), [f"no puede enviar de {OWNER} a {USER_B}"])
                self.assertEqual(self.judge(self.people(receives=self.ALL), before, event),
                                 [f"no puede enviar de {OWNER} a {USER_A}, {USER_B}"])
                both = self.people(sends=[(OWNER, USER_A), (OWNER, USER_B)])
                self.assertEqual(self.judge(both, before, event), [])

    def test_a_consumer_needs_to_receive_on_itself(self):
        seen = [change(1), ev("ack", 2, USER_A)]
        for before, event in (([change(1)], ev("ack", 2, USER_A)), (seen, agree(3, USER_A)), (seen, objection(3, USER_A)),
                              ([change(1), publish(2)], adapt(3, USER_A)), (seen, ev("reply", 3, USER_A, {"text": "x"}))):
            with self.subTest(event=event["event"]):
                wrong = self.people(receives=[USER_B], sends=[(OWNER, "zeldris/*"), (USER_A, OWNER)])
                self.assertEqual(self.judge(wrong, before, event), [f"no puede recibir en {USER_A}"])
                self.assertEqual(self.judge(self.people(receives=[USER_A]), before, event), [])

    def test_a_repo_that_is_neither_is_not_let_through(self):
        everything = self.people(receives=["zeldris/*"], sends=[("zeldris/*", "zeldris/*")])
        for event in (ev("ack", 2, OTHER), ev("reply", 2, OTHER, {"text": "x"}), publish(2, repo=OTHER),
                      ev("withdraw", 2, OTHER)):
            with self.subTest(event=event["event"]):
                self.assertEqual(self.judge(everything, [change(1)], event),
                                 [f"{OTHER} no es el Dueño ni un Consumidor del Cambio de contrato"])

    def test_publishing_counts_the_consumers_it_adds(self):
        people = self.people(sends=[(OWNER, USER_A), (OWNER, USER_B)])
        event = publish(2, version="1", consumers=[LATE])
        self.assertEqual(self.judge(people, [change(1)], event), [f"no puede enviar de {OWNER} a {LATE}"])

    def test_a_consumer_added_at_publishing_counts_only_from_then_on(self):
        people = self.people(receives=[LATE], sends=[(OWNER, USER_A), (OWNER, USER_B)])
        added = publish(3, version="1", consumers=[LATE])
        early, late = ev("reply", 2, OWNER, {"text": "x"}), ev("reply", 4, OWNER, {"text": "x"})
        too_soon, adapted = ev("reply", 2, LATE, {"text": "x"}), adapt(5, LATE)
        events = [signed(change(1), ADMIN), signed(added, ADMIN),
                  *(signed(e, GUEST) for e in (early, late, too_soon, adapted))]
        problems = members.audit(people, events)
        self.assertEqual({p.event: p.message for p in problems}, {
            too_soon["id"]: f"{GUEST}: {LATE} no es el Dueño ni un Consumidor del Cambio de contrato",
            late["id"]: f"{GUEST}: no puede enviar de {OWNER} a {LATE}"})

    def test_an_event_the_core_ignores_does_not_change_who_is_a_consumer(self):
        people = self.people(receives=[OTHER])
        for intruder in (publish(2, repo=OTHER, version="1", consumers=[OTHER]),
                         change(2, repo=OTHER, consumers=[OTHER]),
                         ev("created", 2, OTHER, {"channel": "announcement", "title": "t", "version": "1"})):
            with self.subTest(event=intruder["event"], channel=intruder["data"].get("channel")):
                self.assertEqual(self.judge(people, [change(1), intruder], ev("ack", 3, OTHER)),
                                 [f"{OTHER} no es el Dueño ni un Consumidor del Cambio de contrato"])

    def test_a_publish_of_another_repo_in_the_same_millisecond_does_not_move_the_publication(self):
        people = self.people(receives=[LATE], sends=[(OWNER, USER_A), (OWNER, USER_B)])
        id_of = "01J0000000000000000000000".__add__
        foreign = ev("publish", 2, OTHER, {"version": "1", "consumers": [LATE]}, id=id_of("1"))
        early = ev("reply", 2, LATE, {"text": "x"}, id=id_of("2"))
        real = ev("publish", 2, OWNER, {"version": "1", "consumers": [LATE]}, id=id_of("3"))
        events = [signed(e, ADMIN) for e in (change(1), foreign)] + [signed(e, GUEST) for e in (early, real)]
        problems = {p.event: p.message for p in members.audit(people, events)}
        self.assertEqual(problems.get(early["id"]),
                         f"{GUEST}: {LATE} no es el Dueño ni un Consumidor del Cambio de contrato")

    def test_an_owner_that_is_also_a_consumer(self):
        mine = change(1, consumers=[USER_A, OWNER])
        receives, sends = self.people(receives=[OWNER]), self.people(sends=[(OWNER, USER_A), (OWNER, OWNER)])
        seen = [mine, ev("ack", 2, OWNER)]
        self.assertEqual(self.judge(receives, [mine], ev("ack", 2, OWNER)), [])
        self.assertEqual(self.judge(sends, [mine], ev("ack", 2, OWNER)), [f"no puede recibir en {OWNER}"])
        for people in (receives, sends):  # una respuesta suelta vale con cualquiera de los dos papeles
            self.assertEqual(self.judge(people, [mine], ev("reply", 2, OWNER, {"text": "x"})), [])
        self.assertEqual(self.judge(receives, [*seen, objection(3, OWNER)], answer(4, OWNER)),
                         [f"no puede enviar de {OWNER} a {USER_A}, {OWNER}"])
        self.assertEqual(self.judge(receives, [mine], publish(2)), [f"no puede enviar de {OWNER} a {USER_A}, {OWNER}"])

    def test_an_invalid_created_is_left_to_the_core(self):
        for bad in (change(1, next="grun.lock/1"), change(1, consumers="zeldris/gworld")):
            follower = signed(ev("ack", 2, OTHER), GUEST)
            events = [signed(bad, ADMIN), follower]
            self.assertEqual(members.audit(self.people(), events), [])
            self.assertEqual(core.compute(events).ignored[-1].code, core.NO_CREATED)

    def test_without_members_anything_goes(self):
        event = change(1)
        self.assertEqual(members.audit([], [event]), [])
        snapshot = Snapshot([event], {}, {}, [], None, False, None)
        ops.authorize(snapshot, ev("ack", 2, OTHER), {"channel": "change", "consumers": [USER_A]}, OWNER)
        self.assertIs(ops.restrict(snapshot, None, at(5)), snapshot)

    def test_who_sees_it(self):
        events = [change(1), publish(2, version="1", consumers=[LATE])]
        for receives, sends, visible in (
                ([USER_B], [], True), ([LATE], [], True), ([], [(OWNER, USER_A)], True), ([], [(OWNER, LATE)], True),
                ([OWNER], [], False), ([], [(USER_A, OWNER)], False), ([OTHER], [(OWNER, OTHER)], False), ([], [], False)):
            with self.subTest(receives=receives, sends=sends):
                people = {p["email"]: p for p in self.people(receives, sends)}
                snapshot = Snapshot(events, {}, people, [], None, False, None)
                self.assertEqual(len(ops.restrict(snapshot, GUEST, at(5)).events), 2 if visible else 0)
        closed = Snapshot(events, {}, {}, [("members/x.json", "invalid")], None, False, None)
        self.assertEqual(ops.restrict(closed, GUEST, at(5)).events, [])
        with self.assertRaisesRegex(Refused, "members/x.json cannot be read"):
            ops.authorize(closed, signed(ev("ack", 3, USER_A), GUEST), {"channel": "change", "consumers": [USER_A]}, OWNER)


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


class FirstAddWithAMemberWithoutValidEntries(unittest.TestCase):
    """LEV-2: un Miembro legible cuyas entradas descarta todas `replay` (se borró a mano el archivo del admin) no deja
    el Repo «sin Miembros»: ni él ni nadie se hace primer admin, ni escribe, ni ve nada."""

    def snapshot(self):
        orphan = entry(T0, ADMIN, False, ["zeldris/*"])  # la dio un admin cuyo archivo ya no está
        return Snapshot([created(1)], {ORIGIN: {}, DEST: {}}, {GUEST: member(GUEST, orphan)}, [], None, False, None)

    def test_nobody_becomes_the_first_admin(self):
        for author in (GUEST, "eve@example.org"):
            with self.assertRaises(Refused) as caught:
                ops.members_change("add", author, "eve@example.org", {},
                                   now=lambda: "2026-12-13T10:00:00.000Z")(self.snapshot())
            self.assertEqual(caught.exception.code, members.NOT_PERMITTED)
            self.assertIn(f"{members.path(GUEST)} has no valid entry", caught.exception.message)

    def test_writes_are_refused_and_reads_show_nothing(self):
        snapshot = self.snapshot()
        with self.assertRaises(Refused) as caught:
            ops.authorize(snapshot, signed(created(5), "eve@example.org"))
        self.assertEqual(caught.exception.code, members.NOT_PERMITTED)
        self.assertIn(f"{members.path(GUEST)} has no valid entry", caught.exception.message)
        self.assertEqual(ops.restrict(snapshot, None, at(5)).events, [])


class FirstAddWithAnUnreadableMember(unittest.TestCase):
    def test_an_unreadable_member_is_not_taken_for_no_members(self):
        # El único admin, con una fecha que no existe, sale de `snapshot.members`: el Repo no está «sin Miembros».
        snapshot = Snapshot([], {"acme/x": {}}, {}, [(members.path("adm@example.org"), "invalid")], None, False, None)
        with self.assertRaises(Refused) as caught:
            ops.members_change("add", "eve@example.org", "eve@example.org", {},
                               now=lambda: "2026-12-13T10:00:00.000Z")(snapshot)
        self.assertEqual(caught.exception.code, members.NOT_PERMITTED)
        self.assertIn("cannot be read", caught.exception.message)
