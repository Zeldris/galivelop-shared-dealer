"""`gvsd publish` y `gvsd adapt` en un Cambio de contrato (`docs/design/v0.6.md`, «Órdenes»)."""

import json
import unittest

from gvsd import consumes, git, ids
from tests.test_change import GVOICE, GWORLD, OWNER, T0, ChangeTestCase
from tests.test_cli_messages import FAR_FUTURE

LATE = "acme/late"


class PublishTestCase(ChangeTestCase):
    def publish(self, short, *extra, cwd=None):
        """Un `publish` que tiene que valer, con el commit del borrador (en el checkout del Dueño): un commit más."""
        status, out, err = self.run_cli("publish", short, "--commit", self.draft[:7], "--repo", "owner", *extra,
                                        "--json", cwd=cwd or self.code)
        self.assertEqual(status, 0, out)
        self.assert_one_commit()
        return json.loads(out), err

    def adapt(self, short, repo, *extra):
        """Un `adapt` que tiene que valer; `--version` sin Anuncio solo avisa."""
        status, out, err = self.run_cli("adapt", short, "--repo", repo, *(extra or ("--version", "1.0")), "--json",
                                        cwd=self.code)
        self.assertEqual(status, 0, out)
        for line in err.splitlines():
            self.assertRegex(line, r"^gvsd: warning: acme/\w+ has not announced version 1\.0 yet")
        self.assert_one_commit()
        return json.loads(out)

    def answered(self, *repos):
        """Un cambio que rompe, con el Acuse y la Conformidad de `repos`."""
        sent = self.change()
        for repo in repos:
            self.step("ack", sent["short"], None, "--repo", repo)
            self.step("agree", sent["short"], None, "--repo", repo, "--person")
        return sent

    def declared(self, repo):
        return consumes.declared(self.read_file(consumes.path(repo)))

    def read_file(self, path):
        found = git.run("show", f"main:{path}", cwd=self.remote, check=False)
        return json.loads(found.stdout) if found.returncode == 0 else None


