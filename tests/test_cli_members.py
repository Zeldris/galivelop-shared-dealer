import json
import unittest

from gvsd import git, home, ids, members
from tests.test_cli_messages import MessagesTestCase

ALICE, BOB = "alice@example.org", "bob@example.org"


class MembersTestCase(MessagesTestCase):
    """Dos carpetas de trabajo (`grun`, `gart`); el correo de git de cada una se fija con `as_`."""

    def setUp(self):
        super().setUp()
        self.admin = self.root / "admin"
        git.run("init", "-q", str(self.admin))
        self.as_(self.admin, ALICE)

    def as_(self, folder, email):
        if email is None:
            git.run("config", "--unset", "user.email", cwd=folder, check=False)
        else:
            git.run("config", "user.email", email, cwd=folder)
        return folder

    def activate(self, *extra):
        """Alice se da de alta como admin y da de alta a Bob con `extra`."""
        document = self.succeeds("members", "add", BOB, *extra, cwd=self.admin)
        self.pushed += 1
        return document

    def refusal(self, code, *args, cwd):
        code_, out, err = self.run_cli(*args, "--json", cwd=cwd)
        self.assertEqual((code_, err), (1, ""), out)
        error = json.loads(out)["error"]
        self.assertEqual(error["code"], code, error["message"])
        self.assert_no_commit()
        return error["message"]


class FirstAddTest(MembersTestCase):
    def test_first_add_turns_permissions_on_with_the_author_as_admin(self):
        document = self.activate("--receives", "acme/gart", "--sends", "acme/galivelop-grun:acme/gart")
        self.assertEqual((document["action"], document["activated"], document["email"]), ("added", True, BOB))
        self.assertEqual(document["member"], {"admin": False, "receives": ["acme/gart"],
                                              "sends": [{"from": "acme/galivelop-grun", "to": "acme/gart"}]})
        listed = self.succeeds("members", "list", cwd=self.admin)
        self.assertTrue(listed["active"])
        self.assertEqual([m["email"] for m in listed["members"]], [ALICE, BOB])
        alice = listed["members"][0]
        self.assertEqual((alice["admin"], alice["receives"]), (True, ["acme/*"]))
        self.assertEqual(alice["sends"], [{"from": "acme/*", "to": "acme/*"}])
        # replay acepta las dos entradas: la del autor primero
        files = {path: json.loads(git.run("show", f"main:{path}", cwd=self.remote).stdout)
                 for path in self.remote_files() if path.startswith("members/")}
        timeline = members.replay(files.values())
        self.assertEqual(timeline.ignored, [])
        self.assertEqual(self.succeeds("check")["ok"], True)

    def test_without_members_nothing_changes(self):
        message = self.send()["message"]
        self.assertEqual(self.succeeds("members", "list")["active"], False)
        self.assertEqual(len(self.succeeds("inbox", cwd=self.gart)["items"]), 1)
        self.succeeds("ack", message, cwd=self.gart)
        self.assertEqual(self.succeeds("show", message)["id"], message)

    def test_first_add_without_email_is_no_email(self):
        self.as_(self.admin, None)
        message = self.refusal("no_email", "members", "add", BOB, cwd=self.admin)
        self.assertIn("git config --global user.email", message)

    def test_without_members_reads_never_ask_git_for_the_email(self):
        self.send()
        self.as_(self.gart, "dev/ops@example.org")  # no vale como correo: leerlo daría `usage`
        for command in (("inbox",), ("list", "--all")):
            self.succeeds(*command, cwd=self.gart)
        self.as_(self.gart, None)

    def test_without_members_repo_add_and_subscribe_need_no_email(self):
        self.as_(self.grun, None)
        self.succeeds("repo", "add", "acme/new", cwd=self.grun)
        self.succeeds("subscribe", "gart", cwd=self.grun)

    def test_adding_yourself_first(self):
        document = self.succeeds("members", "add", ALICE, cwd=self.admin)
        self.assertEqual((document["action"], document["activated"]), ("activated", True))
        self.assertTrue(self.succeeds("members", "list")["members"][0]["admin"])


