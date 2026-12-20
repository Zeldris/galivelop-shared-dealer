import json
import unittest

from gvsd import git
from tests.test_cli_members import ALICE, BOB, MembersTestCase
from tests.test_cli_messages import MessagesTestCase

SHA = "0123abc"


class ProposalTestCase(MessagesTestCase):
    """`gart` hace de Repo del flujo (el Destino) y `grun` propone."""

    def propose(self, *extra, title="Add a rule", cwd=None):
        document = self.succeeds("propose", "gart", "--title", title, "--body", "Why", *extra, cwd=cwd or self.grun)
        self.pushed += 1
        return document

    def inbox(self, folder):
        return self.succeeds("inbox", cwd=folder)["items"]


class ProposeTest(ProposalTestCase):
    def test_json_event_and_text(self):
        document = self.propose("--repos", "acme/gart,acme/galivelop-grun", "--commit", SHA)
        self.assertRegex(document["short"], r"^R-[0-9a-z]{6}$")
        self.assertEqual((document["event"], document["status"]), ("created", "open"))
        [event] = self.events()
        self.assertEqual(event["data"], {"channel": "proposal", "to": "acme/gart", "title": "Add a rule", "body": "Why",
                                         "repos": ["acme/gart", "acme/galivelop-grun"], "commit": SHA})
        subject = git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()
        self.assertEqual(subject, f"proposal {document['short']} to acme/gart: Add a rule")
        code, out, err = self.run_cli("propose", "gart", "--title", "T", "--body", "B", cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"^gvsd: R-[0-9a-z]{6} proposal sent to acme/gart \(now open, commit [0-9a-f]{7}\)\n$")

    def test_short_repos_are_resolved(self):
        self.propose("--repos", "gart")
        self.assertEqual(self.events()[0]["data"]["repos"], ["acme/gart"])

    def test_usage_errors_name_the_reason(self):
        self.assertIn("needs a body", self.error("usage", "propose", "gart", "--title", "T", cwd=self.grun))
        self.assertIn("comma separated", self.error("usage", "propose", "gart", "--title", "T", "--body", "B",
                                                    "--repos", "gart,", cwd=self.grun))
        self.error("usage", "propose", "gart", "--body", "B", cwd=self.grun)
        self.assertIn("cannot send a message to itself", self.error(
            "not_allowed", "propose", "grun", "--title", "T", "--body", "B", cwd=self.grun))
        self.assertIn("/data/commit", self.error("not_allowed", "propose", "gart", "--title", "T", "--body", "B",
                                                 "--commit", "xyz", cwd=self.grun))
        self.assertEqual(self.events(), [])

    def test_repeated_repos_are_refused_for_their_reason(self):
        message = self.error("not_allowed", "propose", "gart", "--title", "T", "--body", "B", "--repos",
                             "gart,acme/gart", cwd=self.grun)
        self.assertIn("bad_content", message)
        self.assertIn("the repo acme/gart is repeated in --repos", message)
        self.assertEqual(self.events(), [])