class PublishTest(PublishTestCase):
    def test_the_cycle(self):
        """Dos Consumidores: una Conformidad, una Objeción contestada, publicado, los dos adaptados y cerrado solo."""
        self.succeeds("consumes", "add", "grun.lock/1", "--where", "app/lock.py", "--repo", "gvoice")
        self.pushed += 1
        sent = self.answered("gvoice")
        short = sent["short"]
        self.step("ack", short, None, "--repo", "gworld")
        self.step("object", short, None, "--repo", "gworld", "--person", "--reason", "pid")
        self.step("reply", short, None, "--objection", "gworld", "pid stays", "--repo", "owner")
        self.step("agree", short, None, "--repo", "gworld", "--person")
        document, err = self.publish(short)
        self.assertEqual(err, "")
        self.assertEqual((document["event"], document["status"]), ("publish", "published"))
        self.assertEqual(self.data(document), {"commit": self.draft})
        first = self.adapt(short, "gvoice")
        self.assertEqual((first["event"], first["status"]), ("adapt", "published"))
        self.assertEqual(self.data(first), {"version": "1.0"})
        entries = self.read_file(consumes.path(GVOICE))["contracts"]
        self.assertEqual([(e["id"], e.get("where")) for e in entries], [("grun.lock/2", "app/lock.py")])
        self.assertEqual(self.adapt(short, "gworld")["status"], "closed")
        self.assertEqual(self.declared(GWORLD), ["grun.lock/2"])
        self.assertTrue(self.succeeds("check")["ok"])

    def test_text_output(self):
        short = self.change(to=None, schema="lock.md")["short"]
        status, out, err = self.run_cli("publish", short, "--commit", self.draft, "--repo", "owner", cwd=self.code)
        self.assertEqual((status, err), (0, ""), out)
        self.assertRegex(out, rf"^gvsd: {short} publish written \(now published, commit \w{{7}}\)")

    def test_missing_responses(self):
        sent = self.change()
        short = sent["short"]
        self.step("ack", short, None, "--repo", "gworld")
        error = self.bad("missing_response", f"{GVOICE}, {GWORLD} have not answered {short}", "publish", short,
                         "--commit", self.draft, "--repo", "owner")
        self.assertIn("--without <repo>", error["message"])
        self.bad("missing_response", f"{GVOICE} have not answered", "publish", short, "--commit", self.draft,
                 "--repo", "owner", "--without", "gworld")
        self.bad("usage", "--without acme/gart: it is not a consumer", "publish", short, "--commit", self.draft,
                 "--repo", "owner", "--without", "gart", "--without", "gworld", "--without", "gvoice")
        self.bad("unknown_repo", "no repo has the short name", "publish", short, "--commit", self.draft, "--repo",
                 "owner", "--without", "nobody")
        document, _ = self.publish(short, "--without", "gworld", "--without", GVOICE)
        self.assertEqual(self.data(document), {"commit": self.draft, "without": [GVOICE, GWORLD]})

    def test_one_who_answered_is_not_named(self):
        short = self.answered("gworld")["short"]
        self.bad("usage", f"--without {GWORLD}: it is not a consumer of {short} that has not answered", "publish",
                 short, "--commit", self.draft, "--repo", "owner", "--without", "gworld", "--without", "gvoice")

    def test_a_compatible_change_needs_no_answer(self):
        short = self.change(to=None, schema="lock.md")["short"]
        self.bad("usage", "that has not answered", "publish", short, "--commit", self.draft, "--repo", "owner",
                 "--without", "gworld")
        document, _ = self.publish(short)
        self.assertEqual(self.data(document), {"commit": self.draft})

    def test_objections(self):
        short = self.answered("gvoice")["short"]
        self.step("ack", short, None, "--repo", "gworld")
        self.step("object", short, None, "--repo", "gworld", "--person", "--reason", "pid")
        publish = ("publish", short, "--commit", self.draft, "--repo", "owner")
        self.bad("objection_open", f"the objection of {GWORLD} has no answer", *publish)
        self.bad("objection_open", f"the objection of {GWORLD} has no answer", *publish, "--despite-objections",
                 "--reason", "x", "--person")  # siempre
        self.step("reply", short, None, "--objection", "gworld", "pid stays", "--repo", "owner")
        error = self.bad("objection_open", f"{GWORLD} maintain their objection after its answer", *publish)
        self.assertIn("--despite-objections --reason", error["message"])
        self.bad("usage", "the person's decision", *publish, "--despite-objections", "--reason", "x")
        self.bad("usage", "the person's decision", *publish, "--despite-objections", "--person")
        self.bad("usage", "needs --despite-objections", *publish, "--reason", "x")
        document, _ = self.publish(short, "--despite-objections", "--reason", "it has to go", "--person")
        self.assertEqual(self.data(document), {"commit": self.draft, "despite": [GWORLD], "reason": "it has to go"})
        event = next(e for e in self.events() if e["id"] == document["event_id"])
        self.assertEqual(event["actor"]["kind"], "person")

    def test_a_withdrawn_change_is_not_a_clock_problem(self):
        short = self.answered("gvoice", "gworld")["short"]
        self.step("withdraw", short, None, "--repo", "owner")
        message = self.refused("after_final", "publish", short, "--commit", self.draft, "--repo", "owner",
                               cwd=self.code)
        self.assertIn("the message is already withdrawn", message)

    def test_the_owner_and_the_state(self):
        short = self.answered("gvoice", "gworld")["short"]
        self.assertIn(f"only the owner of the contract, {OWNER}, can publish it", self.refused(
            "wrong_repo", "publish", short, "--version", "1.0", "--repo", "gworld", cwd=None))
        self.publish(short)
        self.assertIn("publish is not valid from published", self.refused(
            "invalid_transition", "publish", short, "--commit", self.draft, "--repo", "owner", cwd=self.code))
        request = self.send()["short"]
        self.assertIn("publish does not exist in the request channel", self.refused(
            "channel_not_allowed", "publish", request, "--version", "1.0", "--repo", "grun", cwd=None))

    def test_the_commit_is_on_the_remote_of_the_owner(self):
        short = self.answered("gvoice", "gworld")["short"]
        local = self.commit({"later.txt": "x"})
        self.bad("not_pushed", "not on any branch of origin", "publish", short, "--commit", local, "--repo", "owner")
        self.bad("usage", "7 to 64 hexadecimal digits", "publish", short, "--commit", "abcd", "--repo", "owner")
        self.bad("not_in_repo", "run `publish` from a checkout of the owner", "publish", short, "--commit",
                 self.draft, "--repo", "owner", cwd=self.work("none"))
        self.bad("not_in_repo", f"is checked in a checkout of {OWNER}", "publish", short, "--commit", self.draft,
                 "--repo", "owner", cwd=self.gart)

    def test_a_version_is_only_warned(self):
        short = self.answered("gvoice", "gworld")["short"]
        status, out, err = self.run_cli("publish", short, "--version", "0.5.0", "--repo", "owner", "--json")
        self.assertEqual(status, 0, out)
        self.assertIn("has not announced version 0.5.0", err)
        self.assert_one_commit()
        self.assertEqual(self.data(json.loads(out)), {"version": "0.5.0"})