class AccessTest(MembersTestCase):
    def setUp(self):
        super().setUp()
        self.as_(self.grun, ALICE)
        self.as_(self.gart, BOB)
        # Bob solo recibe en gart y solo envía de gart a grun; Alice es admin de todo `acme`.
        self.activate("--receives", "acme/gart", "--sends", "acme/gart:acme/galivelop-grun")

    def test_writing_outside_the_permissions_is_not_permitted_with_its_reason(self):
        message = self.refusal("not_permitted", "send", "gart", "--type", "otro", "--title", "t",
                               cwd=self.as_(self.grun, BOB))
        self.assertIn(f"{BOB} is not permitted", message)
        self.assertIn("no puede enviar de acme/galivelop-grun a acme/gart", message)
        self.as_(self.grun, ALICE)

    def test_return_needs_sends_for_the_channel(self):
        sent = self.succeeds("send", "gart", "--type", "otro", "--title", "t", cwd=self.grun)
        self.pushed += 1
        self.succeeds("ack", sent["message"], cwd=self.gart)
        self.succeeds("accept", sent["message"], "--person", cwd=self.gart)
        self.hand(sent["message"], "deliver", "acme/gart", {"delivery": {"version": "0.4"}})
        self.pushed += 2
        message = self.refusal("not_permitted", "return", sent["message"], "--reason", "x", cwd=self.as_(self.grun, BOB))
        self.assertIn("no puede enviar de acme/galivelop-grun a acme/gart", message)
        self.as_(self.grun, ALICE)
        self.assertEqual(self.succeeds("return", sent["message"], "--reason", "x", cwd=self.grun)["status"], "accepted")

    def test_a_stranger_is_not_a_member(self):
        self.as_(self.grun, "eve@example.org")
        message = self.refusal("not_permitted", "notify", "gart", "--title", "t", cwd=self.grun)
        self.assertIn("eve@example.org is not a member", message)
        self.assertIn("gvsd members add eve@example.org", message)

    def test_events_carry_the_email_and_each_one_does_only_theirs(self):
        sent = self.succeeds("send", "gart", "--type", "otro", "--title", "t", cwd=self.grun)
        self.pushed += 1
        self.assertEqual({e["actor"].get("email") for e in self.events() if e["event"] == "created"}, {ALICE})
        self.succeeds("ack", sent["message"], cwd=self.gart)  # Bob recibe en gart
        self.pushed += 1
        message = self.refusal("not_permitted", "withdraw", sent["message"], "--repo", "grun", cwd=self.gart)
        self.assertIn("no puede enviar de acme/galivelop-grun a acme/gart", message)
        # Bob envía de gart a grun; Alice, no sin permiso explícito... es admin de acme/*: sí puede
        reply = self.succeeds("notify", "grun", "--title", "back", cwd=self.gart)
        self.assertEqual(reply["status"], "open")

    def test_show_with_an_email_follows_its_schema(self):
        sent = self.succeeds("send", "gart", "--type", "otro", "--title", "t", cwd=self.grun)
        self.pushed += 1
        document = self.validated(self.succeeds("show", sent["message"], cwd=self.grun), "gvsd.message/1")
        self.assertEqual(document["events"][0]["actor"]["email"], ALICE)

    def test_no_email_with_active_permissions_says_how_to_fix_it(self):
        self.as_(self.grun, None)
        message = self.refusal("no_email", "notify", "gart", "--title", "t", cwd=self.grun)
        self.assertIn("git config --global user.email", message)
        for command in (("inbox",), ("list",), ("show", "P-000000")):
            self.assertIn("git config --global user.email", self.refusal("no_email", *command, cwd=self.grun))
        self.as_(self.grun, ALICE)

    def test_outside_a_checkout_the_email_of_the_data_repo_clone_counts(self):
        # La app y el Vigía lanzan la CLI fuera de un checkout: vale el correo local del clon del Repo de datos.
        plain = self.root / "plain"
        plain.mkdir()
        message = self.refusal("no_email", "notify", "gart", "--repo", "grun", "--title", "t", cwd=plain)
        self.assertIn("git config --global user.email", message)
        self.assertIn("clone of the data repo", message)
        git.run("config", "user.email", BOB, cwd=home.clone_path(self.root / "gvsd", self.remote))
        self.assertEqual(self.succeeds("inbox", "--repo", "gart", cwd=plain)["items"], [])
        sent = self.succeeds("notify", "grun", "--repo", "gart", "--title", "t", cwd=plain)
        self.pushed += 1
        created = [e for e in self.events() if e["message"] == sent["message"]]
        self.assertEqual([e["actor"]["email"] for e in created], [BOB])
        # dentro de un checkout manda el suyo, como hasta ahora
        mine = self.succeeds("notify", "gart", "--title", "t", cwd=self.grun)["message"]
        self.pushed += 1
        self.assertEqual([e["actor"]["email"] for e in self.events() if e["message"] == mine], [ALICE])

    def test_repo_add_and_subscribe_need_a_member(self):
        self.as_(self.grun, "eve@example.org")
        message = self.refusal("not_permitted", "repo", "add", "acme/new", cwd=self.grun)
        self.assertIn("eve@example.org is not a member", message)
        self.assertIn("eve@example.org is not a member",
                      self.refusal("not_permitted", "subscribe", "gart", cwd=self.grun))
        self.as_(self.grun, None)
        self.assertIn("git config --global user.email", self.refusal("no_email", "repo", "add", "acme/new",
                                                                     cwd=self.grun))
        self.refusal("no_email", "subscribe", "gart", cwd=self.grun)
        # Bob recibe en gart y envía de gart a grun: nada sobre acme/new ni sobre lo que llega a grun
        self.as_(self.grun, BOB)
        message = self.refusal("not_permitted", "repo", "add", "acme/new", cwd=self.grun)
        self.assertIn(f"{BOB} is not permitted to register or rename acme/new", message)
        message = self.refusal("not_permitted", "subscribe", "gart", cwd=self.grun)
        self.assertIn(f"{BOB} is not permitted to change the subscriptions of acme/galivelop-grun", message)
        self.as_(self.grun, ALICE)

    def test_repo_add_and_subscribe_by_members(self):
        # Bob: receives sobre gart (renombrarlo, suscribirlo) y envía a grun (puede darlo de alta)
        self.assertEqual(self.succeeds("repo", "add", "gart", "--short", "g2", cwd=self.gart)["action"], "changed")
        self.pushed += 1
        self.assertEqual(self.succeeds("subscribe", "grun", "--repo", "g2", cwd=self.gart)["action"], "added")
        self.pushed += 1
        self.assertEqual(self.succeeds("repo", "add", "grun", "--short", "gr", cwd=self.gart)["action"], "changed")
        self.pushed += 1
        # Alice, admin: cualquiera
        self.assertEqual(self.succeeds("repo", "add", "acme/new", cwd=self.grun)["action"], "added")
        self.pushed += 1
        self.assertEqual(self.succeeds("subscribe", "new", "--repo", "gr", cwd=self.grun)["action"], "added")
        self.pushed += 1

    def test_reading_only_shows_what_the_email_allows(self):
        mine = self.succeeds("send", "gart", "--type", "otro", "--title", "to gart", cwd=self.grun)["message"]
        self.pushed += 1
        other = self.succeeds("notify", "grun", "--title", "to grun", cwd=self.gart)["message"]
        self.pushed += 1
        # Bob: recibe en gart, y envía de gart a grun (ve lo que él envió)
        self.assertEqual(sorted(i["id"] for i in self.succeeds("inbox", cwd=self.gart)["items"]), [mine])
        self.assertEqual(self.succeeds("show", mine, cwd=self.gart)["id"], mine)
        # Eve (miembro sin permisos): nada
        self.succeeds("members", "add", "eve@example.org", cwd=self.admin)
        self.pushed += 1
        self.as_(self.grun, "eve@example.org")
        self.assertEqual(self.succeeds("inbox", cwd=self.grun)["items"], [])
        self.assertEqual(self.succeeds("list", "--all", cwd=self.grun)["items"], [])
        self.error("unknown_message", "show", mine, cwd=self.grun)
        # Alice (admin acme/*) lo ve todo; check no se filtra
        self.assertEqual(len(self.succeeds("list", "--all", cwd=self.admin)["items"]), 2)
        self.assertEqual(self.succeeds("check", cwd=self.grun)["ok"], True)
        self.assertIn(other, [m["id"] for m in self.succeeds("list", "--all", cwd=self.admin)["items"]])
        self.as_(self.grun, ALICE)

    def test_receiving_only_on_the_origin_of_an_announcement_does_not_show_it(self):
        # Un Anuncio lo ve quien envía desde su Origen o recibe en un Repo suscrito a él: recibir en el Origen no basta.
        self.succeeds("subscribe", "gart", cwd=self.grun)
        self.pushed += 1
        self.as_(self.gart, ALICE)
        announced = self.succeeds("announce", "0.4", "--repo", "gart", cwd=self.gart)["message"]
        self.pushed += 1
        for email, repo in (("carol@example.org", "acme/gart"), ("dan@example.org", "acme/galivelop-grun")):
            self.succeeds("members", "add", email, "--receives", repo, cwd=self.admin)
            self.pushed += 1
        short = ids.short_id("announcement", announced)

        def inbox_text():  # los Anuncios del Buzón solo salen en texto
            code, out, err = self.run_cli("inbox", cwd=self.grun)
            self.assertEqual((code, err), (0, ""), out)
            return out

        self.as_(self.grun, "dan@example.org")  # recibe en grun, suscrito a gart: lo ve
        self.assertIn(short, inbox_text())
        self.assertEqual([i["id"] for i in self.succeeds("list", "--all", cwd=self.grun)["items"]], [announced])
        self.as_(self.grun, "carol@example.org")  # solo recibe en gart, el Origen: no lo ve
        self.assertNotIn(short, inbox_text())
        self.assertEqual(self.succeeds("list", "--all", cwd=self.grun)["items"], [])
        self.error("unknown_message", "show", announced, cwd=self.grun)
        self.as_(self.grun, ALICE)

    def test_inbox_ack_only_acks_what_is_visible(self):
        self.succeeds("send", "gart", "--type", "otro", "--title", "t", cwd=self.grun)
        self.pushed += 1
        self.succeeds("members", "add", "eve@example.org", "--sends", "acme/galivelop-grun:acme/gart", cwd=self.admin)
        self.pushed += 1
        self.as_(self.gart, "eve@example.org")  # ve la petición (envía grun->gart) pero no recibe en gart
        code, out, err = self.run_cli("inbox", "--ack", "--json", cwd=self.gart)
        self.assertEqual((code, err), (0, ""), out)  # no se para con not_permitted: lo que no puede acusar se salta
        self.assertNotIn("not_permitted", out)
        self.assert_no_commit()
        shown = json.loads(out)
        self.assertEqual(shown["ack"]["action"], "unchanged")
        self.assertEqual(shown["ack"]["messages"], [])
        self.assertEqual([i["action"] for i in self.succeeds("inbox", cwd=self.gart)["items"]], ["ack"])
        self.as_(self.gart, BOB)


