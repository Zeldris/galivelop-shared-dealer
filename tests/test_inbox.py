import unittest

from gvsd import core, ids, inbox, schemas
from tests.test_core import (DEST, LATE, ORIGIN, OTHER, OWNER, REQ, USER_A, USER_B, adapt, agree, answer, at, change,
                             compatible, created, ev, objection, publish, ulid)

AT = "2026-12-05T11:00:00.000Z"
NOTICE = {"channel": "notice", "to": DEST, "title": "n"}


def ack(n=1):
    return ev("ack", n, DEST)


def accept(n=2):
    return ev("accept", n, DEST, actor="person")


def deliver(n=3):
    return ev("deliver", n, DEST, {"delivery": {"file": "a"}})


def deliver_answer(n=3):
    return ev("deliver", n, DEST, {"delivery": {"answer": "see src/a.rs"}})


def msg(events, mid, versions=None):
    return [dict(e, message=mid) for e in events]


def build(events, repo, versions=None):
    doc = inbox.build_inbox(core.compute(events, versions), repo, AT, idle_days=7)
    assert schemas.validate(doc) == [], schemas.validate(doc)
    return doc


class InboxTest(unittest.TestCase):
    M = "01ARZ3NDEKTSV4RRFFQ69G5FAV"

    def only(self, events, repo, versions=None):
        items = build(events, repo, versions)["items"]
        return items[0] if items else None

    def test_document(self):
        doc = build([created()], DEST)
        self.assertEqual((doc["kind"], doc["repo"], doc["at"]), ("gvsd.inbox/1", DEST, AT))
        self.assertEqual(build([], DEST)["items"], [])

    def test_destination_rows(self):
        for events, action, status in (([created()], "ack", "open"), ([created(), ack()], "decide", "seen"),
                                       ([created(), ack(), accept()], "deliver", "accepted")):
            item = self.only(events, DEST)
            self.assertEqual((item["role"], item["action"], item["status"]), ("destination", action, status))

    def test_origin_row(self):
        events = [created(), ack(), accept(), deliver()]
        item = self.only(events, ORIGIN)
        self.assertEqual((item["role"], item["action"], item["status"]), ("origin", "close", "delivered"))
        self.assertIsNone(self.only(events, DEST))

    def test_after_a_return_the_destination_delivers_and_the_origin_waits_for_nothing(self):
        events = [created(), ack(), accept(), deliver(), ev("return", 4, ORIGIN, {"reason": "no vale"})]
        item = self.only(events, DEST)
        self.assertEqual((item["role"], item["action"], item["status"], item["last_by"]),
                         ("destination", "deliver", "accepted", ORIGIN))
        self.assertIsNone(self.only(events, ORIGIN))
        self.assertEqual(self.only(events + [deliver(5)], ORIGIN)["action"], "close")

    def test_consulta_rows_carry_the_type_and_the_deadline(self):
        ask = created(request_type="consulta", deadline="2027-02-28", paths=["src/a.rs"])
        item = self.only([ask, ack(), accept()], DEST)
        self.assertEqual((item["request_type"], item["deadline"], item["action"]), ("consulta", "2027-02-28", "deliver"))
        answered = deliver_answer()
        item = self.only([ask, ack(), accept(), answered], ORIGIN)
        self.assertEqual((item["role"], item["action"], item["request_type"]), ("origin", "close", "consulta"))
        self.assertNotIn("deadline", self.only([created(), ack()], DEST))

    def test_notice(self):
        item = self.only([ev("created", 0, ORIGIN, NOTICE)], DEST)
        self.assertEqual((item["channel"], item["action"], item["short"], "request_type" in item),
                         ("notice", "ack", ids.short_id("notice", self.M), False))
        self.assertIsNone(self.only([ev("created", 0, ORIGIN, NOTICE)], ORIGIN))
        self.assertIsNone(self.only([ev("created", 0, ORIGIN, NOTICE), ack()], DEST))

    def test_fields(self):
        item = self.only([created(), ev("reply", 5, ORIGIN, {"text": "x"}), ev("reply", 6, DEST, {"text": "y"})], DEST)
        self.assertEqual(item, {"id": self.M, "short": ids.short_id("request", self.M), "channel": "request",
                                "request_type": "contrato", "status": "open", "role": "destination", "action": "ack",
                                "from": ORIGIN, "to": DEST, "title": "t", "created": at(0), "updated": at(6),
                                "replies": 2, "last_by": DEST})

    def test_last_by_is_the_repo_of_the_last_event(self):
        self.assertEqual(self.only([created()], DEST)["last_by"], ORIGIN)
        self.assertEqual(self.only([created(), ack()], DEST)["last_by"], DEST)
        self.assertEqual(self.only([created(), ack(), ev("reply", 5, ORIGIN, {"text": "x"})], DEST)["last_by"], ORIGIN)
        self.assertEqual(self.only([created(), ack(), accept(), deliver()], ORIGIN)["last_by"], DEST)
        # Un evento ignorado no cambia quién movió el mensaje.
        self.assertEqual(self.only([created(), ev("ack", 1, ORIGIN)], DEST)["last_by"], ORIGIN)

    def test_not_listed(self):
        self.assertIsNone(self.only([created(), ack()], ORIGIN))  # seen visto desde el Origen
        self.assertIsNone(self.only([created(), ack(), accept()], ORIGIN))
        self.assertIsNone(self.only([created()], ORIGIN))
        self.assertIsNone(self.only([created()], OTHER))
        for last in (ev("withdraw", 9, ORIGIN), ):
            self.assertIsNone(self.only([created(), last], DEST))
        self.assertIsNone(self.only([created(), ack(), ev("reject", 2, DEST, actor="person")], DEST))
        closed = [created(), ack(), accept(), deliver(), ev("close", 4, ORIGIN)]
        self.assertIsNone(self.only(closed, ORIGIN))
        self.assertIsNone(self.only(closed, DEST))

    def test_waiting_not_listed(self):
        w = {"repo": DEST, "version": "0.4"}
        self.assertIsNone(self.only([created(wait=w)], DEST))
        self.assertIsNotNone(self.only([created(wait=w)], DEST, {DEST: ["0.4"]}))

    def test_announcement_not_listed(self):
        ann = ev("created", 0, DEST, {"channel": "announcement", "title": "a", "version": "1"})
        for repo in (DEST, ORIGIN):
            self.assertIsNone(self.only([ann], repo))

    def test_order_by_created(self):
        a, b, c = ulid(), ulid(), ulid()
        events = (msg([ev("created", 3, ORIGIN, REQ)], a) + msg([ev("created", 1, ORIGIN, REQ)], c)
                  + msg([ev("created", 2, ORIGIN, NOTICE)], b))
        self.assertEqual([i["id"] for i in build(events, DEST)["items"]], [c, b, a])

    def test_writes_to_itself(self):
        mine = dict(REQ, to=ORIGIN)

        def mk(*rest):
            return [ev("created", 0, ORIGIN, mine)] + list(rest)
        self.assertEqual(self.only(mk(), ORIGIN)["role"], "destination")
        own = [ev("ack", 1, ORIGIN), ev("accept", 2, ORIGIN, actor="person"),
               ev("deliver", 3, ORIGIN, {"delivery": {"file": "a"}})]
        self.assertEqual(self.only(mk(*own[:2]), ORIGIN)["role"], "destination")
        item = self.only(mk(*own), ORIGIN)
        self.assertEqual((item["role"], item["action"]), ("origin", "close"))
        self.assertEqual(len(build(mk(*own), ORIGIN)["items"]), 1)

    def test_withdrawn_notice_not_listed(self):
        events = [ev("created", 0, ORIGIN, NOTICE), ev("withdraw", 1, ORIGIN)]
        self.assertEqual(core.compute(events).messages[self.M].status, "withdrawn")
        for repo in (DEST, ORIGIN):
            self.assertIsNone(self.only(events, repo))

    def test_only_this_repo(self):
        other = ulid()
        events = [created()] + msg([ev("created", 1, ORIGIN, dict(REQ, to=OTHER))], other)
        self.assertEqual([i["id"] for i in build(events, DEST)["items"]], [self.M])
        self.assertEqual([i["id"] for i in build(events, OTHER)["items"]], [other])


