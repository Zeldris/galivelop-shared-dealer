import json
import unittest
from pathlib import Path
from unittest import mock

from gvsd import delivery, git
from gvsd.errors import GvsdError
from tests import test_datarepo as base
from tests.test_versions import announcement, hanging, snapshot

REPO = "acme/gart"
ORIGIN = "https://github.com/acme/gart"


class ParseTest(unittest.TestCase):
    def test_one_delivery_is_parsed(self):
        self.assertEqual(delivery.parse("ABCDEF1", None, None), {"commit": "abcdef1"})
        self.assertEqual(delivery.parse(None, " 0.4 ", None), {"version": "0.4"})
        self.assertEqual(delivery.parse(None, None, "./docs\\a.md"), {"file": "docs/a.md"})

    def test_not_exactly_one_or_a_bad_value_is_a_usage_error(self):
        cases = [((None, None, None), "exactly one"), (("abcdef1", "0.4", None), "exactly one"),
                 (("HEAD", None, None), "commit id"), (("abc", None, None), "commit id"),
                 (("--all", None, None), "commit id"), ((None, "v0.4", None), "version"),
                 ((None, "0.4-rc", None), "version"), ((None, None, "../x"), "relative"),
                 ((None, None, "/etc/passwd"), "relative"), ((None, None, "a/../b"), "relative"),
                 ((None, None, "C:/x"), "relative"), ((None, None, " "), "relative")]
        for args, text in cases:
            with self.subTest(args=args), self.assertRaises(GvsdError) as raised:
                delivery.parse(*args)
            self.assertEqual(raised.exception.code, "usage")
            self.assertIn(text, raised.exception.message)


class CheckerTest(base.DataRepoTestCase):
    """Un checkout de `acme/gart` cuyo `origin` es de GitHub pero git lo lleva a un remoto local (`insteadOf`)."""

    def setUp(self):
        super().setUp()
        self.code = self.bare("code.git")
        self.work = self.root / "work"
        git.run("init", "-q", "-b", "main", str(self.work))
        git.run("remote", "add", "origin", ORIGIN, cwd=self.work)
        git.run("config", f"url.{self.code}.insteadOf", ORIGIN, cwd=self.work)
        git.run("config", "user.name", "t", cwd=self.work)
        git.run("config", "user.email", "t@invalid", cwd=self.work)
        self.warnings = []
        self.pushed = self.commit("pushed.txt")
        git.run("push", "-q", "origin", "main", cwd=self.work)
        self.local = self.commit("local.txt")  # solo en local

    def commit(self, name):
        (self.work / name).write_text(name)
        git.run("add", name, cwd=self.work)
        git.run("commit", "-q", "-m", name, cwd=self.work)
        return git.run("rev-parse", "HEAD", cwd=self.work).stdout.strip()

    def check(self, **given):
        wanted = delivery.parse(given.get("commit"), given.get("version"), given.get("file"))
        return delivery.Checker(wanted, self.work, self.warnings.append)(REPO, snapshot([]))

    def refuses(self, code, **given):
        with self.assertRaises(GvsdError) as raised:
            self.check(**given)
        self.assertEqual(raised.exception.code, code, raised.exception.message)
        return raised.exception.message

    def test_a_pushed_commit_gives_the_full_id_from_an_abbreviation(self):
        self.assertEqual(self.check(commit=self.pushed[:7]), {"commit": self.pushed})
        self.assertEqual(self.check(commit=self.pushed), {"commit": self.pushed})

    def test_a_commit_only_in_local_is_not_pushed(self):
        self.assertIn("not on any branch of origin", self.refuses("not_pushed", commit=self.local))
        self.assertIn("not a commit", self.refuses("not_pushed", commit="deadbeef"))

    def test_a_commit_on_another_remote_branch_counts(self):
        git.run("push", "-q", "origin", f"{self.local}:refs/heads/topic", cwd=self.work)
        self.assertEqual(self.check(commit=self.local), {"commit": self.local})

    def test_a_commit_only_on_a_remote_branch_deleted_in_origin_is_not_pushed(self):
        git.run("push", "-q", "origin", f"{self.local}:refs/heads/topic", cwd=self.work)
        self.assertEqual(self.check(commit=self.local), {"commit": self.local})
        git.run(f"--git-dir={self.code}", "update-ref", "-d", "refs/heads/topic")
        self.assertIn("not on any branch of origin", self.refuses("not_pushed", commit=self.local))

    def test_a_ref_named_like_hex_is_not_taken_for_an_abbreviated_commit(self):
        name = next(h for h in ("cafe", "beef", "dead", "face") if not self.pushed.startswith(h))
        git.run("tag", name, self.pushed, cwd=self.work)
        message = self.refuses("usage", commit=name)
        self.assertIn("full commit id", message)
        self.assertEqual(self.check(commit=self.pushed[:7]), {"commit": self.pushed})
        self.assertEqual(self.check(commit=self.pushed[:7].upper()), {"commit": self.pushed})

    def test_a_file_of_the_default_branch_of_the_remote(self):
        self.assertEqual(self.check(file="pushed.txt"), {"file": "pushed.txt"})
        self.assertIn("local.txt", self.refuses("not_pushed", file="local.txt"))
        self.refuses("not_pushed", file="missing.txt")

    def test_a_version_is_not_checked_and_warns_once_when_not_announced(self):
        checker = delivery.Checker({"version": "0.4"}, self.root, self.warnings.append)
        self.assertEqual(checker(REPO, snapshot([])), {"version": "0.4"})
        self.assertEqual(checker(REPO, snapshot([])), {"version": "0.4"})
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("has not announced version 0.4", self.warnings[0])
        delivery.Checker({"version": "0.4.0"}, self.root, self.warnings.append)(REPO, snapshot([announcement(REPO, "0.4")]))
        self.assertEqual(len(self.warnings), 1)

    def refuses_other(self):
        with self.assertRaises(GvsdError) as raised:
            delivery.Checker({"commit": self.pushed}, self.work, self.warnings.append)("acme/other", snapshot([]))
        return raised.exception.message

    def test_the_folder_has_to_be_a_checkout_of_the_acting_repo(self):
        wanted = delivery.parse(self.pushed[:7], None, None)
        for cwd in (self.work, self.root):
            with self.subTest(cwd=cwd), self.assertRaises(GvsdError) as raised:
                delivery.Checker(wanted, cwd, self.warnings.append)("acme/other", snapshot([]))
            self.assertEqual(raised.exception.code, "not_in_repo")
        self.assertIn("checkout of acme/gart", self.refuses_other())

    def test_a_fetch_that_fails_is_not_pushed_and_one_that_times_out_is_a_network_error(self):
        failed = git.GitResult(128, "", "fatal: unable to access")
        with mock.patch("gvsd.delivery._remote", return_value=failed):
            self.assertIn("unable to access", self.refuses("not_pushed", commit=self.pushed))
        with hanging("fetch") as launched:
            self.assertIn("timed out", self.refuses("network", commit=self.pushed))
        self.assertTrue(any("fetch" in command for command in launched))


