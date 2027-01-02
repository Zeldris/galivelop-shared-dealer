import itertools
import random
import unittest

from gvsd import core

ORIGIN = "zeldris/grun"
DEST = "zeldris/gart"
OTHER = "zeldris/otro"
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_counter = itertools.count(1)


def ulid():
    n = next(_counter)
    return "01ARZ3NDEKTSV4RRFFQ6" + "".join(ALPHABET[(n >> s) & 31] for s in (25, 20, 15, 10, 5, 0))


MSG = "01ARZ3NDEKTSV4RRFFQ69G5FAV"


def at(n):
    return "2026-12-05T10:00:%02d.000Z" % n


def ev(name, n, repo, data=None, actor="agent", message=MSG, id=None):
    return {"kind": "gvsd.event/1", "id": id or ulid(), "message": message, "event": name, "at": at(n), "repo": repo,
            "actor": {"kind": actor, "via": "test"}, "data": data or {}}


REQ = {"channel": "request", "to": DEST, "title": "t", "request_type": "contrato"}


def created(n=0, **extra):
    return ev("created", n, ORIGIN, dict(REQ, **extra))


def one(events, versions=None, message=MSG):
    return core.compute(events, versions).messages[message]


def codes(result):
    return [i.code for i in result.ignored]


class RequestTable(unittest.TestCase):
    def status(self, *events):
        r = core.compute([created()] + list(events))
        return r.messages[MSG].status, codes(r)

    def test_created(self):
        m = one([created(body="b")])
        self.assertEqual((m.status, m.origin, m.to, m.title, m.request_type, m.channel),
                         ("open", ORIGIN, DEST, "t", "contrato", "request"))
        self.assertEqual((m.created, m.updated), (at(0), at(0)))

    def test_ack(self):
        self.assertEqual(self.status(ev("ack", 1, DEST)), ("seen", []))
        self.assertEqual(self.status(ev("ack", 1, ORIGIN)), ("open", [core.WRONG_REPO]))

    def test_accept(self):
        ack = ev("ack", 1, DEST)
        self.assertEqual(self.status(ack, ev("accept", 2, DEST, actor="person")), ("accepted", []))
        self.assertEqual(self.status(ack, ev("accept", 2, ORIGIN, actor="person")), ("seen", [core.WRONG_REPO]))
        self.assertEqual(self.status(ack, ev("accept", 2, DEST, actor="agent")), ("seen", [core.NOT_PERSON]))
        self.assertEqual(self.status(ev("accept", 2, DEST, actor="person")), ("open", [core.INVALID_TRANSITION]))

    def test_reject(self):
        ack = ev("ack", 1, DEST)
        self.assertEqual(self.status(ack, ev("reject", 2, DEST, {"reason": "no"}, actor="person")), ("rejected", []))
        self.assertEqual(self.status(ack, ev("reject", 2, ORIGIN, actor="person")), ("seen", [core.WRONG_REPO]))
        self.assertEqual(self.status(ack, ev("reject", 2, DEST, actor="agent")), ("seen", [core.NOT_PERSON]))
        self.assertEqual(self.status(ev("reject", 2, DEST, actor="person")), ("open", [core.INVALID_TRANSITION]))

    def accepted(self):
        return [ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person")]

    def test_deliver(self):
        d = {"delivery": {"commit": "abc1234"}}
        r = core.compute([created()] + self.accepted() + [ev("deliver", 3, DEST, d)])
        self.assertEqual((r.messages[MSG].status, r.messages[MSG].delivery, r.ignored), ("delivered", d["delivery"], []))
        self.assertEqual(self.status(*self.accepted(), ev("deliver", 3, ORIGIN, d)), ("accepted", [core.WRONG_REPO]))
        self.assertEqual(self.status(ev("deliver", 3, DEST, d)), ("open", [core.INVALID_TRANSITION]))

    def delivered(self):
        return self.accepted() + [ev("deliver", 3, DEST, {"delivery": {"version": "0.4"}})]

    def test_close(self):
        self.assertEqual(self.status(*self.delivered(), ev("close", 4, ORIGIN)), ("closed", []))
        self.assertEqual(self.status(*self.delivered(), ev("close", 4, DEST)), ("delivered", [core.WRONG_REPO]))
        self.assertEqual(self.status(ev("close", 4, ORIGIN)), ("open", [core.INVALID_TRANSITION]))

    def test_withdraw_from_every_non_final_state(self):
        steps = [[], [ev("ack", 1, DEST)], self.accepted(), self.delivered()]
        for pre in steps:
            self.assertEqual(self.status(*pre, ev("withdraw", 9, ORIGIN)), ("withdrawn", []), pre)
            self.assertEqual(self.status(*pre, ev("withdraw", 9, DEST)), (self.status(*pre)[0], [core.WRONG_REPO]))

    def test_reply(self):
        r = core.compute([created(), ev("reply", 1, DEST, {"text": "hola"}), ev("reply", 2, ORIGIN, {"text": "vale"}),
                          ev("reply", 3, OTHER, {"text": "intruso"})])
        m = r.messages[MSG]
        self.assertEqual([(x.repo, x.at, x.text) for x in m.replies], [(DEST, at(1), "hola"), (ORIGIN, at(2), "vale")])
        self.assertEqual((m.status, m.updated, codes(r)), ("open", at(2), [core.WRONG_REPO]))

    def test_wait_event(self):
        w = {"wait": {"repo": DEST, "version": "0.4"}}
        self.assertEqual(one([created(), ev("wait", 1, ORIGIN, w)]).wait, w["wait"])
        r = core.compute([created(), ev("ack", 1, DEST), ev("wait", 2, ORIGIN, w)])  # desde `seen` vale (ESP-1)
        self.assertEqual((codes(r), r.messages[MSG].effective_status), ([], "waiting"))
        self.assertEqual(one([created(), ev("wait", 2, DEST, w)]).wait, w["wait"])  # la pone también el Destino
        r = core.compute([created(), ev("wait", 2, OTHER, w)])
        self.assertEqual(codes(r), [core.WRONG_REPO])


class Ignored(unittest.TestCase):
    def test_invalid_schema(self):
        bad = ev("created", 0, ORIGIN, {"channel": "request"})
        r = core.compute([bad])
        self.assertEqual((codes(r), r.ignored[0].event, r.messages), ([core.INVALID], bad["id"], {}))

    def test_impossible_date(self):
        bad = created()
        bad["at"] = "2026-13-45T99:99:99.123Z"
        r = core.compute([bad, ev("ack", 1, DEST)])
        self.assertEqual(codes(r), [core.INVALID, core.NO_CREATED])
        self.assertIn("date", r.ignored[0].text)

    def test_ulid_over_48_bits(self):
        r = core.compute([ev("created", 0, ORIGIN, REQ, message="Z" * 26), ev("ack", 1, DEST, id="Z" * 26)])
        self.assertEqual((codes(r), r.messages), ([core.INVALID, core.INVALID], {}))

    def test_not_a_document(self):
        r = core.compute(["x", None])
        self.assertEqual(codes(r), [core.INVALID, core.INVALID])

    def test_no_created(self):
        r = core.compute([ev("ack", 1, DEST)])
        self.assertEqual((codes(r), r.ignored[0].message), ([core.NO_CREATED], MSG))

    def test_repeated_created(self):
        r = core.compute([created(), ev("created", 1, ORIGIN, dict(REQ, title="otro"))])
        self.assertEqual((codes(r), r.messages[MSG].title), ([core.REPEATED_CREATED], "t"))

    def test_after_final(self):
        r = core.compute([created(), ev("withdraw", 1, ORIGIN), ev("reply", 2, DEST, {"text": "x"}),
                          ev("ack", 3, DEST)])
        self.assertEqual(codes(r), [core.AFTER_FINAL, core.AFTER_FINAL])
        self.assertEqual(r.messages[MSG].updated, at(1))

    def test_channel_not_allowed(self):
        notice = {"channel": "notice", "to": DEST, "title": "n"}
        r = core.compute([ev("created", 0, ORIGIN, notice), ev("accept", 1, DEST, actor="person"),
                          ev("reply", 2, DEST, {"text": "x"})])
        self.assertEqual(codes(r), [core.CHANNEL_NOT_ALLOWED] * 2)

    def test_texts_present(self):
        r = core.compute([ev("ack", 1, DEST)])
        self.assertTrue(r.ignored[0].text)


class Notice(unittest.TestCase):
    N = {"channel": "notice", "to": DEST, "title": "n"}

    def test_ack(self):
        r = core.compute([ev("created", 0, ORIGIN, self.N), ev("ack", 1, DEST)])
        self.assertEqual((r.messages[MSG].status, r.messages[MSG].is_final, r.ignored, r.messages[MSG].request_type),
                         ("seen", True, [], None))

    def test_withdraw(self):
        r = core.compute([ev("created", 0, ORIGIN, self.N), ev("withdraw", 1, ORIGIN)])
        self.assertEqual(r.messages[MSG].status, "withdrawn")

    def test_wrong_repo_and_final(self):
        r = core.compute([ev("created", 0, ORIGIN, self.N), ev("ack", 1, ORIGIN), ev("withdraw", 2, DEST),
                          ev("ack", 3, DEST), ev("withdraw", 4, ORIGIN)])
        self.assertEqual(codes(r), [core.WRONG_REPO, core.WRONG_REPO, core.AFTER_FINAL])
        self.assertEqual(r.messages[MSG].status, "seen")


class Announcement(unittest.TestCase):
    A = {"channel": "announcement", "title": "a", "version": "0.4"}

    def test_cycle(self):
        r = core.compute([ev("created", 0, DEST, self.A), ev("ack", 1, ORIGIN), ev("withdraw", 2, DEST)])
        m = r.messages[MSG]
        self.assertEqual((m.status, m.effective_status, m.to, m.version, m.origin), ("published", "published", None, "0.4", DEST))
        self.assertEqual(codes(r), [core.CHANNEL_NOT_ALLOWED] * 2)
        self.assertEqual(r.published, {DEST: ["0.4"]})


class Waits(unittest.TestCase):
    W = {"repo": DEST, "version": "0.4"}

    def ann(self, n, version, repo=DEST):
        return ev("created", n, repo, {"channel": "announcement", "title": "a", "version": version}, message=ulid())

    def test_lifecycle_announcement(self):
        events = [created(wait=self.W), ev("ack", 1, DEST), self.ann(2, "0.3"), ev("ack", 3, DEST), self.ann(4, "0.4.1"),
                  ev("ack", 5, DEST)]
        m = one(events[:1])
        self.assertEqual((m.status, m.effective_status), ("open", "waiting"))
        r = core.compute(events)
        self.assertEqual(codes(r), [core.WAITING, core.WAITING])
        self.assertEqual((r.messages[MSG].status, r.messages[MSG].effective_status), ("seen", "seen"))
        m = one(events[:4])
        self.assertEqual(m.effective_status, "waiting")
        m = one(events[:3] + [events[4]])
        self.assertEqual((m.status, m.effective_status), ("open", "open"))

    def test_met_by_versions(self):
        m = one([created(wait=self.W)], {DEST: ["0.10"]})
        self.assertEqual(m.effective_status, "open")
        r = core.compute([created(wait=self.W), ev("ack", 1, DEST)], {DEST: iter(["0.4.0"])})
        self.assertEqual((codes(r), r.messages[MSG].status), ([], "seen"))
        m = one([created(wait=self.W)], {DEST: ["0.3.9"], OTHER: ["9"]})
        self.assertEqual(m.effective_status, "waiting")

    def test_wait_event_changes_it(self):
        later = {"repo": DEST, "version": "1.0"}
        evs = [created(wait=self.W), ev("wait", 1, ORIGIN, {"wait": later})]
        self.assertEqual(one(evs, {DEST: ["0.5"]}).effective_status, "waiting")
        self.assertEqual(one(evs, {DEST: ["1"]}).effective_status, "open")
        evs = [created(wait=later), ev("wait", 1, ORIGIN, {"wait": self.W})]
        self.assertEqual(one(evs, {DEST: ["0.5"]}).effective_status, "open")

    def test_announcement_of_another_repo_does_not_count(self):
        m = one([created(wait=self.W), self.ann(1, "5.0", OTHER)])
        self.assertEqual(m.effective_status, "waiting")

    def test_no_wait(self):
        self.assertEqual(one([created()]).effective_status, "open")


TARGET, THIRD = "01ARZ3NDEKTSV4RRFFQ69G5FT1", "01ARZ3NDEKTSV4RRFFQ69G5FT2"


def on(ident):
    return {"wait": {"message": ident}}


def req(n=0, message=TARGET):
    return ev("created", n, ORIGIN, REQ, message=message)


def to(state, message=TARGET, n=1):
    """Los eventos que llevan una Petición recién creada a `state`, desde el segundo `n`."""
    steps = [("ack", DEST, {}, "agent"), ("accept", DEST, {}, "person"),
             ("deliver", DEST, {"delivery": {"file": "a"}}, "agent"), ("close", ORIGIN, {}, "agent")]
    count = {"open": 0, "seen": 1, "accepted": 2, "delivered": 3, "closed": 4}[state]
    return [ev(name, n + i, repo, data, actor, message=message)
            for i, (name, repo, data, actor) in enumerate(steps[:count])]


class MessageWaits(unittest.TestCase):
    def waiting(self, state="open", *after):
        """Una Petición en `state` que se pone (segundo 10) a esperar a TARGET, más `after`."""
        return [created(), req(), *to(state, MSG), ev("wait", 10, ORIGIN, on(TARGET)), *after]

    def result(self, events):
        r = core.compute(events)
        self.assertEqual(codes(r), [])
        return r.messages[MSG]

    def state(self, m):
        return (m.effective_status, m.status, m.wait_met, m.wait_fell, m.unblocked)

    def test_from_each_state_and_back_to_it(self):
        for state in ("open", "seen", "accepted"):
            m = self.result(self.waiting(state))
            self.assertEqual(self.state(m), ("waiting", state, False, None, None), state)
            m = self.result(self.waiting(state, *to("delivered", n=20)))
            self.assertEqual(self.state(m), (state, state, True, None, (at(22), DEST)), state)

    def test_closed_keeps_the_instant_of_the_delivery(self):
        m = self.result(self.waiting("open", *to("closed", n=20)))
        self.assertEqual(self.state(m), ("open", "open", True, None, (at(22), DEST)))

    def test_returned_and_delivered_again(self):
        back = ev("return", 30, ORIGIN, {"reason": "no"}, message=TARGET)
        events = self.waiting("seen", *to("delivered", n=20), back)
        self.assertEqual(self.state(self.result(events)), ("waiting", "seen", False, None, None))
        events.append(ev("deliver", 31, DEST, {"delivery": {"file": "b"}}, message=TARGET))
        self.assertEqual(self.state(self.result(events)), ("seen", "seen", True, None, (at(31), DEST)))

    def test_falls_when_rejected_or_withdrawn(self):
        rejected = [*to("seen", n=20), ev("reject", 30, DEST, actor="person", message=TARGET)]
        m = self.result(self.waiting("accepted", *rejected))
        self.assertEqual(self.state(m), ("accepted", "accepted", False, "rejected", (at(30), DEST)))
        gone = ev("withdraw", 30, ORIGIN, message=TARGET)
        m = self.result(self.waiting("open", gone))
        self.assertEqual(self.state(m), ("open", "open", False, "withdrawn", (at(30), ORIGIN)))
        # Entregada (cumplida) y luego retirada: cae, con el instante de la retirada.
        m = self.result(self.waiting("open", *to("delivered", n=20), gone))
        self.assertEqual(self.state(m), ("open", "open", False, "withdrawn", (at(30), ORIGIN)))
        self.assertEqual(self.result(self.waiting("open", gone, ev("ack", 31, DEST))).status, "seen")

    def check_channel(self, opening, channel_events, who, met_status):
        events = [created(), opening, ev("wait", 10, DEST, on(TARGET))]
        self.assertEqual(self.result(events).effective_status, "waiting")
        m = self.result(events + channel_events)
        self.assertEqual(self.state(m), ("open", "open", True, None, (at(who[0]), who[1])), met_status)

    def test_notice(self):
        notice = ev("created", 0, ORIGIN, {"channel": "notice", "to": DEST, "title": "n"}, message=TARGET)
        self.check_channel(notice, [ev("ack", 20, DEST, message=TARGET)], (20, DEST), "seen")
        m = self.result([created(), notice, ev("wait", 10, DEST, on(TARGET)),
                         ev("withdraw", 20, ORIGIN, message=TARGET)])
        self.assertEqual(m.wait_fell, "withdrawn")

    def test_change(self):
        opening = dict(compatible(), message=TARGET)
        published = publish(20)
        published["message"] = TARGET
        self.check_channel(opening, [published], (20, OWNER), "published")
        adapted = [adapt(21, USER_A), adapt(22, USER_B)]
        for event in adapted:
            event["message"] = TARGET
        self.check_channel(opening, [published, *adapted], (20, OWNER), "closed")

    def test_proposal(self):
        opening = ev("created", 0, ORIGIN, PROP, message=TARGET)
        steps = [ev("ack", 20, FLOW, message=TARGET), ev("accept", 21, FLOW, actor="person", message=TARGET)]
        self.assertTrue(self.result([created(), opening, ev("wait", 10, DEST, on(TARGET)), *steps]).waiting)
        self.check_channel(opening, [*steps, ev("apply", 22, FLOW, {"version": "1"}, message=TARGET)], (22, FLOW),
                           "applied")

    def test_target_already_met(self):
        m = self.result([created(), req(), *to("delivered"), ev("wait", 10, ORIGIN, on(TARGET))])
        self.assertEqual(self.state(m), ("open", "open", True, None, (at(3), DEST)))

    def test_replaced_while_waiting(self):
        version = {"wait": {"repo": DEST, "version": "9"}}
        m = self.result(self.waiting("seen", ev("wait", 11, DEST, version), *to("delivered", n=20)))
        self.assertEqual((m.effective_status, m.wait), ("waiting", version["wait"]))
        m = self.result(self.waiting("seen", ev("wait", 11, DEST, version), ev("wait", 12, ORIGIN, on(TARGET)),
                                     *to("delivered", n=20)))
        self.assertEqual((m.effective_status, m.wait), ("seen", {"message": TARGET}))

    def test_removed_from_each_state(self):
        remove = ev("wait", 20, DEST, {"wait": None})
        version = {"wait": {"repo": DEST, "version": "9"}}
        for state in ("open", "seen", "accepted"):
            for put in (on(TARGET), version):
                events = [created(), req(), *to(state, MSG), ev("wait", 10, ORIGIN, put), remove]
                m = self.result(events)
                self.assertEqual((m.wait, m.waiting, self.state(m), m.updated),
                                 (None, False, (state, state, False, None, None), at(20)), (state, put))
        m = self.result([created(wait=version["wait"]), ev("wait", 20, ORIGIN, {"wait": None})])
        self.assertEqual(m.effective_status, "open")

    def test_nothing_to_remove_third_repo_and_created(self):
        remove = {"wait": None}
        self.bad([created(), ev("wait", 10, ORIGIN, remove)], "ninguna Espera")
        self.bad(self.waiting("open", ev("wait", 20, ORIGIN, remove), ev("wait", 21, ORIGIN, remove)), "ninguna Espera")
        r = core.compute(self.waiting("open", ev("wait", 20, OTHER, remove)))
        self.assertEqual((codes(r), r.messages[MSG].waiting), ([core.WRONG_REPO], True))
        self.assertEqual(codes(core.compute([created(wait=None)])), [core.INVALID])

    def test_removed_wait_leaves_no_link_for_the_cycle(self):
        reverse = ev("wait", 30, ORIGIN, on(MSG), message=TARGET)
        self.bad(self.waiting("open", reverse), "ciclo")
        events = self.waiting("open", ev("wait", 20, DEST, {"wait": None}), reverse)
        self.assertFalse(self.result(events).waiting)
        self.assertTrue(core.compute(events).messages[TARGET].waiting)

    def test_blocked_events_in_each_state(self):
        for state, blocked in (("open", "ack"), ("seen", "accept"), ("accepted", "deliver")):
            data = {"delivery": {"file": "a"}} if blocked == "deliver" else {}
            m_events = self.waiting(state, ev(blocked, 20, DEST, data, actor="person"))
            r = core.compute(m_events)
            self.assertEqual((codes(r), r.messages[MSG].status), ([core.WAITING], state), state)
        # Lo que no valdría desde el estado guardado sigue siendo de transición.
        for state, name in (("open", "accept"), ("open", "deliver"), ("seen", "ack"), ("accepted", "accept")):
            data = {"delivery": {"file": "a"}} if name == "deliver" else {}
            r = core.compute(self.waiting(state, ev(name, 20, DEST, data, actor="person")))
            self.assertEqual(codes(r), [core.INVALID_TRANSITION], (state, name))

    def test_other_events_apply_while_waiting(self):
        reply = ev("reply", 20, DEST, {"text": "x"})
        deadline = ev("deadline", 21, ORIGIN, {"deadline": "2027-01-01"})
        m = self.result(self.waiting("seen", reply, deadline))
        self.assertEqual((m.effective_status, len(m.replies), m.deadline), ("waiting", 1, "2027-01-01"))
        m = self.result(self.waiting("seen", ev("reject", 20, DEST, actor="person")))
        self.assertEqual((m.effective_status, m.waiting), ("rejected", False))
        self.assertEqual(self.result(self.waiting("open", ev("withdraw", 20, ORIGIN))).effective_status, "withdrawn")

    def test_wrong_repo_and_wrong_state(self):
        r = core.compute([created(), req(), ev("wait", 10, OTHER, on(TARGET))])
        self.assertEqual(codes(r), [core.WRONG_REPO])
        r = core.compute([created(), req(), *to("delivered", MSG), ev("wait", 10, ORIGIN, on(TARGET))])
        self.assertEqual(codes(r), [core.INVALID_TRANSITION])

    def bad(self, events, reason):
        r = core.compute(events)
        self.assertEqual(codes(r), [core.BAD_CONTENT])
        self.assertIn(reason, r.ignored[0].text)
        return r

    def test_missing_announcement_and_fallen_targets(self):
        r = self.bad([created(), ev("wait", 10, ORIGIN, on(TARGET))], "no existe")
        self.assertIsNone(r.messages[MSG].wait)
        self.bad([created(), ev("wait", 10, ORIGIN, on(TARGET)), req(11)], "no existe")  # creada después
        news = ev("created", 0, ORIGIN, {"channel": "announcement", "title": "a", "version": "1"}, message=TARGET)
        self.bad([created(), news, ev("wait", 10, ORIGIN, on(TARGET))], "Anuncio")
        self.bad([created(), req(), ev("withdraw", 1, ORIGIN, message=TARGET), ev("wait", 10, ORIGIN, on(TARGET))],
                 "withdrawn")
        rejected = [*to("seen"), ev("reject", 2, DEST, actor="person", message=TARGET)]
        self.bad([created(), req(), *rejected, ev("wait", 10, ORIGIN, on(TARGET))], "rejected")

    def test_cycles(self):
        self.bad([created(), ev("wait", 10, ORIGIN, on(MSG))], "ciclo")
        base = [created(), req(), req(0, THIRD)]
        two = [ev("wait", 10, ORIGIN, on(TARGET)), ev("wait", 11, ORIGIN, on(MSG), message=TARGET)]
        self.bad(base + two, "ciclo")
        three = [ev("wait", 10, ORIGIN, on(TARGET)), ev("wait", 11, ORIGIN, on(THIRD), message=TARGET),
                 ev("wait", 12, ORIGIN, on(MSG), message=THIRD)]
        self.bad(base + three, "ciclo")

    def test_cycle_through_a_met_wait(self):
        # MSG entregada, THIRD la espera (cumplida) y se entrega, TARGET espera a THIRD (cumplida). Tras la Devolución de
        # MSG, esperar a TARGET cerraría el ciclo por dos Esperas cumplidas.
        events = [created(), req(), req(0, THIRD), *to("delivered", MSG),
                  ev("wait", 10, ORIGIN, on(MSG), message=THIRD), *to("delivered", THIRD, n=11),
                  ev("wait", 20, ORIGIN, on(THIRD), message=TARGET), ev("return", 30, ORIGIN, {"reason": "x"})]
        self.assertEqual(self.result(events).status, "accepted")
        self.bad(events + [ev("wait", 31, ORIGIN, on(TARGET))], "ciclo")

    def test_chain_through_a_final_message_is_no_cycle(self):
        events = [created(), req(), req(0, THIRD), ev("wait", 5, ORIGIN, on(MSG), message=THIRD),
                  ev("wait", 6, ORIGIN, on(THIRD), message=TARGET), ev("withdraw", 7, ORIGIN, message=THIRD),
                  ev("wait", 8, ORIGIN, on(TARGET))]
        self.assertTrue(self.result(events).waiting)

    def test_input_order_does_not_matter(self):
        back = ev("return", 30, ORIGIN, {"reason": "no"}, message=TARGET)
        again = ev("deliver", 31, DEST, {"delivery": {"file": "b"}}, message=TARGET)
        events = self.waiting("seen", *to("delivered", n=20), back, again, ev("wait", 40, ORIGIN, on(MSG), message=TARGET))
        expected = core.compute(events)
        rng = random.Random(7)
        for _ in range(20):
            shuffled = events[:]
            rng.shuffle(shuffled)
            r = core.compute(shuffled)
            self.assertEqual((r.messages, r.ignored), (expected.messages, expected.ignored))
        self.assertEqual(expected.messages[MSG].unblocked, (at(31), DEST))


class VersionWaitStates(unittest.TestCase):
    W = {"wait": {"repo": DEST, "version": "9"}}

    def test_from_seen_and_accepted(self):
        news = ev("created", 30, DEST, {"channel": "announcement", "title": "a", "version": "9"}, message=ulid())
        for state in ("seen", "accepted"):
            events = [created(), *to(state, MSG), ev("wait", 10, DEST, self.W)]
            m = one(events)
            self.assertEqual((m.status, m.effective_status, m.unblocked), (state, "waiting", None), state)
            m = one(events + [news])
            self.assertEqual((m.effective_status, m.wait_met, m.unblocked), (state, True, (at(30), DEST)), state)
            m = one(events, {DEST: ["9"]})
            self.assertEqual((m.effective_status, m.unblocked), (state, None), state)

    def test_an_announcement_after_the_tag_does_not_unblock_again(self):
        news = ev("created", 30, DEST, {"channel": "announcement", "title": "a", "version": "9"}, message=ulid())
        events = [created(wait=self.W["wait"]), *to("accepted", MSG), news]
        m = one(events, {DEST: ["9"]})
        self.assertEqual((m.effective_status, m.unblocked), ("accepted", None))
        # Otra Espera puesta después sí cuenta desde el Anuncio que la cumple
        m = one(events + [ev("wait", 20, DEST, self.W)], {DEST: ["9"]})
        self.assertEqual((m.effective_status, m.unblocked), ("accepted", (at(30), DEST)))


class Versions(unittest.TestCase):
    def test_compare(self):
        k = core.version_key
        self.assertEqual(k("0.4"), k("0.4.0"))
        self.assertLess(k("0.4"), k("0.4.1"))
        self.assertLess(k("0.4.1"), k("0.10"))
        self.assertLess(k("0.9"), k("0.10"))
        self.assertTrue(core.version_at_least("0.4.0", "0.4"))
        self.assertTrue(core.version_at_least("1", "0.10"))
        self.assertFalse(core.version_at_least("0.3.9", "0.4"))


class MalformedVersions(unittest.TestCase):
    W = {"repo": DEST, "version": "0.4"}

    def status(self, versions):
        return one([created(wait=self.W)], versions).effective_status

    def test_repo_keys_ignore_case(self):
        self.assertEqual(self.status({DEST.upper(): ["0.4"]}), "open")

    def test_v_prefix_counts(self):
        self.assertEqual(self.status({DEST: ["v0.4"]}), "open")

    def test_not_numeric_do_not_count_nor_raise(self):
        for bad in ("0.4-rc1", "", "٣.1", "٩", "beta", "vv0.5", "v", "0..4", None, 5):
            self.assertEqual(self.status({DEST: [bad]}), "waiting", bad)
        self.assertEqual(self.status({DEST: ["0.4-rc1", "0.5"]}), "open")

    def test_contract_of_versions(self):
        self.assertEqual(self.status({DEST: "0.5"}), "open")  # un str suelto es una versión
        self.assertEqual(self.status({DEST: "beta"}), "waiting")
        self.assertEqual(self.status({DEST: None}), "waiting")
        self.assertEqual(self.status({DEST: 7, 3: ["9"]}), "waiting")
        self.assertEqual(self.status(["0.5"]), "waiting")
        self.assertEqual(self.status("0.5"), "waiting")

    def test_announcement_with_v(self):
        ann = ev("created", 1, DEST, {"channel": "announcement", "title": "a", "version": "0.5"}, message=ulid())
        self.assertEqual(one([created(wait=self.W), ann]).effective_status, "open")


class DuplicateIds(unittest.TestCase):
    def test_second_read_ignored(self):
        first = ev("ack", 1, DEST, id="01ARZ3NDEKTSV4RRFFQ69G5FC0")
        second = ev("withdraw", 0, ORIGIN, id="01ARZ3NDEKTSV4RRFFQ69G5FC0")
        r = core.compute([created(), first, second])
        self.assertEqual((r.messages[MSG].status, codes(r)), ("seen", [core.DUPLICATE_ID]))
        r = core.compute([created(), second, first])
        self.assertEqual((r.messages[MSG].status, codes(r)), ("withdrawn", [core.DUPLICATE_ID]))

    def test_invalid_goes_first(self):
        bad = ev("created", 0, ORIGIN, {"channel": "request"}, id="01ARZ3NDEKTSV4RRFFQ69G5FC1")
        good = created()
        good["id"] = bad["id"]
        r = core.compute([bad, good])
        self.assertEqual((codes(r), MSG in r.messages), ([core.INVALID], True))


class CheckOrder(unittest.TestCase):
    def test_ack_from_seen_or_accepted(self):
        for pre in ([ev("ack", 1, DEST)], [ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person")]):
            r = core.compute([created()] + pre + [ev("ack", 5, DEST)])
            self.assertEqual(codes(r), [core.INVALID_TRANSITION])

    def test_agent_accept_by_origin_is_wrong_repo(self):
        r = core.compute([created(), ev("ack", 1, DEST), ev("accept", 2, ORIGIN, actor="agent")])
        self.assertEqual(codes(r), [core.WRONG_REPO])

    def test_origin_ack_while_waiting_is_wrong_repo(self):
        w = {"repo": DEST, "version": "9"}
        r = core.compute([created(wait=w), ev("ack", 1, ORIGIN)])
        self.assertEqual(codes(r), [core.WRONG_REPO])


class Contradictions(unittest.TestCase):
    def base(self):
        return [created(), ev("ack", 1, DEST)]

    def test_two_accepts(self):
        a1, a2 = ev("accept", 2, DEST, actor="person"), ev("accept", 3, DEST, actor="person")
        r = core.compute(self.base() + [a1, a2])
        self.assertEqual((r.messages[MSG].status, r.messages[MSG].updated), ("accepted", at(2)))
        self.assertEqual([(i.event, i.code) for i in r.ignored], [(a2["id"], core.INVALID_TRANSITION)])

    def test_accept_then_reject(self):
        r = core.compute(self.base() + [ev("accept", 2, DEST, actor="person"), ev("reject", 3, DEST, actor="person")])
        self.assertEqual((r.messages[MSG].status, codes(r)), ("accepted", [core.INVALID_TRANSITION]))

    def test_reject_then_accept(self):
        r = core.compute(self.base() + [ev("reject", 2, DEST, actor="person"), ev("accept", 3, DEST, actor="person")])
        self.assertEqual((r.messages[MSG].status, codes(r)), ("rejected", [core.AFTER_FINAL]))

    def test_same_instant_broken_by_id(self):
        acc = ev("accept", 2, DEST, actor="person", id="01ARZ3NDEKTSV4RRFFQ69G5FB1")
        rej = ev("reject", 2, DEST, actor="person", id="01ARZ3NDEKTSV4RRFFQ69G5FB0")
        r = core.compute(self.base() + [acc, rej])
        self.assertEqual((r.messages[MSG].status, [i.event for i in r.ignored]), ("rejected", [acc["id"]]))
        r = core.compute(self.base() + [rej, acc])
        self.assertEqual(r.messages[MSG].status, "rejected")

    def test_shuffled_input(self):
        events = self.base() + [ev("accept", 2, DEST, actor="person"), ev("reject", 3, DEST, actor="person"),
                                ev("reply", 4, ORIGIN, {"text": "x"}), ev("deliver", 5, DEST, {"delivery": {"file": "a"}}),
                                ev("ack", 0, ORIGIN), ev("close", 6, ORIGIN)]
        expected = core.compute(events)
        rng = random.Random(7)
        for _ in range(20):
            shuffled = events[:]
            rng.shuffle(shuffled)
            r = core.compute(shuffled)
            self.assertEqual(r.messages, expected.messages)
            self.assertEqual(r.ignored, expected.ignored)
        self.assertEqual(expected.messages[MSG].status, "closed")

    def test_several_messages(self):
        other = "01ARZ3NDEKTSV4RRFFQ69G5FAX"
        r = core.compute([created(), ev("created", 1, ORIGIN, dict(REQ, title="b"), message=other),
                          ev("ack", 2, DEST, message=other)])
        self.assertEqual((r.messages[MSG].status, r.messages[other].status), ("open", "seen"))


PIECES = [{"key": "73", "description": "icono"}, {"key": "74", "description": "fondo", "format": "png"}]
SHA = "a" * 64
COMMIT, AGAIN = "abc1234" + "0" * 33, "def5678" + "0" * 33  # con archivos, el sha va entero


def file_(path, piece=None, candidate=None):
    doc = {"path": path, "size": 3, "sha256": SHA}
    if piece is not None:
        doc["piece"] = piece
    if candidate is not None:
        doc["candidate"] = candidate
    return doc


def activo(files=None, delivery=None):
    """Una Petición `activo` con Piezas, aceptada, y su `deliver` (con `files` si se dan)."""
    data = {"delivery": delivery or {"commit": COMMIT}}
    if files is not None:
        data["files"] = files
    return [created(request_type="activo", pieces=PIECES), ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person"),
            ev("deliver", 3, DEST, data)]


class Assets(unittest.TestCase):
    def test_old_events_compute_the_same(self):
        m = one([created()] + [ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person"),
                               ev("deliver", 3, DEST, {"delivery": {"file": "a"}})])
        self.assertEqual((m.pieces, m.files, m.returns, m.status), ([], [], [], "delivered"))

    def test_pieces_and_files(self):
        m = one(activo([file_("a/73.svg", "73"), file_("a/74.png", "74", True), file_("a/74b.png", "74", False),
                        file_("a/otro.txt")]))
        self.assertEqual(([p["key"] for p in m.pieces], len(m.files), m.status), (["73", "74"], 4, "delivered"))
        self.assertEqual(m.files[1]["candidate"], True)

    def test_deliver_without_files_leaves_them_empty(self):
        m = one(activo())
        self.assertEqual((m.files, m.status), ([], "delivered"))

    def test_return_cycle(self):
        r = core.compute(activo([file_("a")]) + [ev("return", 4, ORIGIN, {"reason": "no vale"}, actor="person")])
        m = r.messages[MSG]
        self.assertEqual((m.status, m.delivery, m.files, r.ignored), ("accepted", None, [], []))
        self.assertEqual(m.returns, [core.Return(ORIGIN, "person", at(4), "no vale")])
        self.assertEqual(m.last_by, ORIGIN)
        # un deliver posterior vuelve a poner Entrega y archivos, y uno sin archivos los deja vacíos
        again = [ev("deliver", 5, DEST, {"delivery": {"commit": AGAIN}, "files": [file_("b")]})]
        m = one(activo([file_("a")]) + [ev("return", 4, ORIGIN, {"reason": "x"})] + again)
        self.assertEqual((m.status, m.delivery, [f["path"] for f in m.files]), ("delivered", {"commit": AGAIN}, ["b"]))
        again = [ev("deliver", 5, DEST, {"delivery": {"commit": "def5678"}})]
        m = one(activo([file_("a")]) + [ev("return", 4, ORIGIN, {"reason": "x"})] + again)
        self.assertEqual(m.files, [])
        closed = activo([file_("a")]) + [ev("return", 4, ORIGIN, {"reason": "x"}), again[0], ev("close", 6, ORIGIN)]
        m = one(closed)
        self.assertEqual((m.status, len(m.returns), [f["path"] for f in m.files]), ("closed", 1, []))

    def rejected(self, *events):
        r = core.compute(list(events))
        return r.messages[MSG], [(i.code, i.event) for i in r.ignored]

    def test_return_rules(self):
        ret = lambda n, repo=ORIGIN, **kw: ev("return", n, repo, {"reason": "r"}, **kw)
        base = [created(request_type="activo", pieces=PIECES), ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person")]
        for events, code in ((base + [ret(3)], core.INVALID_TRANSITION),  # antes de la Entrega
                             (activo([file_("a")]) + [ret(4, DEST)], core.WRONG_REPO),  # del Destino
                             ([created(request_type="activo")] + [ret(1)], core.INVALID_TRANSITION)):
            m, ignored = self.rejected(*events)
            self.assertEqual([c for c, _ in ignored], [code])
        # dos veces: la segunda ya no está entregada
        m, ignored = self.rejected(*activo([file_("a")]), ret(4), ret(5))
        self.assertEqual(([c for c, _ in ignored], m.status, len(m.returns)), ([core.INVALID_TRANSITION], "accepted", 1))
        # tras cerrar
        m, ignored = self.rejected(*activo([file_("a")]), ev("close", 4, ORIGIN), ret(5))
        self.assertEqual(([c for c, _ in ignored], m.status, m.returns), ([core.AFTER_FINAL], "closed", []))
        self.assertEqual([f["path"] for f in m.files], ["a"])
        # en un Aviso
        notice = ev("created", 0, ORIGIN, {"channel": "notice", "to": DEST, "title": "n"})
        m, ignored = self.rejected(notice, ret(1))
        self.assertEqual([c for c, _ in ignored], [core.CHANNEL_NOT_ALLOWED])
        # un agente puede devolver
        m, ignored = self.rejected(*activo(), ret(4, actor="agent"))
        self.assertEqual((m.status, ignored), ("accepted", []))

    def test_return_out_of_order(self):
        events = activo([file_("a")]) + [ev("return", 4, ORIGIN, {"reason": "r"}),
                                         ev("deliver", 5, DEST, {"delivery": {"commit": AGAIN}, "files": [file_("b")]})]
        reference = one(events)
        for _ in range(10):
            shuffled = random.sample(events, len(events))
            m = one(shuffled)
            self.assertEqual((m.status, m.files, m.returns, m.delivery), (reference.status, reference.files,
                                                                          reference.returns, reference.delivery))
        self.assertEqual(reference.status, "delivered")

    def test_bad_content_is_ignored_and_leaves_the_message_untouched(self):
        for files, text in (([file_("a"), file_("a")], "ruta"), ([file_("a", "99")], "99")):
            m, ignored = self.rejected(*activo(files))
            self.assertEqual([c for c, _ in ignored], [core.BAD_CONTENT], files)
            self.assertIn(text, core.compute(activo(files)).ignored[0].text)
            self.assertEqual((m.status, m.delivery, m.files, m.updated), ("accepted", None, [], at(2)))
        # una Petición sin Piezas tampoco tiene Piezas a las que apuntar
        events = [created(request_type="activo"), ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person"),
                  ev("deliver", 3, DEST, {"delivery": {"commit": COMMIT}, "files": [file_("a", "73")]})]
        self.assertEqual(self.rejected(*events)[1][0][0], core.BAD_CONTENT)

    def test_unsafe_file_paths_are_bad_content(self):
        for path in ("/etc/x", "../x", "a/../x", "./a.png", "a/./b", "a//b", "a/", "C:/x", "c:x", "a\\b", "."):
            m, ignored = self.rejected(*activo([file_(path)]))
            self.assertEqual([c for c, _ in ignored], [core.BAD_CONTENT], path)
            self.assertEqual((m.status, m.files), ("accepted", []), path)
            self.assertIn(repr(path), core.compute(activo([file_(path)])).ignored[0].text)
        for path in ("a.png", "a/b.png", "ab:c/d", ".hidden", "a..b", "x/.y"):
            self.assertEqual(self.rejected(*activo([file_(path)]))[0].status, "delivered", path)
        # `a.png` y `./a.png` ya no cuelan una ruta repetida: la segunda es mala
        self.assertEqual(self.rejected(*activo([file_("a.png"), file_("./a.png")]))[1][0][0], core.BAD_CONTENT)

    def test_piece_path_is_informative(self):
        pieces = [{"key": "a", "description": "x", "path": "/abs/../x\\y"}]
        m = one([created(request_type="activo", pieces=pieces)])
        self.assertEqual(m.pieces, pieces)

    def test_bad_content_after_a_return_keeps_the_state(self):
        events = activo([file_("a")]) + [ev("return", 4, ORIGIN, {"reason": "r"}),
                                         ev("deliver", 5, DEST, {"delivery": {"commit": AGAIN},
                                                                 "files": [file_("b"), file_("b")]})]
        m, ignored = self.rejected(*events)
        self.assertEqual(([c for c, _ in ignored], m.status, m.delivery, m.files, len(m.returns)),
                         ([core.BAD_CONTENT], "accepted", None, [], 1))

    def test_repeated_piece_key_ignores_created(self):
        pieces = [{"key": "a", "description": "x"}, {"key": "a", "description": "y"}]
        r = core.compute([created(request_type="activo", pieces=pieces), ev("ack", 1, DEST)])
        self.assertEqual((r.messages, [i.code for i in r.ignored]), ({}, [core.BAD_CONTENT, core.NO_CREATED]))
        self.assertIn("'a'", r.ignored[0].text)

    def test_files_need_the_whole_commit_id(self):
        r = core.compute(activo([file_("a")], {"commit": "abc1234"}))
        self.assertEqual([i.code for i in r.ignored], [core.INVALID])
        self.assertIn("/data/delivery/commit", r.ignored[0].text)
        self.assertEqual((r.messages[MSG].status, r.messages[MSG].files), ("accepted", []))
        self.assertEqual(one(activo(None, {"commit": "abc1234"})).status, "delivered")

    def test_invalid_shapes_are_invalid_events(self):
        deliver = lambda data: ev("deliver", 3, DEST, data)
        for event in (
            deliver({"delivery": {"version": "0.4"}, "files": [file_("a")]}),   # solo con commit
            deliver({"delivery": {"file": "a"}, "files": [file_("a")]}),
            deliver({"delivery": {"commit": COMMIT}, "files": []}),
            deliver({"delivery": {"commit": COMMIT}, "files": [file_("a", candidate=True)]}),  # candidate sin piece
            ev("return", 4, ORIGIN, {}),
            created(request_type="otro", pieces=PIECES),
            created(request_type="activo", pieces=[]),
        ):
            r = core.compute([event])
            self.assertEqual([i.code for i in r.ignored], [core.INVALID], event)



OWNER, USER_A, USER_B = "zeldris/grun", "zeldris/gworld", "zeldris/gvoice"
LATE = "zeldris/gimg"  # declara el Consumo después de crearse el mensaje


def change(n=0, current="grun.lock/1", next="grun.lock/2", breaking=True, repo=OWNER, **extra):
    data = {"channel": "change", "title": "t", "body": "b", "consumers": [USER_A, USER_B],
            "contract": {"current": current, "next": next, "breaking": breaking},
            "draft": {"commit": "abc1234", "schema": "schemas/grun.lock.2.json"}}
    return ev("created", n, repo, dict(data, **extra))


def compatible(**extra):
    return change(next="grun.lock/1", breaking=False, **extra)


def agree(n, repo, actor="person", **data):
    return ev("agree", n, repo, data, actor=actor)


def objection(n, repo, reason="rompe", actor="person"):
    return ev("object", n, repo, {"reason": reason}, actor=actor)


def answer(n, repo, actor="agent", by=OWNER):
    return ev("reply", n, by, {"text": "x", "objection": repo}, actor=actor)


def publish(n, actor="agent", repo=OWNER, **data):
    return ev("publish", n, repo, data or {"version": "0.5.0"}, actor=actor)


def adapt(n, repo, **data):
    return ev("adapt", n, repo, data or {"commit": "abc1234"})


class Change(unittest.TestCase):
    def run_events(self, *events):
        """`(mensaje, motivos ignorados)` de los eventos."""
        result = core.compute(events)
        return result.messages.get(MSG), codes(result)

    def ignored(self, code, text, *events):
        """El último evento dado se ignora, y solo él, con su motivo; devuelve el mensaje."""
        result = core.compute(events)
        self.assertEqual([(i.event, i.code) for i in result.ignored], [(events[-1]["id"], code)], result.ignored)
        self.assertIn(text, result.ignored[0].text)
        return result.messages.get(MSG)

    def responses(self, message):
        return [(c.repo, c.response, c.reason, c.answered) for c in message.consumers]


class ChangeCreated(Change):
    def test_state(self):
        m, ignored = self.run_events(change())
        self.assertEqual((m.status, m.channel, m.origin, m.to, m.is_final, ignored),
                         ("open", "change", OWNER, None, False, []))
        self.assertEqual(m.contract, {"current": "grun.lock/1", "next": "grun.lock/2", "breaking": True})
        self.assertEqual(m.draft, {"commit": "abc1234", "schema": "schemas/grun.lock.2.json"})
        self.assertEqual(self.responses(m), [(USER_A, "pending", None, False), (USER_B, "pending", None, False)])

    def test_next_rules(self):
        for current, following, breaking in (("grun.lock/1", "grun.lock/3", True), ("grun.lock/9", "grun.lock/10", True),
                                             ("grun.lock/0", "grun.lock/0", True), ("grun.lock/0", "grun.lock/1", True),
                                             ("grun.lock/1", "grun.lock/1", False), ("grun.lock/0", "grun.lock/0", False)):
            with self.subTest(current=current, next=following, breaking=breaking):
                self.assertEqual(self.run_events(change(0, current, following, breaking))[1], [])
        for current, following, breaking, text in (
                ("grun.lock/1", "grun.lock/1", True, "necesita una versión mayor"),
                ("grun.lock/2", "grun.lock/1", True, "versión menor"),
                ("grun.lock/10", "grun.lock/9", True, "versión menor"),
                ("grun.lock/1", "grun.other/2", True, "no es el mismo contrato"),
                ("grun.lock/1", "gart.lock/2", True, "no es el mismo contrato"),
                ("grun.lock/1", "grun.lock/2", False, "compatible no cambia de versión"),
                ("grun.lock/1", "grun.lock/0", False, "compatible no cambia de versión")):
            with self.subTest(current=current, next=following, breaking=breaking):
                self.assertIsNone(self.ignored(core.BAD_CONTENT, text, change(0, current, following, breaking)))

    def test_repeated_consumer_and_bad_draft_path(self):
        self.ignored(core.BAD_CONTENT, "está repetido", change(consumers=[USER_A, USER_B, USER_A]))
        self.ignored(core.BAD_CONTENT, "no es relativa", change(draft={"commit": "abc1234", "schema": "../x.json"}))

    def test_names_are_lower_case_as_in_every_channel(self):
        self.ignored(core.INVALID, "/data/consumers/0", change(consumers=["zeldris/GWorld"]))
        self.ignored(core.INVALID, "/data/objection", change(), answer(1, "zeldris/GWorld"))

    def test_the_owner_may_be_a_consumer_as_a_request_to_itself(self):
        m, ignored = self.run_events(change(consumers=[OWNER]), ev("ack", 1, OWNER), agree(2, OWNER), publish(3),
                                     adapt(4, OWNER))
        self.assertEqual((m.status, ignored), ("closed", []))


class ChangeResponses(Change):
    def test_ack_then_the_last_response_counts(self):
        events = [change(), ev("ack", 1, USER_A), agree(2, USER_A, reason="vale")]
        self.assertEqual(self.responses(self.run_events(*events)[0])[0], (USER_A, "agreed", "vale", False))
        events.append(objection(3, USER_A, "no"))
        m, ignored = self.run_events(*events)
        self.assertEqual((self.responses(m), ignored, m.status, m.updated, m.last_by),
                         ([(USER_A, "objected", "no", False), (USER_B, "pending", None, False)], [], "open", at(3), USER_A))
        m, ignored = self.run_events(*events, agree(4, USER_A))
        self.assertEqual((self.responses(m)[0], ignored), ((USER_A, "agreed", None, False), []))

    def test_order_is_by_instant_not_by_input(self):
        events = [change(), ev("ack", 1, USER_A), objection(2, USER_A), agree(3, USER_A)]
        self.assertEqual(self.run_events(*reversed(events))[0].consumers[0].response, "agreed")

    def test_needs_the_ack_first_and_only_once(self):
        self.ignored(core.INVALID_TRANSITION, "es pending", change(), agree(1, USER_A))
        self.ignored(core.INVALID_TRANSITION, "es pending", change(), objection(1, USER_A))
        self.ignored(core.INVALID_TRANSITION, "es seen", change(), ev("ack", 1, USER_A), ev("ack", 2, USER_A))

    def test_agent_cannot_agree_nor_object(self):
        for event in (agree(2, USER_A, actor="agent"), objection(2, USER_A, actor="agent")):
            m = self.ignored(core.NOT_PERSON, "solo lo da una persona", change(), ev("ack", 1, USER_A), event)
            self.assertEqual(m.consumers[0].response, "seen")

    def test_only_a_consumer(self):
        for repo in (OWNER, OTHER):
            for event in (ev("ack", 1, repo), agree(1, repo), objection(1, repo)):
                self.ignored(core.WRONG_REPO, "es de un Consumidor", change(), event)
            self.ignored(core.WRONG_REPO, "es de un Consumidor", change(), publish(1), adapt(2, repo))

    def test_not_in_a_compatible_change(self):
        for event in (ev("ack", 1, USER_A), agree(1, USER_A), objection(1, USER_A)):
            self.ignored(core.INVALID_TRANSITION, "un cambio compatible no pide respuesta", compatible(), event)

    def test_not_after_publishing(self):
        seen = [change(), ev("ack", 1, USER_A), publish(2)]
        for event in (ev("ack", 3, USER_B), agree(3, USER_A), objection(3, USER_A)):
            self.ignored(core.INVALID_TRANSITION, "desde published", *seen, event)

    def test_answer_and_object_again(self):
        events = [change(), ev("ack", 1, USER_A), objection(2, USER_A), answer(3, USER_A)]
        m, ignored = self.run_events(*events)
        self.assertEqual((m.consumers[0].answered, m.consumers[0].response, ignored), (True, "objected", []))
        self.assertEqual(m.replies, [core.Reply(OWNER, "agent", at(3), "x", USER_A)])
        events.append(objection(4, USER_A, "sigue"))
        self.assertEqual(self.responses(self.run_events(*events)[0])[0], (USER_A, "objected", "sigue", False))
        self.assertTrue(self.run_events(*events, answer(5, USER_A))[0].consumers[0].answered)

    def test_a_plain_reply_does_not_answer(self):
        m, ignored = self.run_events(change(), ev("ack", 1, USER_A), objection(2, USER_A),
                                     ev("reply", 3, OWNER, {"text": "x"}), ev("reply", 4, USER_B, {"text": "y"}))
        self.assertEqual((m.consumers[0].answered, len(m.replies), ignored), (False, 2, []))

    def test_reply_rejections(self):
        base = [change(), ev("ack", 1, USER_A), objection(2, USER_A)]
        m = self.ignored(core.WRONG_REPO, "solo el Dueño o un Consumidor", *base, ev("reply", 3, OTHER, {"text": "x"}))
        self.assertEqual(m.replies, [])
        m = self.ignored(core.WRONG_REPO, "contestar una Objeción es del Dueño", *base, answer(3, USER_A, by=USER_B))
        self.assertFalse(m.consumers[0].answered)
        self.ignored(core.INVALID_TRANSITION, "no tiene una Objeción", *base, answer(3, USER_B))
        self.ignored(core.BAD_CONTENT, "no es un Consumidor", *base, answer(3, OTHER))

    def test_objection_field_is_still_ignored_in_a_request(self):
        m = self.ignored(core.CHANNEL_NOT_ALLOWED, "`objection` no existe", created(), answer(1, DEST, by=ORIGIN))
        self.assertEqual(m.replies, [])


class ChangeUpdated(Change):
    """`Consumer.updated`: con él la CLI sabe que lo que va a escribir quedaría antes de lo último del Consumidor."""

    def updated(self, *events):
        m, ignored = self.run_events(*events)
        self.assertEqual(ignored, [])
        return [c.updated for c in m.consumers]

    def test_moves_with_each_event_of_that_consumer(self):
        events = [change()]
        self.assertEqual(self.updated(*events), [None, None])
        for n, new in enumerate((ev("ack", 1, USER_A), agree(2, USER_A), objection(3, USER_A), answer(4, USER_A)), 1):
            events.append(new)
            with self.subTest(event=new["event"]):
                self.assertEqual(self.updated(*events), [at(n), None])
        events += [ev("reply", 5, OWNER, {"text": "x"}), ev("reply", 6, USER_A, {"text": "y"}),
                   publish(7, version="1", consumers=[LATE])]
        self.assertEqual(self.updated(*events), [at(4), None, None])
        self.assertEqual(self.updated(*events, adapt(8, USER_A)), [at(8), None, None])

    def test_an_ignored_event_moves_nothing(self):
        base = [change(), ev("ack", 1, USER_A), objection(2, USER_A)]
        for code, text, event in (
                (core.INVALID_TRANSITION, "es objected", ev("ack", 9, USER_A)),
                (core.NOT_PERSON, "solo lo da una persona", agree(9, USER_A, actor="agent")),
                (core.WRONG_REPO, "es del Dueño", answer(9, USER_A, by=USER_B)),
                (core.INVALID_TRANSITION, "no tiene una Objeción", answer(9, USER_B)),
                (core.INVALID_TRANSITION, "desde open", adapt(9, USER_A))):
            with self.subTest(code=code, event=event["event"]):
                m = self.ignored(code, text, *base, event)
                self.assertEqual([c.updated for c in m.consumers], [at(2), None])
                self.assertEqual((m.updated, m.last_by), (at(2), USER_A))

    def test_a_late_clock_is_seen_in_updated(self):
        base = [change(), ev("ack", 1, USER_A)]
        for name, events, late in (
                ("objeta tras su Conformidad", [agree(20, USER_A)], objection(15, USER_A)),
                ("objeta otra vez tras la respuesta", [objection(2, USER_A), answer(20, USER_A)], objection(15, USER_A)),
                ("contesta la segunda Objeción", [objection(2, USER_A), objection(20, USER_A)], answer(15, USER_A))):
            with self.subTest(name):
                self.assertGreater(self.updated(*base, *events)[0], late["at"])
                self.assertEqual(self.updated(*base, *events, late)[0], at(20))


class ChangePublication(Change):
    def test_publish_with_missing_responses_and_an_unanswered_objection(self):
        m, ignored = self.run_events(
            change(), ev("ack", 1, USER_A), objection(2, USER_A),
            publish(3, "person", commit="abc1234", consumers=[LATE], without=[USER_B], despite=[USER_A], reason="urge"))
        self.assertEqual((m.status, ignored), ("published", []))
        self.assertEqual(m.publication, core.Publication({"commit": "abc1234"}, at(3), (USER_B,), (USER_A,), "urge"))
        self.assertEqual([c.repo for c in m.consumers], [USER_A, USER_B, LATE])
        self.assertEqual(m.consumers[0].response, "objected")
        # El núcleo no exige nombrarlos: eso es de la CLI.
        m, ignored = self.run_events(change(), ev("ack", 1, USER_A), objection(2, USER_A), publish(3))
        self.assertEqual((m.status, ignored), ("published", []))

    def test_a_consumer_already_in_keeps_its_state(self):
        m, ignored = self.run_events(change(), ev("ack", 1, USER_A), agree(2, USER_A),
                                     publish(3, version="1", consumers=[USER_A, LATE]))
        self.assertEqual((self.responses(m)[0], [c.repo for c in m.consumers], ignored),
                         ((USER_A, "agreed", None, False), [USER_A, USER_B, LATE], []))

    def test_repeated_names(self):
        self.ignored(core.BAD_CONTENT, "repetido en `consumers`", change(), publish(1, version="1", consumers=[LATE, LATE]))
        self.ignored(core.BAD_CONTENT, "repetido en `without`", change(), publish(1, version="1", without=[USER_A, USER_A]))
        self.ignored(core.BAD_CONTENT, "repetido en `despite`", change(),
                     publish(1, "person", version="1", despite=[USER_A, USER_A], reason="urge"))

    def test_despite_is_only_for_a_person(self):
        event = publish(3, "agent", version="1", despite=[USER_A], reason="urge")
        self.assertEqual(self.ignored(core.NOT_PERSON, "solo lo decide una persona", change(), event).status, "open")

    def test_only_the_owner(self):
        for repo in (USER_A, OTHER):
            for event in (publish(1, repo=repo), ev("withdraw", 1, repo), ev("close", 1, repo, {"reason": "x"}, "person")):
                self.ignored(core.WRONG_REPO, "es del Dueño", change(), event)

    def test_two_machines_publish_and_the_first_counts(self):
        first, second = publish(3, version="1", consumers=[LATE]), publish(4, version="2", consumers=[OTHER])
        for order in ((first, second), (second, first)):
            result = core.compute([change(), *order])
            m = result.messages[MSG]
            self.assertEqual([(i.event, i.code) for i in result.ignored], [(second["id"], core.INVALID_TRANSITION)])
            self.assertEqual((m.publication.target, [c.repo for c in m.consumers]),
                             ({"version": "1"}, [USER_A, USER_B, LATE]))

    def test_a_late_clock_does_not_undo_a_publication(self):
        base = [change(), ev("ack", 2, USER_A), publish(9, version="1")]
        for late in (ev("withdraw", 5, OWNER), ev("close", 5, OWNER, {"reason": "x"}, "person"), objection(5, USER_A),
                     ev("reply", 5, USER_B, {"text": "x"}), adapt(5, USER_A), adapt(5, USER_B, dropped=True),
                     ev("ack", 5, USER_B), agree(5, USER_A), change(5)):
            with self.subTest(event=late["event"]):
                result = core.compute([*base, late])
                m = result.messages[MSG]
                self.assertEqual((m.status, m.publication), ("published", core.Publication({"version": "1"}, at(9))))
                self.assertNotIn(base[-1]["id"], [i.event for i in result.ignored])
        self.ignored(core.INVALID_TRANSITION, "el cambio se publicó", *base, ev("withdraw", 5, OWNER))

    def test_responses_after_the_undone_withdrawal_still_count(self):
        m, _ = self.run_events(change(), ev("withdraw", 1, OWNER), ev("ack", 2, USER_A), agree(3, USER_A), publish(4))
        self.assertEqual((m.status, m.consumers[0].response), ("published", "agreed"))

    def test_withdraw(self):
        m, ignored = self.run_events(change(), ev("withdraw", 1, OWNER))
        self.assertEqual((m.status, m.is_final, ignored), ("withdrawn", True, []))
        self.ignored(core.AFTER_FINAL, "withdrawn", change(), ev("withdraw", 1, OWNER), ev("ack", 2, USER_A))
        self.ignored(core.INVALID_TRANSITION, "desde published", change(), publish(1), ev("withdraw", 2, OWNER))

    def test_an_ignored_publish_does_not_undo_a_withdrawal(self):
        for bad, code in ((publish(2, repo=USER_A), core.AFTER_FINAL),
                          (publish(2, "agent", version="1", despite=[USER_A], reason="x"), core.AFTER_FINAL)):
            self.assertEqual(self.ignored(code, "withdrawn", change(), ev("withdraw", 1, OWNER), bad).status, "withdrawn")


class ChangeAdapt(Change):
    def test_closes_with_the_last_one(self):
        events = [change(), publish(1, version="1", consumers=[LATE]), adapt(2, USER_A), adapt(3, USER_B, version="2")]
        m, ignored = self.run_events(*events)
        self.assertEqual((m.status, ignored), ("published", []))
        m, ignored = self.run_events(*events, adapt(4, LATE, dropped=True))
        self.assertEqual((m.status, m.is_final, m.updated, m.last_by, ignored), ("closed", True, at(4), LATE, []))
        self.assertEqual([c.adapted for c in m.consumers],
                         [{"commit": "abc1234", "at": at(2)}, {"version": "2", "at": at(3)}, {"dropped": True, "at": at(4)}])
        self.assertEqual([c.response for c in m.consumers], ["pending"] * 3)
        self.ignored(core.AFTER_FINAL, "closed", *events, adapt(4, LATE), ev("reply", 5, OWNER, {"text": "x"}))

    def test_before_publishing(self):
        self.ignored(core.INVALID_TRANSITION, "desde open", change(), adapt(1, USER_A))
        self.ignored(core.INVALID_TRANSITION, "desde open", compatible(), adapt(1, USER_A))

    def test_twice_the_first_counts(self):
        m = self.ignored(core.INVALID_TRANSITION, "ya se había adaptado", change(), publish(1), adapt(2, USER_A),
                         adapt(3, USER_A, version="2"))
        self.assertEqual((m.consumers[0].adapted, m.status), ({"commit": "abc1234", "at": at(2)}, "published"))

    def test_compatible_cycle(self):
        m, ignored = self.run_events(compatible(), publish(1), adapt(2, USER_A), adapt(3, USER_B))
        self.assertEqual((m.status, ignored), ("closed", []))

    def test_early_close_keeps_who_was_missing(self):
        base = [change(), publish(1), adapt(2, USER_A)]
        close = ev("close", 3, OWNER, {"reason": "ya"}, actor="person")
        m, ignored = self.run_events(*base, close)
        self.assertEqual((m.status, [c.repo for c in m.consumers if c.adapted is None], ignored), ("closed", [USER_B], []))
        self.ignored(core.AFTER_FINAL, "closed", *base, close, adapt(4, USER_B))

    def test_close_rejections(self):
        reason = {"reason": "x"}
        self.ignored(core.NOT_PERSON, "solo lo da una persona", change(), publish(1), ev("close", 2, OWNER, reason))
        self.ignored(core.INVALID_TRANSITION, "desde open", change(), ev("close", 1, OWNER, reason, "person"))
        self.ignored(core.BAD_CONTENT, "pide un motivo", change(), publish(1), ev("close", 2, OWNER, actor="person"))


class ChangeChannels(Change):
    def test_events_do_not_cross_channels(self):
        for event in (agree(1, DEST), objection(1, DEST), publish(1), adapt(1, DEST)):
            self.ignored(core.CHANNEL_NOT_ALLOWED, "no existe en el canal request", created(), event)
        for event in (ev("accept", 1, USER_A, actor="person"), ev("deliver", 1, USER_A, {"delivery": {"file": "a"}}),
                      ev("return", 1, OWNER, {"reason": "x"}), ev("reject", 1, USER_A, actor="person")):
            self.ignored(core.CHANNEL_NOT_ALLOWED, "no existe en el canal change", change(), event)

    def test_without_created_or_repeated(self):
        self.assertIsNone(self.ignored(core.NO_CREATED, "`created` previo", publish(1)))
        self.ignored(core.REPEATED_CREATED, "ya tiene", change(), change(1))

    def test_any_order_gives_the_same(self):
        events = [change(), ev("ack", 1, USER_A), objection(2, USER_A), answer(3, USER_A), ev("withdraw", 4, OWNER),
                  publish(5), publish(6, version="9"), adapt(7, USER_A), adapt(8, USER_B)]
        expected = core.compute(events)
        self.assertEqual(expected.messages[MSG].status, "closed")
        rng = random.Random(7)
        for _ in range(20):
            rng.shuffle(events)
            self.assertEqual(core.compute(events), expected)

if __name__ == "__main__":
    unittest.main()


FLOW = "zeldris/flujo"
PROP = {"channel": "proposal", "to": FLOW, "title": "t", "body": "b"}


def proposal(n=0, **extra):
    return ev("created", n, ORIGIN, dict(PROP, **extra))


class Consulta(unittest.TestCase):
    ASK = dict(request_type="consulta", paths=["src/a.rs"], commit="abc1234", deadline="2027-02-28")

    def run_(self, *events, **ask):
        result = core.compute([created(**dict(self.ASK, **ask)), ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person"),
                               *events])
        return result.messages[MSG], codes(result)

    def test_the_scope_and_the_deadline_are_kept(self):
        m, bad = self.run_(ev("deliver", 3, DEST, {"delivery": {"answer": "see src/a.rs"}}))
        self.assertEqual((m.paths, m.commit, m.deadline, m.delivery, m.files, m.status, bad),
                         (["src/a.rs"], "abc1234", "2027-02-28", {"answer": "see src/a.rs"}, [], "delivered", []))

    def test_a_consulta_is_delivered_only_with_an_answer(self):
        for delivery in ({"commit": "abc1234"}, {"version": "0.4"}, {"file": "a.md"}):
            m, bad = self.run_(ev("deliver", 3, DEST, {"delivery": delivery}))
            self.assertEqual((m.status, bad), ("accepted", [core.BAD_CONTENT]), delivery)

    def test_an_answer_is_only_for_a_consulta(self):
        result = core.compute([created(), ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person"),
                               ev("deliver", 3, DEST, {"delivery": {"answer": "x"}})])
        self.assertEqual((result.messages[MSG].status, codes(result)), ("accepted", [core.BAD_CONTENT]))

    def test_an_answer_has_no_files(self):
        file = {"path": "a", "size": 1, "sha256": "a" * 64}
        m, bad = self.run_(ev("deliver", 3, DEST, {"delivery": {"answer": "x"}, "files": [file]}))
        self.assertEqual((m.status, bad), ("accepted", [core.INVALID]))  # el esquema ya lo rechaza

    def test_a_consulta_that_cannot_be_created_is_ignored(self):
        for ask in ({"deadline": "2027-02-30"}, {"paths": ["../x"]}, {"paths": ["a", "a"]}):
            result = core.compute([created(**dict(self.ASK, **ask))])
            self.assertEqual((result.messages, codes(result)), ({}, [core.BAD_CONTENT]), ask)

    def test_the_other_types_keep_no_scope(self):
        m = one([created()])
        self.assertEqual((m.paths, m.commit, m.deadline), ([], None, None))


class Deadline(unittest.TestCase):
    def move(self, n, date="2027-03-01", repo=ORIGIN):
        return ev("deadline", n, repo, {"deadline": date})

    def test_any_request_keeps_the_deadline_and_the_origin_moves_it(self):
        self.assertEqual(one([created(), self.move(1, "2027-02-28")]).deadline, "2027-02-28")
        m = one([created(), self.move(1, "2027-02-28"), self.move(2)])
        self.assertEqual((m.deadline, m.status, m.updated, m.last_by), ("2027-03-01", "open", at(2), ORIGIN))

    def test_in_waiting_and_delivered(self):
        waiting = one([created(wait={"repo": OTHER, "version": "9"}), self.move(1)])
        self.assertEqual((waiting.effective_status, waiting.deadline), ("waiting", "2027-03-01"))
        delivered = one([created(), ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person"),
                         ev("deliver", 3, DEST, {"delivery": {"commit": "abc1234"}}), self.move(4)])
        self.assertEqual((delivered.status, delivered.deadline), ("delivered", "2027-03-01"))

    def test_why_it_is_ignored(self):
        notice = ev("created", 0, ORIGIN, {"channel": "notice", "to": DEST, "title": "t"})
        for events, code in (([created(), self.move(1, repo=DEST)], core.WRONG_REPO),
                             ([created(), self.move(1, "2027-02-30")], core.BAD_CONTENT),
                             ([notice, self.move(1)], core.CHANNEL_NOT_ALLOWED),
                             ([proposal(), self.move(1)], core.CHANNEL_NOT_ALLOWED),
                             ([created(), ev("withdraw", 1, ORIGIN), self.move(2)], core.AFTER_FINAL)):
            result = core.compute(events)
            self.assertEqual((result.messages[MSG].deadline, codes(result)), (None, [code]), code)

    def test_only_a_consulta_has_the_deadline_in_its_created(self):
        for event, code in ((created(deadline="2027-02-28"), core.INVALID),
                            (created(request_type="consulta", deadline="2027-02-30"), core.BAD_CONTENT)):
            result = core.compute([event])
            self.assertEqual((result.messages, codes(result)), ({}, [code]), code)


class Proposal(unittest.TestCase):
    """El Canal Propuesta al flujo (v0.7): `open` -> `seen` -> `accepted`/`rejected`/`deferred`; `accepted` -> `applied`."""

    def run_events(self, *events):
        r = core.compute([proposal()] + list(events))
        return r.messages[MSG], codes(r)

    def seen(self):
        return ev("ack", 1, FLOW)

    def test_created(self):
        m = one([proposal(repos=["zeldris/gart"], commit="abc1234")])
        self.assertEqual((m.status, m.channel, m.origin, m.to, m.title, m.repos, m.commit),
                         ("open", "proposal", ORIGIN, FLOW, "t", ["zeldris/gart"], "abc1234"))
        self.assertEqual((m.reason, m.applied_version, m.pieces, m.consumers, m.wait, m.waiting),
                         (None, None, [], [], None, False))
        self.assertFalse(m.is_final)
        bare = one([proposal()])
        self.assertEqual((bare.repos, bare.commit), ([], None))

    def test_created_needs_to_and_a_clean_body(self):
        no_to = {k: v for k, v in PROP.items() if k != "to"}
        r = core.compute([ev("created", 0, ORIGIN, no_to)])
        self.assertEqual(codes(r), [core.INVALID])
        self.assertIn('missing required property "to"', r.ignored[0].text)
        r = core.compute([proposal(repos=["a/b", "a/b"])])
        self.assertEqual(codes(r), [core.BAD_CONTENT])
        self.assertIn("repetido", r.ignored[0].text)

    def test_ack_only_by_destination_from_open(self):
        self.assertEqual(self.run_events(self.seen())[0].status, "seen")
        m, c = self.run_events(ev("ack", 1, ORIGIN))
        self.assertEqual((m.status, c), ("open", [core.WRONG_REPO]))
        m, c = self.run_events(self.seen(), ev("ack", 2, FLOW))
        self.assertEqual((m.status, c), ("seen", [core.INVALID_TRANSITION]))

    def test_accept_reject_defer_from_seen(self):
        self.assertEqual(self.run_events(self.seen(), ev("accept", 2, FLOW, actor="person"))[0].status, "accepted")
        m, c = self.run_events(self.seen(), ev("reject", 2, FLOW, {"reason": "no"}, actor="person"))
        self.assertEqual((m.status, m.reason, c, m.is_final), ("rejected", "no", [], True))
        m, c = self.run_events(self.seen(), ev("defer", 2, FLOW, {"reason": "luego"}, actor="person"))
        self.assertEqual((m.status, m.reason, c, m.is_final), ("deferred", "luego", [], False))

    def test_decisions_need_seen_first(self):
        for name, data in (("accept", {}), ("reject", {"reason": "x"}), ("defer", {"reason": "x"})):
            m, c = self.run_events(ev(name, 1, FLOW, data, actor="person"))
            self.assertEqual((m.status, c), ("open", [core.INVALID_TRANSITION]), name)

    def test_decisions_only_by_a_person(self):
        for name, data in (("accept", {}), ("reject", {"reason": "x"}), ("defer", {"reason": "x"})):
            m, c = self.run_events(self.seen(), ev(name, 2, FLOW, data, actor="agent"))
            self.assertEqual((m.status, c), ("seen", [core.NOT_PERSON]), name)

    def test_decisions_only_by_the_destination(self):
        for name, data in (("accept", {}), ("reject", {"reason": "x"}), ("defer", {"reason": "x"}), ("apply", {"version": "1"})):
            m, c = self.run_events(self.seen(), ev(name, 2, ORIGIN, data, actor="person"))
            self.assertEqual((m.status, c), ("seen", [core.WRONG_REPO]), name)

    def test_reject_and_defer_need_a_reason(self):
        for name in ("reject", "defer"):
            for data in ({}, {"reason": "   "}):
                m, c = self.run_events(self.seen(), ev(name, 2, FLOW, data, actor="person"))
                self.assertEqual((m.status, c), ("seen", [core.BAD_CONTENT]), (name, data))
        r = core.compute([proposal(), self.seen(), ev("reject", 2, FLOW, {}, actor="person")])
        self.assertIn("motivo", r.ignored[0].text)

    def test_a_request_reject_still_needs_no_reason(self):
        r = core.compute([created(), ev("ack", 1, DEST), ev("reject", 2, DEST, actor="person")])
        self.assertEqual((r.messages[MSG].status, codes(r)), ("rejected", []))

    def test_deferred_is_not_final_and_can_be_decided_later(self):
        defer = ev("defer", 2, FLOW, {"reason": "luego"}, actor="person")
        m, c = self.run_events(self.seen(), defer, ev("accept", 3, FLOW, actor="person"))
        self.assertEqual((m.status, m.reason, c), ("accepted", None, []))
        m, c = self.run_events(self.seen(), defer, ev("reject", 3, FLOW, {"reason": "ya no"}, actor="person"))
        self.assertEqual((m.status, m.reason, c), ("rejected", "ya no", []))
        m, c = self.run_events(self.seen(), defer, ev("defer", 3, FLOW, {"reason": "mas tarde"}, actor="person"))
        self.assertEqual((m.status, m.reason, c), ("deferred", "luego", [core.INVALID_TRANSITION]))
        m, c = self.run_events(self.seen(), defer, ev("apply", 3, FLOW, {"version": "1"}))
        self.assertEqual((m.status, c), ("deferred", [core.INVALID_TRANSITION]))
        m, c = self.run_events(self.seen(), defer, ev("ack", 3, FLOW))
        self.assertEqual((m.status, c), ("deferred", [core.INVALID_TRANSITION]))

    def test_apply_from_accepted_with_a_version(self):
        accept = ev("accept", 2, FLOW, actor="person")
        m, c = self.run_events(self.seen(), accept, ev("apply", 3, FLOW, {"version": "0.11.1"}))
        self.assertEqual((m.status, m.applied_version, c, m.is_final), ("applied", "0.11.1", [], True))
        m, c = self.run_events(self.seen(), ev("apply", 2, FLOW, {"version": "1"}))
        self.assertEqual((m.status, m.applied_version, c), ("seen", None, [core.INVALID_TRANSITION]))
        r = core.compute([proposal(), self.seen(), accept, ev("apply", 3, FLOW, {})])
        self.assertEqual(codes(r), [core.INVALID])
        self.assertIn('missing required property "version"', r.ignored[0].text)

    def test_apply_does_not_need_a_person(self):
        m, c = self.run_events(self.seen(), ev("accept", 2, FLOW, actor="person"),
                               ev("apply", 3, FLOW, {"version": "1"}, actor="agent"))
        self.assertEqual((m.status, c), ("applied", []))

    def test_withdraw_by_origin_until_final(self):
        steps = {"open": [], "seen": [self.seen()],
                 "accepted": [self.seen(), ev("accept", 2, FLOW, actor="person")],
                 "deferred": [self.seen(), ev("defer", 2, FLOW, {"reason": "x"}, actor="person")]}
        for status, before in steps.items():
            m, c = self.run_events(*before, ev("withdraw", 5, ORIGIN))
            self.assertEqual((m.status, c, m.is_final), ("withdrawn", [], True), status)
            m, c = self.run_events(*before, ev("withdraw", 5, FLOW))
            self.assertEqual((m.status, c), (status, [core.WRONG_REPO]), status)

    def test_after_final(self):
        finals = {"rejected": [self.seen(), ev("reject", 2, FLOW, {"reason": "x"}, actor="person")],
                  "applied": [self.seen(), ev("accept", 2, FLOW, actor="person"),
                              ev("apply", 3, FLOW, {"version": "1"})],
                  "withdrawn": [ev("withdraw", 1, ORIGIN)]}
        for status, before in finals.items():
            for late in (ev("ack", 8, FLOW), ev("withdraw", 8, ORIGIN), ev("reply", 8, FLOW, {"text": "x"})):
                m, c = self.run_events(*before, late)
                self.assertEqual((m.status, c, m.is_final), (status, [core.AFTER_FINAL], True), (status, late["event"]))

    def test_reply_by_origin_and_destination_only(self):
        m, c = self.run_events(ev("reply", 1, ORIGIN, {"text": "a"}), ev("reply", 2, FLOW, {"text": "b"}),
                               ev("reply", 3, OTHER, {"text": "c"}))
        self.assertEqual((m.status, [r.repo for r in m.replies], c, m.last_by), ("open", [ORIGIN, FLOW], [core.WRONG_REPO], FLOW))
        self.assertEqual(self.run_events(self.seen(), ev("defer", 2, FLOW, {"reason": "x"}, actor="person"),
                                         ev("reply", 3, ORIGIN, {"text": "a"}))[1], [])

    def test_reply_objection_is_not_for_proposals(self):
        m, c = self.run_events(ev("reply", 1, FLOW, {"text": "x", "objection": OTHER}))
        self.assertEqual(c, [core.CHANNEL_NOT_ALLOWED])

    def test_events_of_other_channels_are_not_allowed(self):
        for name, who, data in (("deliver", FLOW, {"delivery": {"commit": "abc1234"}}), ("return", ORIGIN, {"reason": "x"}),
                                ("close", ORIGIN, {}), ("wait", ORIGIN, {"wait": {"repo": FLOW, "version": "1"}}),
                                ("agree", FLOW, {}), ("object", FLOW, {"reason": "x"}), ("publish", ORIGIN, {"commit": "abc1234"}),
                                ("adapt", FLOW, {"dropped": True})):
            m, c = self.run_events(ev(name, 1, who, data, actor="person"))
            self.assertEqual((m.status, c), ("open", [core.CHANNEL_NOT_ALLOWED]), name)

    def test_defer_and_apply_do_not_exist_in_other_channels(self):
        r = core.compute([created(), ev("ack", 1, DEST), ev("defer", 2, DEST, {"reason": "x"}, actor="person"),
                          ev("apply", 3, DEST, {"version": "1"})])
        self.assertEqual(codes(r), [core.CHANNEL_NOT_ALLOWED] * 2)

    def test_proposal_is_not_waiting_and_ignores_published_versions(self):
        m = core.compute([proposal(), ev("ack", 1, FLOW)], {FLOW: ["1"]}).messages[MSG]
        self.assertEqual((m.effective_status, m.waiting), ("seen", False))