class MessageWaitInbox(unittest.TestCase):
    """La Petición M, en `open`, `seen` o `accepted`, se pone (segundo 10) a esperar a la Petición TARGET."""

    TARGET = "01ARZ3NDEKTSV4RRFFQ69G5FT1"

    def events(self, state, *after):
        steps = [ack(), accept()][:("open", "seen", "accepted").index(state)]
        target = dict(ev("created", 0, ORIGIN, REQ), message=self.TARGET)
        return [created(), target, *steps, ev("wait", 10, DEST, {"wait": {"message": self.TARGET}}), *after]

    def target(self, name, n, repo=DEST, data=None, actor="agent"):
        return dict(ev(name, n, repo, data or {}, actor), message=self.TARGET)

    def delivered(self):
        return [self.target("ack", 20), self.target("accept", 21, actor="person"),
                self.target("deliver", 22, data={"delivery": {"file": "a"}})]

    def item(self, events):
        found = [i for i in build(events, DEST)["items"] if i["id"] == InboxTest.M]
        return found[0] if found else None

    ACTIONS = (("open", "ack"), ("seen", "decide"), ("accepted", "deliver"))

    def test_leaves_while_pending_and_comes_back_when_met(self):
        for state, action in self.ACTIONS:
            self.assertIsNone(self.item(self.events(state)), state)
            item = self.item(self.events(state, *self.delivered()))
            self.assertEqual((item["status"], item["action"], item["updated"], item["last_by"], "wait_fell" in item),
                             (state, action, at(22), DEST, False), state)

    def test_leaves_again_when_the_delivery_is_returned(self):
        back = self.target("return", 30, ORIGIN, {"reason": "no"})
        self.assertIsNone(self.item(self.events("seen", *self.delivered(), back)))

    def test_fallen_wait_says_which_message_and_how(self):
        for state, action in self.ACTIONS:
            item = self.item(self.events(state, self.target("withdraw", 30, ORIGIN)))
            self.assertEqual((item["status"], item["action"], item["updated"], item["last_by"], item["wait_fell"]),
                             (state, action, at(30), ORIGIN, {"message": self.TARGET, "short": "P-9g5ft1", "status": "withdrawn"}), state)
        rejected = [self.target("ack", 20), self.target("reject", 30, actor="person")]
        self.assertEqual(self.item(self.events("open", *rejected))["wait_fell"]["status"], "rejected")

    def test_fallen_wait_is_gone_once_the_request_moves(self):
        gone = self.target("withdraw", 30, ORIGIN)
        for state, move in (("seen", accept(31)), ("accepted", deliver(31)),
                            ("open", ev("reply", 31, ORIGIN, {"text": "x"}))):
            events = self.events(state, gone, move)
            repo = ORIGIN if move["event"] == "deliver" else DEST
            item = build(events, repo)["items"]
            self.assertNotIn("wait_fell", next(i for i in item if i["id"] == InboxTest.M), move["event"])
        # Ni un Acuse ni un evento ignorado la mueven; sí lo que se decide después del Acuse.
        seen = self.item(self.events("open", gone, ack(31)))
        self.assertEqual((seen["status"], seen["updated"], seen["wait_fell"]["status"]), ("seen", at(31), "withdrawn"))
        later = build(self.events("open", gone, ack(31), accept(32)), DEST)["items"]
        self.assertNotIn("wait_fell", next(i for i in later if i["id"] == InboxTest.M))
        self.assertIn("wait_fell", self.item(self.events("open", gone, ev("ack", 31, ORIGIN))))

    def test_no_wait_fell_without_a_message_wait(self):
        self.assertNotIn("wait_fell", self.item([created()]))
        tags = self.item_by_tags()
        self.assertEqual((tags["updated"], "wait_fell" in tags), (at(0), False))
        removed = self.events("open", self.target("withdraw", 30, ORIGIN), ev("wait", 31, DEST, {"wait": None}))
        self.assertNotIn("wait_fell", self.item(removed))

    def item_by_tags(self):
        doc = build([created(wait={"repo": DEST, "version": "0.4"})], DEST, {DEST: ["0.4"]})
        return doc["items"][0]

    def test_late_agrees_with_items(self):
        def late_of(events):
            doc = inbox.build_inbox(core.compute(events), DEST, "2030-01-01T00:00:00.000Z", idle_days=7)
            self.assertEqual(schemas.validate(doc), [])
            return next(((i["status"], i["updated"], [m["type"] for m in i["late"]]) for i in doc.get("late", [])
                         if i["id"] == InboxTest.M), None)

        due = ev("deadline", 11, ORIGIN, {"deadline": "2026-12-10"})
        for state, _ in self.ACTIONS:
            self.assertEqual(late_of(self.events(state, due)), ("waiting", at(11), ["overdue"]), state)
            self.assertEqual(late_of(self.events(state, due, *self.delivered())), (state, at(22), ["overdue", "idle"]))
            gone = self.target("withdraw", 30, ORIGIN)
            self.assertEqual(late_of(self.events(state, due, gone)), (state, at(30), ["overdue", "idle"]))