class CycleTest(ProposalTestCase):
    def test_full_cycle_with_json_validated(self):
        short = self.propose("--repos", "acme/galivelop-grun")["short"]
        message = [m for m in self.result().messages][0]
        self.step("ack", message, self.gart)
        self.step("defer", message, self.gart, "--person", "--reason", "next quarter")
        shown = self.validated(self.succeeds("show", message, cwd=self.gart), "gvsd.message/1")
        self.assertEqual((shown["status"], shown["reason"], shown["repos"]),
                         ("deferred", "next quarter", ["acme/galivelop-grun"]))
        self.assertEqual(self.inbox(self.gart)[0]["action"], "decide")
        self.step("accept", message, self.gart, "--person")
        self.assertNotIn("reason", self.succeeds("show", message, cwd=self.gart))
        self.assertEqual(self.inbox(self.gart)[0]["action"], "apply")
        applied = self.step("apply", message, self.gart, "--version", "0.12.0")
        self.assertEqual(applied["status"], "applied")
        self.assertEqual(self.inbox(self.gart), [])
        shown = self.validated(self.succeeds("show", message, cwd=self.grun), "gvsd.message/1")
        self.assertEqual((shown["status"], shown["applied_version"], shown["commit"] if "commit" in shown else None),
                         ("applied", "0.12.0", None))
        code, out, err = self.run_cli("show", message, cwd=self.grun)
        self.assertIn("applied in version: 0.12.0", out)
        self.assertIn("repos: acme/galivelop-grun", out)
        self.refused("after_final", "withdraw", message, cwd=self.grun)
        listed = self.validated(self.succeeds("list", "--channel", "proposal", "--status", "applied", "--all",
                                              cwd=self.grun), "gvsd.list/1")
        self.assertEqual([i["short"] for i in listed["items"]], [short])
        self.assertEqual(self.result().ignored, [])

    def test_reject_needs_a_reason_and_the_person(self):
        message = self.propose()["message"]
        self.step("ack", message, self.gart)
        self.assertIn("needs a reason", self.refused("bad_content", "reject", message, "--person", cwd=self.gart))
        self.assertIn("person's decision", self.error("usage", "reject", message, "--reason", "no", cwd=self.gart))
        rejected = self.step("reject", message, self.gart, "--person", "--reason", "out of scope")
        self.assertEqual(rejected["status"], "rejected")
        shown = self.succeeds("show", message, cwd=self.grun)
        self.assertEqual((shown["status"], shown["reason"]), ("rejected", "out of scope"))
        self.refused("after_final", "accept", message, "--person", cwd=self.gart)

    def test_reject_from_deferred_and_defer_needs_a_reason(self):
        message = self.propose()["message"]
        self.step("ack", message, self.gart)
        self.error("usage", "defer", message, "--person", cwd=self.gart)  # --reason es obligatorio
        self.step("defer", message, self.gart, "--person", "--reason", "later")
        self.refused("invalid_transition", "defer", message, "--person", "--reason", "again", cwd=self.gart)
        self.assertEqual(self.step("reject", message, self.gart, "--person", "--reason", "no")["status"], "rejected")

    def test_order_and_owner_of_each_step(self):
        message = self.propose()["message"]
        self.refused("invalid_transition", "accept", message, "--person", cwd=self.gart)
        self.refused("invalid_transition", "apply", message, "--version", "1", cwd=self.gart)
        self.refused("wrong_repo", "ack", message, cwd=self.grun)
        self.step("ack", message, self.gart)
        self.refused("invalid_transition", "apply", message, "--version", "1", cwd=self.gart)
        self.step("accept", message, self.gart, "--person")
        self.refused("wrong_repo", "apply", message, "--version", "1", cwd=self.grun)
        self.error("usage", "apply", message, cwd=self.gart)

    def test_withdraw_and_reply(self):
        message = self.propose()["message"]
        self.step("reply", message, self.gart, "ok, looking")
        self.step("reply", message, self.grun, "thanks")
        self.assertEqual(len(self.succeeds("show", message, cwd=self.grun)["replies"]), 2)
        self.refused("wrong_repo", "withdraw", message, cwd=self.gart)
        self.assertEqual(self.step("withdraw", message, self.grun)["status"], "withdrawn")
        self.refused("after_final", "ack", message, cwd=self.gart)

    def test_inbox_of_the_destination_shows_the_next_action(self):
        message = self.propose(title="Rule")["message"]
        [item] = self.inbox(self.gart)
        self.assertEqual((item["channel"], item["role"], item["action"], item["from"], item["to"]),
                         ("proposal", "destination", "ack", "acme/galivelop-grun", "acme/gart"))
        self.assertEqual(self.inbox(self.grun), [])
        acked = self.validated(self.succeeds("inbox", "--ack", cwd=self.gart), "gvsd.inbox/1")
        self.assertRegex(acked["ack"]["messages"][0]["short"], r"^R-[0-9a-z]{6}$")
        self.pushed += 1
        self.assertEqual(self.inbox(self.gart)[0]["action"], "decide")
        code, out, err = self.run_cli("inbox", cwd=self.gart)
        self.assertRegex(out, r"R-[0-9a-z]{6}  decide   proposal  from acme/galivelop-grun  Rule")


class ProposalPermissionsTest(MembersTestCase, ProposalTestCase):
    def test_sends_and_receives_cover_the_proposal_channel(self):
        self.activate("--receives", "acme/gart", "--sends", "acme/galivelop-grun:acme/gart")
        self.as_(self.grun, BOB)
        self.as_(self.gart, ALICE)
        sent = self.succeeds("propose", "gart", "--title", "T", "--body", "B", cwd=self.grun)
        self.pushed += 1
        message = sent["message"]
        self.step("ack", message, self.gart)
        self.as_(self.gart, BOB)
        text = self.refusal("not_permitted", "propose", "grun", "--title", "T", "--body", "B", cwd=self.gart)
        self.assertIn("acme/gart", text)  # Bob no envía de gart a grun
        self.assertEqual(self.succeeds("accept", message, "--person", cwd=self.gart)["status"], "accepted")  # sí recibe
        self.pushed += 1
        self.as_(self.grun, ALICE)
        self.as_(self.gart, "eve@example.org")
        text = self.refusal("not_permitted", "apply", message, "--version", "1", cwd=self.gart)
        self.assertIn("eve@example.org is not a member", text)

    def test_a_stranger_cannot_propose(self):
        self.activate("--receives", "acme/gart", "--sends", "acme/galivelop-grun:acme/gart")
        self.as_(self.grun, "eve@example.org")
        text = self.refusal("not_permitted", "propose", "gart", "--title", "t", "--body", "b", cwd=self.grun)
        self.assertIn("eve@example.org is not a member", text)


if __name__ == "__main__":
    unittest.main()
