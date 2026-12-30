import json
import unittest

from gvsd import git, schemas
from tests.test_cli_members import ALICE, BOB, MembersTestCase

FILE = "gvsd-settings.json"


class SettingsTestCase(MembersTestCase):
    def git_show(self, path):
        return json.loads(git.run("show", f"main:{path}", cwd=self.remote).stdout)

    def shown(self, cwd=None):
        document = self.succeeds("settings", cwd=cwd or self.admin)
        return document["idle_days"], document["default"]

    def change(self, days, cwd=None):
        document = self.succeeds("settings", "--idle-days", str(days), cwd=cwd or self.admin)
        self.assert_one_commit()
        return document

    def plant_settings(self, content):
        self.seed({FILE: content}, mark=False)
        self.pushed = self.commits()


class ShowAndChangeTest(SettingsTestCase):
    def test_default_is_seven_and_init_does_not_create_the_file(self):
        self.assertEqual(self.shown(), (7, True))
        self.assertNotIn(FILE, self.remote_files())
        self.assert_no_commit()
        code, out, err = self.run_cli("settings", cwd=self.admin)
        self.assertEqual((code, out, err), (0, "gvsd: idle days: 7 (default)\n", ""))

    def test_change_and_read_back_without_touching_the_mark(self):
        mark = self.git_show("gvsd-data.json")
        document = self.change(30)
        self.assertEqual((document["idle_days"], document["default"], document["action"]), (30, False, "changed"))
        self.assertEqual(self.shown(), (30, False))
        self.assertEqual(self.git_show(FILE), {"kind": "gvsd.settings/1", "idle_days": 30})
        self.assertEqual(schemas.validate(self.git_show(FILE)), [])
        self.assertEqual(self.git_show("gvsd-data.json"), mark)
        self.assertTrue(self.succeeds("check")["ok"])
        code, out, _ = self.run_cli("settings", cwd=self.admin)
        self.assertEqual((code, out), (0, "gvsd: idle days: 30\n"))

    def test_same_value_makes_no_commit_but_writing_the_default_does(self):
        self.change(7)  # explícito: se escribe
        self.assertEqual(self.shown(), (7, False))
        document = self.succeeds("settings", "--idle-days", "7", cwd=self.admin)
        self.assertEqual((document["action"], document["commit"]), ("unchanged", None))
        self.assert_no_commit()

    def test_limits(self):
        for days in (1, 365):
            self.change(days)
            self.assertEqual(self.shown(), (days, False))
        for days in ("0", "366", "-1", "7.5", "true", "x"):
            with self.subTest(days=days):
                message = self.refusal("usage", "settings", f"--idle-days={days}", cwd=self.admin)
                self.assertRegex(message, "idle.days")
        self.assertEqual(self.shown(), (365, False))

    def test_no_refresh_does_not_go_with_a_change(self):
        message = self.refusal("usage", "settings", "--idle-days", "3", "--no-refresh", cwd=self.admin)
        self.assertIn("--no-refresh", message)


class PermissionsTest(SettingsTestCase):
    def test_only_an_admin_changes_it_once_permissions_are_on(self):
        self.activate("--receives", "acme/gart")
        bob = self.as_(self.gart, BOB)
        message = self.refusal("not_permitted", "settings", "--idle-days", "3", cwd=bob)
        self.assertIn(f"{BOB} is not an admin", message)
        self.assertEqual(self.shown(bob), (7, True))  # leer sí
        self.change(3)
        self.assertEqual(self.shown(bob), (3, False))
        # el mismo valor, de quien no es admin: tampoco
        self.assertIn(BOB, self.refusal("not_permitted", "settings", "--idle-days", "3", cwd=bob))

    def test_without_email_is_no_email(self):
        self.activate()
        self.as_(self.admin, None)
        self.refusal("no_email", "settings", "--idle-days", "3", cwd=self.admin)


class BrokenFileTest(SettingsTestCase):
    def test_an_integer_written_as_float_is_shown_as_integer(self):
        self.plant_settings({"kind": "gvsd.settings/1", "idle_days": 3.0})
        self.assertIn('"idle_days": 3,', self.run_cli("settings", "--json", cwd=self.admin)[1])

    def test_broken_file_gives_seven_a_problem_and_is_rewritten(self):
        good = {"kind": "gvsd.settings/1", "idle_days": 3}
        cases = (("{", "bad_json"), (dict(good, idle_days=True), "invalid"), (dict(good, idle_days=0), "invalid"),
                 (dict(good, extra=1), "invalid"))
        message = self.send()["message"]
        self.pushed = self.commits()
        for content, reason in cases:
            with self.subTest(content=content):
                self.plant_settings(content)
                self.assertEqual(self.shown(), (7, True))
                code, out, _ = self.run_cli("check", "--json")
                self.assertEqual(code, 1, out)
                self.assertEqual([(p["path"], p["code"]) for p in json.loads(out)["problems"]], [(FILE, reason)])
                self.assertEqual(self.succeeds("show", message)["id"], message)
                self.assertEqual(len(self.succeeds("inbox", cwd=self.gart)["items"]), 1)
                self.change(12)
                self.assertEqual(self.shown(), (12, False))
                self.assertTrue(self.succeeds("check")["ok"])


if __name__ == "__main__":
    unittest.main()