class LateInbox(unittest.TestCase):
    """La lista `late`: todos los mensajes en Retraso del Repo, sin tocar `items`."""

    def doc(self, events, repo, moment="2030-01-01T00:00:00.000Z"):
        doc = inbox.build_inbox(core.compute(events), repo, moment, idle_days=7)
        assert schemas.validate(doc) == [], schemas.validate(doc)
        return doc

    def test_absent_without_delays_and_items_unchanged(self):
        now = self.doc([created()], DEST, AT)
        later = self.doc([created()], DEST)
        self.assertNotIn("late", now)
        self.assertEqual(later["items"], now["items"])
        self.assertEqual(len(later["late"]), 1)

    def test_the_origin_sees_it_without_an_action(self):
        events = [created(deadline="2026-12-10", request_type="consulta"), ack(), accept()]
        doc = self.doc(events, ORIGIN)
        self.assertEqual(doc["items"], [])
        self.assertEqual(doc["late"], [{
            "id": InboxTest.M, "short": ids.short_id("request", InboxTest.M), "channel": "request",
            "request_type": "consulta", "status": "accepted", "role": "origin", "from": ORIGIN, "to": DEST,
            "title": "t", "created": at(0), "updated": at(2), "deadline": "2026-12-10",
            "late": [{"type": "overdue", "since": "2026-12-11T00:00:00.000Z"},
                     {"type": "idle", "since": "2026-12-12T10:00:02.000Z"}]}])
        self.assertEqual(self.doc(events, DEST)["late"][0]["role"], "destination")
        self.assertNotIn("late", self.doc(events, OTHER))

    def test_waiting_status_and_order_by_created(self):
        first = ulid()
        events = [created(5, wait={"repo": DEST, "version": "9"}), ev("deadline", 6, ORIGIN, {"deadline": "2026-12-10"})]
        events += msg([ev("created", 1, ORIGIN, REQ)], first)
        late = self.doc(events, DEST)["late"]
        self.assertEqual([(i["id"], i["status"]) for i in late], [(first, "open"), (InboxTest.M, "waiting")])

    def test_role_without_an_action(self):
        events = [created(wait={"repo": DEST, "version": "9"}), ev("deadline", 1, ORIGIN, {"deadline": "2026-12-10"})]
        for repo, role in ((DEST, "destination"), (ORIGIN, "origin")):
            doc = self.doc(events, repo)
            self.assertEqual((doc["items"], [i["role"] for i in doc["late"]]), ([], [role]))

    def test_change(self):
        doc = self.doc([change()], OWNER)
        self.assertEqual((doc["items"], doc["late"][0]["role"], doc["late"][0]["to"]), ([], "origin", OWNER))
        self.assertEqual(self.doc([change()], USER_A)["late"][0]["role"], "destination")
        self.assertNotIn("late", self.doc([change()], OTHER))


