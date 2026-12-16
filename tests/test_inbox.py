import unittest

from gvsd import core, ids, inbox, schemas
from tests.test_core import DEST, ORIGIN, OTHER, REQ, at, created, ev, ulid

AT = "2026-12-05T11:00:00.000Z"
NOTICE = {"channel": "notice", "to": DEST, "title": "n"}


def ack(n=1):
    return ev("ack", n, DEST)


def accept(n=2):
    return ev("accept", n, DEST, actor="person")


def deliver(n=3):
    return ev("deliver", n, DEST, {"delivery": {"file": "a"}})


def msg(events, mid, versions=None):
    return [dict(e, message=mid) for e in events]


def build(events, repo, versions=None):
    doc = inbox.build_inbox(core.compute(events, versions), repo, AT)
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


if __name__ == "__main__":
    unittest.main()