class SelectionTest(unittest.TestCase):
    def parse(self, *args, commit=True):
        return delivery.parse_selection(*args, commit)

    def test_nothing_given_is_an_empty_selection(self):
        self.assertFalse(self.parse([], [], [], [], commit=False).given)

    def test_paths_keys_and_the_first_equals(self):
        selection = self.parse(["./e\\a/"], ["73=e/a=b.svg"], ["74=e/"], ["75"])
        self.assertEqual(selection.files, ("e/a",))
        self.assertEqual(selection.pieces, (("73", "e/a=b.svg", False), ("74", "e", True)))
        self.assertEqual(selection.piece_keys(), {"73": "e/a=b.svg", "74": "e"})

    def test_usage_errors(self):
        cases = [(([], ["73=e"], [], []), False, "need --commit"), ((["e"], [], [], ["73"]), False, "need --commit"),
                 (([], [], [], ["73"]), True, "--without needs"), (([], ["e"], [], []), True, "no key before"),
                 (([], [], ["=e"], []), True, "no key before"), (([], ["73="], [], []), True, "relative"),
                 ((["../e"], [], [], []), True, "relative")]
        for args, commit, text in cases:
            with self.subTest(args=args), self.assertRaises(GvsdError) as raised:
                delivery.parse_selection(*args, commit)
            self.assertEqual(raised.exception.code, "usage")
            self.assertIn(text, raised.exception.message)


class MaxFilesTest(unittest.TestCase):
    def test_the_limit_is_the_max_items_of_files_in_both_schemas(self):
        folder = Path(delivery.__file__).parent / "schemas"
        for name in ("gvsd.event.1.schema.json", "gvsd.message.1.schema.json"):
            with self.subTest(schema=name):
                schema = json.loads((folder / name).read_text(encoding="utf-8"))
                self.assertEqual(schema["$defs"]["files"]["maxItems"], delivery.MAX_FILES)


if __name__ == "__main__":
    unittest.main()