class ChangeInbox(unittest.TestCase):
    """La tabla de `docs/design/v0.6.md`, «Contratos», del Cambio de contrato."""

    def rows(self, *events):
        """Papel y acción del Dueño, de los dos Consumidores y de uno de fuera."""
        found = []
        for repo in (OWNER, USER_A, USER_B, OTHER):
            items = build(events, repo)["items"]
            found.append((items[0]["role"], items[0]["action"]) if items else None)
        self.assertIsNone(found.pop())
        return found

    def test_item(self):
        m = InboxTest.M
        self.assertEqual(build([change()], USER_A)["items"], [
            {"id": m, "short": ids.short_id("change", m), "channel": "change", "status": "open", "role": "destination",
             "action": "ack", "from": OWNER, "to": USER_A, "title": "t", "created": at(0), "updated": at(0), "replies": 0,
             "last_by": OWNER}])
        item = build([compatible()], OWNER)["items"][0]
        self.assertEqual((item["from"], item["to"], item["role"]), (OWNER, OWNER, "origin"))

    def stamp(self, events, repo):
        item = build(events, repo)["items"][0]
        return item["updated"], item["last_by"]

    def test_a_consumer_item_ignores_what_other_consumers_do(self):
        base = [change()]
        self.assertEqual(self.stamp(base, USER_A), (at(0), OWNER))
        for others in ([ev("ack", 1, USER_B)], [ev("ack", 1, USER_B), agree(2, USER_B)],
                       [ev("ack", 1, USER_B), agree(2, USER_B), ev("reply", 3, USER_B, {"text": "y"})],
                       [ev("ack", 1, USER_B), ev("reply", 2, USER_B, {"text": "x"})]):
            with self.subTest(others=[e["event"] for e in others]):
                self.assertEqual(self.stamp(base + others, USER_A), (at(0), OWNER))
        published = base + [publish(3, version="1")]
        self.assertEqual(self.stamp(published + [adapt(4, USER_B)], USER_A), (at(3), OWNER))

    def test_a_consumer_item_moves_with_the_owner_and_with_itself(self):
        events = [change(), ev("ack", 1, USER_A), ev("ack", 2, USER_B), objection(3, USER_B)]
        self.assertEqual(self.stamp(events, USER_A), (at(1), USER_A))
        events.append(ev("reply", 4, OWNER, {"text": "x"}))
        self.assertEqual(self.stamp(events, USER_A), (at(4), OWNER))
        events.append(answer(5, USER_B))
        self.assertEqual(self.stamp(events, USER_A), (at(4), OWNER))
        events.append(publish(6))
        self.assertEqual(self.stamp(events, USER_A), (at(6), OWNER))

    def test_the_owner_item_keeps_the_whole_message(self):
        events = [change(), ev("ack", 1, USER_A), ev("ack", 2, USER_B), objection(3, USER_B)]
        self.assertEqual(self.stamp(events, OWNER), (at(3), USER_B))

    def test_an_answer_to_an_objection_moves_only_the_one_answered(self):
        events = [change(), ev("ack", 1, USER_A), ev("ack", 2, USER_B), objection(3, USER_B)]
        self.assertEqual(self.stamp(events + [answer(4, USER_B)], USER_A), (at(1), USER_A))
        message = next(iter(core.compute(events + [answer(4, USER_B)]).messages.values()))
        self.assertEqual(message.consumer(USER_B).stamp, (at(4), OWNER))

    def test_an_owner_that_is_also_a_consumer_is_stamped_as_a_consumer(self):
        events = [change(consumers=[OWNER, USER_B]), ev("ack", 1, OWNER), ev("ack", 2, USER_B)]
        item = build(events, OWNER)["items"][0]
        self.assertEqual((item["role"], item["updated"], item["last_by"]), ("destination", at(1), OWNER))

    def test_the_owner_stamp_is_the_whole_message(self):
        events = [change(), ev("ack", 1, USER_A), ev("ack", 2, USER_B), objection(3, USER_B), ev("reply", 4, USER_A, {"text": "x"}),
                  answer(5, USER_B), ev("reply", 6, OWNER, {"text": "x"}), publish(7), adapt(8, USER_A)]
        for n in range(1, len(events) + 1):
            result = core.compute(events[:n])
            message = next(iter(result.messages.values()))
            item = inbox.build_inbox(result, OWNER, AT, idle_days=7)["items"]
            with self.subTest(events=n):
                if item:
                    self.assertEqual((item[0]["updated"], item[0]["last_by"]), (message.updated, message.last_by))
                self.assertEqual(message.concern(OWNER, "origin"), (message.updated, message.last_by))

    def test_breaking_cycle(self):
        ack_, decide, adapt_ = (("destination", name) for name in ("ack", "decide", "adapt"))
        answer_, publish_ = ("origin", "answer"), ("origin", "publish")
        events = [change()]
        for new, expected in (
                ([], [None, ack_, ack_]),
                ([ev("ack", 1, USER_A)], [None, decide, ack_]),
                ([ev("ack", 2, USER_B), agree(3, USER_B)], [None, decide, None]),
                ([objection(4, USER_A)], [answer_, None, None]),
                ([answer(5, USER_A)], [publish_, None, None]),
                ([objection(6, USER_A)], [answer_, None, None]),
                ([answer(7, USER_A), publish(8)], [None, adapt_, adapt_]),
                ([adapt(9, USER_A)], [None, None, adapt_]),
                ([adapt(10, USER_B)], [None, None, None])):
            events += new
            with self.subTest(after=[e["event"] for e in events]):
                self.assertEqual(self.rows(*events), expected)

    def test_answer_goes_before_the_missing_responses(self):
        self.assertEqual(self.rows(change(), ev("ack", 1, USER_A), objection(2, USER_A)),
                         [("origin", "answer"), None, ("destination", "ack")])

    def test_answer_stays_after_publishing(self):
        events = [change(), ev("ack", 1, USER_A), objection(2, USER_A), publish(3)]
        adapt_ = ("destination", "adapt")
        self.assertEqual(self.rows(*events), [("origin", "answer"), adapt_, adapt_])
        self.assertEqual(self.rows(*events, answer(4, USER_A)), [None, adapt_, adapt_])

    def test_compatible_asks_nothing_to_consumers_until_published(self):
        self.assertEqual(self.rows(compatible()), [("origin", "publish"), None, None])
        self.assertEqual(self.rows(compatible(), publish(1)), [None, ("destination", "adapt"), ("destination", "adapt")])

    def test_final_and_late_consumer(self):
        self.assertEqual(self.rows(change(), ev("withdraw", 1, OWNER)), [None, None, None])
        closed = [change(), publish(1), ev("close", 2, OWNER, {"reason": "x"}, "person")]
        self.assertEqual(self.rows(*closed), [None, None, None])
        item = build([change(), publish(1, version="1", consumers=[LATE])], LATE)["items"][0]
        self.assertEqual((item["action"], item["status"]), ("adapt", "published"))

    def test_owner_that_is_also_a_consumer(self):
        events = [change(consumers=[OWNER])]
        self.assertEqual(build(events, OWNER)["items"][0]["role"], "destination")
        events += [ev("ack", 1, OWNER), agree(2, OWNER)]
        self.assertEqual(build(events, OWNER)["items"][0]["action"], "publish")


class ProposalInboxTest(unittest.TestCase):
    PROPOSAL = {"channel": "proposal", "to": DEST, "title": "p", "body": "b"}

    def test_destination_actions_by_state_and_final_states_ask_nothing(self):
        sequence = [("open", [], "ack"), ("seen", [ev("ack", 1, DEST)], "decide"),
                    ("deferred", [ev("ack", 1, DEST), ev("defer", 2, DEST, {"reason": "r"}, "person")], "decide"),
                    ("accepted", [ev("ack", 1, DEST), ev("accept", 2, DEST, {}, "person")], "apply")]
        for status, more, action in sequence:
            events = [ev("created", 0, ORIGIN, self.PROPOSAL)] + more
            item = build(events, DEST)["items"][0]
            self.assertEqual((item["status"], item["role"], item["action"], item["channel"]),
                             (status, "destination", action, "proposal"))
            self.assertEqual(build(events, ORIGIN)["items"], [])
        final = [ev("created", 0, ORIGIN, self.PROPOSAL), ev("ack", 1, DEST), ev("accept", 2, DEST, {}, "person"),
                 ev("apply", 3, DEST, {"version": "1"})]
        self.assertEqual(build(final, DEST)["items"], [])


if __name__ == "__main__":
    unittest.main()