class ChangeTest(MembersTestCase):
    def setUp(self):
        super().setUp()
        self.activate("--receives", "acme/gart")

    def test_non_admin_cannot_add(self):
        bob = self.as_(self.root / "bobs", BOB) if (self.root / "bobs").exists() else self.fresh(BOB)
        message = self.refusal("not_permitted", "members", "add", "eve@example.org", cwd=bob)
        self.assertIn(f"{BOB} is not an admin", message)
        self.refusal("not_permitted", "members", "remove", ALICE, cwd=bob)

    def fresh(self, email):
        folder = self.root / "bobs"
        git.run("init", "-q", str(folder))
        return self.as_(folder, email)

    def test_set_changes_only_what_is_given_and_is_listed(self):
        document = self.succeeds("members", "set", BOB, "--sends", "acme/gart:acme/*", cwd=self.admin)
        self.pushed += 1
        self.assertEqual(document["action"], "changed")
        self.assertEqual(document["member"], {"admin": False, "receives": ["acme/gart"],
                                              "sends": [{"from": "acme/gart", "to": "acme/*"}]})
        self.succeeds("members", "set", BOB, "--admin", cwd=self.admin)
        self.pushed += 1
        bob = {m["email"]: m for m in self.succeeds("members", "list")["members"]}[BOB]
        self.assertEqual((bob["admin"], bob["receives"]), (True, ["acme/gart"]))
        self.assertEqual(self.succeeds("check")["ok"], True)
        history = json.loads(git.run("show", f"main:{members.path(BOB)}", cwd=self.remote).stdout)["history"]
        self.assertEqual([h["by"] for h in history], [ALICE] * 3)

    def test_set_without_changes(self):
        self.error("usage", "members", "set", BOB, cwd=self.admin)
        document = self.succeeds("members", "set", BOB, "--receives", "acme/gart", cwd=self.admin)
        self.assertEqual((document["action"], document["commit"]), ("unchanged", None))
        self.assert_no_commit()

    def test_remove_then_the_member_is_out(self):
        document = self.succeeds("members", "remove", BOB, cwd=self.admin)
        self.pushed += 1
        self.assertEqual(document["action"], "removed")
        self.assertEqual([m["email"] for m in self.succeeds("members", "list")["members"]], [ALICE])
        self.as_(self.gart, BOB)
        message = self.refusal("not_permitted", "notify", "grun", "--title", "t", cwd=self.gart)
        self.assertIn(f"{BOB} is not a member", message)
        self.assertEqual(self.succeeds("inbox", cwd=self.gart)["items"], [])
        self.error("unknown_member", "members", "remove", BOB, cwd=self.admin)

    def test_duplicate_and_last_admin(self):
        self.assertIn("members set", self.refusal("duplicate", "members", "add", BOB, cwd=self.admin))
        self.assertIn("last admin", self.refusal("not_allowed", "members", "remove", ALICE, cwd=self.admin))
        self.assertIn("last admin", self.refusal("not_allowed", "members", "set", ALICE, "--no-admin",
                                                 cwd=self.admin))

    def test_bad_permissions_are_usage_errors(self):
        self.error("usage", "members", "add", "eve@example.org", "--sends", "nocolon", cwd=self.admin)
        self.error("usage", "members", "add", "eve@example.org", "--receives", "Not A Repo", cwd=self.admin)
        self.error("usage", "members", "add", "not-an-email", cwd=self.admin)
        self.assert_no_commit()

    def test_two_emails_never_share_a_member_file(self):
        self.succeeds("members", "add", "x@y__at__example.org", cwd=self.admin)
        self.pushed += 1
        message = self.refusal("duplicate", "members", "add", "x__at__y@example.org", cwd=self.admin)
        self.assertIn("already belongs to x@y__at__example.org", message)

    def test_emails_that_break_a_windows_checkout_are_refused(self):
        for bad in ("a|b@example.org", "con.x@example.org", "a:b@example.org"):
            message = self.refusal("usage", "members", "add", bad, cwd=self.admin)
            self.assertIn("not a usable email", message, bad)

    def test_an_invalid_git_email_is_reported_as_invalid(self):
        self.as_(self.admin, "dev/ops@example.org")
        message = self.refusal("usage", "members", "add", "eve@example.org", cwd=self.admin)
        self.assertIn("user.email", message)
        self.assertIn("not a valid email", message)
        self.assertNotIn("set it", message)
        self.assertIn("not a valid email", self.refusal("usage", "inbox", cwd=self.admin))
        self.as_(self.admin, ALICE)

    def test_text_output(self):
        code, out, err = self.run_cli("members", "list", cwd=self.admin)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"{ALICE} (admin)", out)
        self.assertIn(f"{BOB}  receives: acme/gart  sends: -", out)