class JoiningTest(PublishTestCase):
    """Quien declara el contrato antes de publicar entra al publicar; el Dueño, nunca."""

    def test_one_who_declares_after_the_creation_joins(self):
        short = self.answered("gvoice", "gworld")["short"]
        self.declare("acme/gart")
        document, _ = self.publish(short)
        self.assertEqual(self.data(document), {"commit": self.draft, "consumers": ["acme/gart"]})
        message = self.message(document)
        self.assertEqual([c.repo for c in message.consumers], [GVOICE, GWORLD, "acme/gart"])
        self.assertTrue(self.succeeds("check")["ok"])

    def test_one_who_declared_before_the_creation_and_registers_later_joins(self):
        self.write_file(consumes.path(LATE), {"kind": "gvsd.consumes/1", "repo": LATE,
                                              "contracts": [{"id": "grun.lock/1", "added": T0}]})
        status, out, err = self.run_cli(*self.args("--json"), cwd=self.code)
        self.assertEqual(status, 0, out)
        self.assertIn(f"{LATE} declares grun.lock/1 but is not registered", err)
        self.assert_one_commit()
        short = json.loads(out)["short"]
        self.succeeds("repo", "add", LATE)
        self.pushed += 1
        for repo in ("gworld", "gvoice"):
            self.step("ack", short, None, "--repo", repo)
            self.step("agree", short, None, "--repo", repo, "--person")
        document, _ = self.publish(short)
        self.assertEqual(self.data(document)["consumers"], [LATE])

    def test_the_owner_is_left_out(self):
        self.declare(GWORLD, "other.thing/1")
        status, out, err = self.run_cli(*self.args("--json", contract="other.thing/1", to=None, schema="lock.md"),
                                        cwd=self.code)
        self.assertEqual(status, 0, out)
        self.assert_one_commit()
        short = json.loads(out)["short"]
        self.declare(OWNER, "other.thing/1")
        self.declare(GVOICE, "other.thing/1")
        document, _ = self.publish(short)
        self.assertEqual(self.data(document)["consumers"], [GVOICE])

    def test_the_unregistered_are_warned(self):
        short = self.answered("gvoice", "gworld")["short"]
        self.write_file(consumes.path(LATE), {"kind": "gvsd.consumes/1", "repo": LATE,
                                              "contracts": [{"id": "grun.lock/1", "added": T0}]})
        document, err = self.publish(short)
        self.assertIn(f"{LATE} declares grun.lock/1 but is not registered", err)
        self.assertNotIn("consumers", self.data(document))

    def test_joining_with_the_clock_behind_is_refused(self):
        short = self.change(to=None, schema="lock.md")["short"]
        self.hand(self.message_id(short), "reply", GWORLD, {"text": "later"}, at=FAR_FUTURE)
        self.declare("acme/gart")
        message = self.refused("clock", "publish", short, "--commit", self.draft, "--repo", "owner", cwd=self.code)
        self.assertIn("the consumers that join now would count from before it", message)
        self.succeeds("consumes", "remove", "grun.lock/1", "--repo", "gart")
        self.pushed += 1
        self.publish(short)  # sin nadie que entre, el reloj no importa

    def message_id(self, short):
        return next(m.id for m in self.result().messages.values() if ids.short_id(m.channel, m.id) == short)


