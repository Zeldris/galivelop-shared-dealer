import unittest

from gvsd import core, late
from tests.test_core import (DEST, MSG, ORIGIN, OTHER, OWNER, USER_A, USER_B, adapt, agree, answer, at, change,
                             compatible, created, ev, objection, publish, ulid)

FAR = "2030-01-01T00:00:00.000Z"
OVERDUE_FROM = "2026-12-11T00:00:00.000Z"
IDLE_FROM = "2026-12-12T10:00:00.000Z"  # 7 días después de `at(0)`


def message(*events):
    return core.compute(events).messages[MSG]


def marks(events, moment=FAR, days=7, repo=None, versions=None):
    return late.marks(core.compute(events, versions).messages[MSG], moment, days, repo)


def types(events, **extra):
    return [mark["type"] for mark in marks(events, **extra)]


def deadline(n=1, date="2026-12-10"):
    return ev("deadline", n, ORIGIN, {"deadline": date})


def accepted():
    return [created(), ev("ack", 1, DEST), ev("accept", 2, DEST, actor="person")]


def delivered():
    return accepted() + [ev("deliver", 3, DEST, {"delivery": {"file": "a"}})]


class OverdueTest(unittest.TestCase):
    def test_starts_at_midnight_after_the_deadline(self):
        events = [created(), deadline()]
        self.assertEqual(marks(events, "2026-12-10T23:59:59.999Z", days=365), [])
        self.assertEqual(marks(events, OVERDUE_FROM, days=365), [{"type": "overdue", "since": OVERDUE_FROM}])

    def test_waiting_is_overdue_but_not_idle(self):
        events = [created(wait={"repo": DEST, "version": "9"}), deadline()]
        self.assertEqual(types(events), ["overdue"])

    def test_not_when_delivered_or_final_and_again_after_a_return(self):
        events = delivered() + [deadline(4)]
        self.assertEqual(types(events, days=365), ["idle"])  # el Origen tiene que cerrarla
        self.assertEqual(types(events + [ev("return", 5, ORIGIN, {"reason": "no"})], days=365),
                         ["overdue", "idle"])
        for last in (ev("withdraw", 5, ORIGIN), ev("close", 5, ORIGIN)):
            self.assertEqual(marks(events + [last]), [])

    def test_no_deadline_and_the_last_day_of_the_calendar(self):
        self.assertEqual(types([created()]), ["idle"])
        self.assertEqual(types([created(), deadline(date="9999-12-31")]), ["idle"])
        self.assertEqual(marks([created(), deadline(date="0001-01-01")])[0]["since"], "0001-01-02T00:00:00.000Z")


class IdleTest(unittest.TestCase):
    def test_starts_exactly_n_days_after_the_last_event(self):
        self.assertEqual(marks([created()], "2026-12-12T09:59:59.999Z"), [])
        self.assertEqual(marks([created()], IDLE_FROM), [{"type": "idle", "since": IDLE_FROM}])
        self.assertEqual(marks([created()], "2026-12-06T10:00:00.000Z", days=1),
                         [{"type": "idle", "since": "2026-12-06T10:00:00.000Z"}])
        self.assertEqual(marks([created(), ev("reply", 30, DEST, {"text": "x"})])[0]["since"],
                         "2026-12-12T10:00:30.000Z")

    def test_both_at_once_overdue_first(self):
        self.assertEqual(types([created(), deadline()]), ["overdue", "idle"])

    def test_not_when_nothing_is_asked(self):
        self.assertEqual(marks([created(wait={"repo": DEST, "version": "9"})]), [])
        self.assertEqual(marks(accepted() + [ev("withdraw", 3, ORIGIN)]), [])
        notice = ev("created", 0, ORIGIN, {"channel": "notice", "to": DEST, "title": "n"})
        self.assertEqual(types([notice]), ["idle"])
        self.assertEqual(marks([notice, ev("ack", 1, DEST)]), [])
        announcement = ev("created", 0, ORIGIN, {"channel": "announcement", "title": "a", "version": "1"})
        self.assertEqual(marks([announcement]), [])

    def test_the_year_9999_does_not_break(self):
        event = dict(created(), at="9999-12-31T00:00:00.000Z")
        self.assertEqual(marks([event], "9999-12-31T23:59:59.999Z"), [])

    def test_origin_and_destination_see_it_and_a_stranger_does_not(self):
        for repo in (ORIGIN, DEST):
            self.assertEqual(types([created()], repo=repo), ["idle"])
        self.assertEqual(types([created()], repo=OTHER), [])


