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
        r = core.compute([created(), ev("ack", 1, DEST), ev("wait", 2, ORIGIN, w)])
        self.assertEqual(codes(r), [core.INVALID_TRANSITION])
        r = core.compute([created(), ev("wait", 2, DEST, w)])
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


if __name__ == "__main__":
    unittest.main()