class AdaptTest(PublishTestCase):
    def published(self, *extra, also=()):
        sent = self.change(*extra)
        for repo in ("gworld", "gvoice", *also):
            self.step("ack", sent["short"], None, "--repo", repo)
            self.step("agree", sent["short"], None, "--repo", repo, "--person")
        self.publish(sent["short"])
        return sent["short"]

    def test_without_a_prior_declaration_the_new_one_is_added(self):
        short = self.published("--also", "gart", also=("gart",))
        self.assertIsNone(self.read_file(consumes.path("acme/gart")))
        self.adapt(short, "gart")
        self.assertEqual(self.declared("acme/gart"), ["grun.lock/2"])

    def test_one_who_already_declares_the_new_one(self):
        short = self.published()
        self.declare(GWORLD, "grun.lock/2")
        self.adapt(short, "gworld")
        self.assertEqual(self.declared(GWORLD), ["grun.lock/2"])

    def test_a_compatible_change_leaves_the_declaration(self):
        sent = self.change(to=None, schema="lock.md")
        self.publish(sent["short"])
        self.adapt(sent["short"], "gworld")
        self.assertEqual(self.declared(GWORLD), ["grun.lock/1"])

    def test_dropped(self):
        short = self.published()
        error = self.bad("still_declared", f"{GWORLD} still declares grun.lock/1", "adapt", short, "--dropped",
                         "--repo", "gworld")
        self.assertIn("gvsd consumes remove grun.lock/1", error["message"])
        self.succeeds("consumes", "remove", "grun.lock/1", "--repo", "gworld")
        self.pushed += 1
        document = self.adapt(short, "gworld", "--dropped")
        self.assertEqual(self.data(document), {"dropped": True})
        self.assertEqual(self.declared(GWORLD), [])

    def test_not_published_or_closed(self):
        short = self.change()["short"]
        self.assertIn("adapt is not valid from open", self.refused(
            "invalid_transition", "adapt", short, "--version", "1.0", "--repo", "gworld", cwd=None))
        self.assertEqual(self.declared(GWORLD), ["grun.lock/1"])
        short = self.published()
        self.assertIn("acme/gart cannot adapt it: it is not a consumer", self.refused(
            "wrong_repo", "adapt", short, "--version", "1.0", "--repo", "gart", cwd=None))
        self.adapt(short, "gworld")
        self.assertIn(f"{GWORLD} has already adapted", self.refused(
            "invalid_transition", "adapt", short, "--version", "1.0", "--repo", "gworld", cwd=None))
        self.assertEqual(self.adapt(short, "gvoice")["status"], "closed")
        self.assertIn("the message is already closed", self.refused(
            "after_final", "adapt", short, "--version", "1.0", "--repo", "gvoice", cwd=None))

    def test_the_commit_is_on_the_remote_of_the_consumer(self):
        short = self.published()
        self.bad("not_in_repo", f"is checked in a checkout of {GWORLD}", "adapt", short, "--commit", self.draft,
                 "--repo", "gworld")
        self.bad("not_in_repo", "run `adapt` from a checkout of the consumer", "adapt", short, "--commit",
                 self.draft, "--repo", "gworld", cwd=self.work("none"))
        self.bad("usage", "7 to 64 hexadecimal digits", "adapt", short, "--commit", "abcd", "--repo", "gworld")
        self.assertEqual(self.declared(GWORLD), ["grun.lock/1"])

    def test_a_consumes_file_that_cannot_be_read(self):
        short = self.published()
        self.seed({consumes.path(GWORLD): {"kind": "gvsd.consumes/1", "repo": GWORLD, "contracts": "no"}}, mark=False)
        self.pushed += 1
        self.bad("bad_write", "fix or remove it by hand first", "adapt", short, "--version", "1.0", "--repo", "gworld")


if __name__ == "__main__":
    unittest.main()