class MetWaitTest(unittest.TestCase):
    """Con la Espera cumplida, los días cuentan desde el Anuncio que la cumple: antes no le pedía nada a nadie."""

    WAITS = dict(wait={"repo": DEST, "version": "9"})

    def announced(self, n, version, when):
        event = ev("created", n, DEST, {"channel": "announcement", "title": "a", "version": version})
        return dict(event, id=ulid(), message=ulid(), at=when)

    def since(self, *events, versions=None):
        result = core.compute([created(**self.WAITS), *events], versions)
        return [m["since"] for m in late.marks(result.messages[MSG], FAR, 7)]

    def test_counts_from_the_announcement(self):
        events = [created(**self.WAITS), self.announced(1, "9.0", "2026-12-20T08:00:00.000Z")]
        self.assertEqual(marks(events, "2026-12-27T07:59:59.999Z"), [])
        self.assertEqual(marks(events, "2026-12-27T08:00:00.000Z"),
                         [{"type": "idle", "since": "2026-12-27T08:00:00.000Z"}])

    def test_the_first_that_meets_it_wins_and_one_that_does_not_is_ignored(self):
        self.assertEqual(self.since(self.announced(2, "10", "2026-12-22T08:00:00.000Z"),
                                    self.announced(1, "9", "2026-12-20T08:00:00.000Z"),
                                    self.announced(3, "8", "2026-12-15T08:00:00.000Z")),
                         ["2026-12-27T08:00:00.000Z"])

    def test_an_announcement_older_than_the_request_leaves_updated(self):
        self.assertEqual(self.since(self.announced(1, "9", "2026-11-01T08:00:00.000Z")), [IDLE_FROM])

    def test_tags_have_no_date_so_updated(self):
        self.assertEqual(self.since(versions={DEST: ["9"]}), [IDLE_FROM])


class MessageWaitTest(unittest.TestCase):
    """La Espera de mensaje: sin `idle` mientras dura; al salir, los días cuentan desde el evento que la cumplió."""

    TARGET = "01ARZ3NDEKTSV4RRFFQ69G5FT1"
    DELIVERED_AT = "2026-12-20T08:00:00.000Z"

    def events(self):
        target = ev("created", 0, ORIGIN, {"channel": "request", "to": DEST, "title": "t", "request_type": "contrato"},
                    message=self.TARGET)
        return [*accepted(), target, ev("wait", 5, DEST, {"wait": {"message": self.TARGET}}), deadline(6)]

    def delivery(self):
        steps = [ev("ack", 10, DEST, message=self.TARGET), ev("accept", 11, DEST, actor="person", message=self.TARGET),
                 ev("deliver", 12, DEST, {"delivery": {"file": "a"}}, message=self.TARGET)]
        return [*steps[:2], dict(steps[2], at=self.DELIVERED_AT)]

    def test_waiting_is_overdue_but_not_idle(self):
        self.assertEqual(types(self.events()), ["overdue"])

    def test_idle_counts_from_the_delivery_that_met_it(self):
        events = self.events() + self.delivery()
        found = {m["type"]: m["since"] for m in marks(events)}
        self.assertEqual(found["idle"], "2026-12-27T08:00:00.000Z")
        self.assertEqual(message(*events).concern(ORIGIN, "origin"), (self.DELIVERED_AT, DEST))

    def test_concern_takes_the_later_of_the_last_event_and_the_unblocking(self):
        reply = dict(ev("reply", 13, ORIGIN, {"text": "x"}), at="2026-12-21T08:00:00.000Z")
        events = self.events() + self.delivery() + [reply]
        self.assertEqual(message(*events).concern(DEST, "destination"), (reply["at"], ORIGIN))


class ChangeTest(unittest.TestCase):
    """Cada Consumidor ve lo suyo; el Dueño, también lo de sus Consumidores, con el `since` más antiguo."""

    def test_consumer_and_owner(self):
        events = [change(), ev("ack", 3, USER_B)]
        first, second = "2026-12-12T10:00:00.000Z", "2026-12-12T10:00:03.000Z"
        since = lambda repo: [m["since"] for m in marks(events, repo=repo)]
        self.assertEqual((since(USER_A), since(USER_B), since(OWNER), since(None)),
                         ([first], [second], [first], [first]))
        self.assertEqual(since(OTHER), [])

    def test_a_consumer_that_is_asked_nothing_has_no_delay_and_the_owner_keeps_the_rest(self):
        events = [change(), ev("ack", 1, USER_A), agree(2, USER_A)]
        self.assertEqual(marks(events, repo=USER_A), [])
        self.assertEqual(types(events, repo=OWNER), ["idle"])
        self.assertEqual(types([compatible()], repo=USER_A), [])
        self.assertEqual(types([compatible()], repo=OWNER), ["idle"])  # tiene que publicar

    def test_final_has_none(self):
        events = [compatible(), publish(1), adapt(2, USER_A), adapt(3, USER_B)]
        self.assertEqual(marks(events), [])


if __name__ == "__main__":
    unittest.main()