class EmptyListTest(MembersTestCase):
    def test_list_without_members(self):
        self.assertEqual(self.succeeds("members", "list")["members"], [])
        code, out, _ = self.run_cli("members", "list")
        self.assertIn("permissions are off", out)
        self.error("unknown_member", "members", "set", BOB, "--admin", cwd=self.admin)



class UnreadableMemberTest(MembersTestCase):
    """LEV-2: un Miembro ilegible sin ninguno legible cierra los permisos; no los apaga."""

    def plant(self, path, content):
        """Un archivo escrito a mano en el Repo de datos, como el que deja una edición rota."""
        hand = self.root / "hand"
        git.run("clone", "-q", self.remote, str(hand))
        (hand / path).parent.mkdir(parents=True, exist_ok=True)
        (hand / path).write_text(content, encoding="utf-8")
        git.run("add", path, cwd=hand)
        git.run("-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "hand", cwd=hand)
        git.run("push", "-q", "origin", "HEAD:main", cwd=hand)
        self.pushed += 1

    def test_writes_are_refused_reads_show_nothing_and_list_says_why(self):
        self.send()
        path = members.path(ALICE)
        self.plant(path, "{")
        message = self.refusal("not_permitted", "notify", "gart", "--title", "t", cwd=self.grun)
        self.assertIn(f"{path} cannot be read", message)
        self.assertIn(f"{path} cannot be read",
                      self.refusal("not_permitted", "repo", "add", "acme/new", cwd=self.grun))
        self.assertEqual(self.succeeds("inbox", cwd=self.gart)["items"], [])
        self.assertEqual(self.succeeds("list", "--all", cwd=self.gart)["items"], [])
        listed = self.succeeds("members", "list")
        self.assertEqual((listed["active"], listed["members"]), (True, []))
        code, out, _ = self.run_cli("members", "list")
        self.assertIn(f"{path} cannot be read", out)
        self.assertIn("permissions stay closed", out)


    def test_a_member_without_valid_entries_closes_them_too(self):
        # El archivo del admin se borró a mano: queda Bob, dado de alta por él, sin ninguna entrada válida.
        orphan = {"at": "2026-12-05T09:00:00.000Z", "by": ALICE, "admin": False, "receives": ["acme/*"], "sends": []}
        path = members.path(BOB)
        self.plant(path, json.dumps({"kind": "gvsd.member/1", "email": BOB, "history": [orphan]}))
        message = self.refusal("not_permitted", "members", "add", ALICE, cwd=self.admin)
        self.assertIn(f"{path} has no valid entry", message)
        listed = self.succeeds("members", "list")
        self.assertEqual((listed["active"], listed["members"]), (True, []))
        code, out, _ = self.run_cli("members", "list")
        self.assertIn(f"{path} has no valid entry", out)


class ChangeAccessTest(MembersTestCase):
    """Un Cambio de contrato con permisos activos, por la CLI."""

    MESSAGE = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
    SHORT = "C-9g5fav"

    def change(self, *consumers):
        self.hand(self.MESSAGE, "created", "acme/galivelop-grun", {
            "channel": "change", "title": "t", "body": "b", "consumers": list(consumers),
            "contract": {"current": "grun.lock/1", "next": "grun.lock/2", "breaking": True},
            "draft": {"commit": "abc1234", "schema": "s.json"}}, email=ALICE)

    def test_a_consumer_sees_and_acks_and_does_not_withdraw(self):
        self.activate("--receives", "acme/gart")
        self.change("acme/gart")
        self.as_(self.gart, BOB)
        self.assertEqual(self.succeeds("show", self.SHORT, cwd=self.gart)["channel"], "change")
        message = self.refusal("not_permitted", "withdraw", self.SHORT, "--repo", "grun", cwd=self.gart)
        self.assertIn("no puede enviar de acme/galivelop-grun a acme/gart", message)
        self.assertEqual(len(self.succeeds("inbox", "--ack", cwd=self.gart)["ack"]["messages"]), 1)
        self.assertTrue(self.succeeds("check")["ok"])

    def test_who_only_sends_sees_it_and_inbox_ack_skips_it(self):
        self.activate("--sends", "acme/galivelop-grun:acme/gart")
        self.change("acme/gart")
        self.as_(self.gart, BOB)
        document = self.succeeds("inbox", "--ack", cwd=self.gart)
        self.assertEqual((len(document["items"]), document["ack"]["messages"]), (1, []))
        message = self.refusal("not_permitted", "ack", self.SHORT, cwd=self.gart)
        self.assertIn("no puede recibir en acme/gart", message)

    def test_nobody_else_sees_it(self):
        self.activate("--receives", "acme/galivelop-grun")
        self.change("acme/gart")
        self.as_(self.gart, BOB)
        self.assertEqual(self.succeeds("list", "--all", cwd=self.gart)["items"], [])
        self.refusal("unknown_message", "show", self.SHORT, cwd=self.gart)


if __name__ == "__main__":
    unittest.main()
