import json
import unittest
from pathlib import Path

import gvsd
from gvsd import skillsinstall as skills
from tests import test_cli as base

MARK = f"<!-- gvsd-skill: version={gvsd.__version__} -->"
NAMES = ["gvsd-inbox", "gvsd-send"]


class SkillsTestCase(base.CliTestCase):
    def setUp(self):
        super().setUp()
        self.target = self.root / "project"
        self.target.mkdir()

    def path(self, name):
        return self.target / ".claude" / "skills" / name / "SKILL.md"

    def install(self, *extra):
        return self.succeeds("skills", "install", "--target", str(self.target), *extra)


class PackagedTest(unittest.TestCase):
    def test_packaged_skills_have_name_and_description(self):
        found = skills.packaged()
        self.assertEqual(sorted(found), NAMES)
        for name, text in found.items():
            lines = text.splitlines()
            self.assertEqual(lines[0], "---")
            self.assertIn(f"name: {name}", lines[1:3])
            self.assertTrue(any(line.startswith("description: ") for line in lines[1:4]))

    def test_mark_goes_right_after_the_frontmatter(self):
        lines = skills.stamped(skills.packaged()["gvsd-send"], "9.9.9").splitlines()
        self.assertEqual(lines[3], "---")
        self.assertEqual(lines[4], "<!-- gvsd-skill: version=9.9.9 -->")

    def test_mark_goes_after_an_empty_frontmatter(self):
        text = skills.stamped("---\n---\nbody\n---\n", "9.9.9")
        self.assertEqual(text, "---\n---\n<!-- gvsd-skill: version=9.9.9 -->\nbody\n---\n")


class InstallTest(SkillsTestCase):
    def test_installed_then_unchanged(self):
        document = self.install()
        self.assertEqual(document["ok"], True)
        self.assertEqual([(s["name"], s["result"]) for s in document["skills"]],
                         [(name, "installed") for name in NAMES])
        for item in document["skills"]:
            self.assertEqual(item["path"], str(self.path(item["name"])))
            self.assertIn(MARK, self.path(item["name"]).read_text().splitlines())
        again = self.install()
        self.assertEqual({s["result"] for s in again["skills"]}, {"unchanged"})

    def test_updated_when_gvsd_wrote_another_version_or_content(self):
        self.install()
        send, inbox = self.path("gvsd-send"), self.path("gvsd-inbox")
        send.write_text(send.read_text().replace(MARK, "<!-- gvsd-skill: version=0.0.1 -->"))
        inbox.write_text(inbox.read_text() + "edited by hand\n")
        results = {s["name"]: s["result"] for s in self.install()["skills"]}
        self.assertEqual(results, {"gvsd-inbox": "updated", "gvsd-send": "updated"})
        self.assertIn(MARK, send.read_text())
        self.assertNotIn("edited by hand", inbox.read_text())

    def test_text_output_says_where_the_previous_copy_is(self):
        self.install()
        inbox = self.path("gvsd-inbox")
        inbox.write_text(inbox.read_text() + "edited by hand\n")
        code, out, err = self.run_cli("skills", "install", "--target", str(self.target))
        self.assertEqual(code, 0, err)
        self.assertIn(f"; previous copy in {inbox.with_name('SKILL.md.bak')}", out + err)

    def test_a_hand_edited_skill_is_backed_up_before_it_is_rewritten(self):
        self.install()
        inbox = self.path("gvsd-inbox")
        copy = inbox.with_name("SKILL.md.bak")
        original = inbox.read_text()
        for number, edit in enumerate(("first edit\n", "second edit\n")):
            inbox.write_text(original + edit)
            item = self.install()["skills"][0]
            kept = inbox.with_name("SKILL.md.bak.1") if number else copy
            self.assertEqual((item["result"], item["backup"]), ("updated", str(kept)))
            self.assertEqual(kept.read_text(), original + edit)
            self.assertEqual(inbox.read_text(), original)
        self.assertEqual(copy.read_text(), original + "first edit\n")

    def test_a_skill_written_by_a_newer_gvsd_is_not_rewritten(self):
        self.install()
        send = self.path("gvsd-send")
        later = send.read_text().replace(MARK, "<!-- gvsd-skill: version=999.0 -->") + "from the future\n"
        send.write_text(later)
        results = {s["name"]: s["result"] for s in self.install()["skills"]}
        self.assertEqual(results, {"gvsd-inbox": "unchanged", "gvsd-send": "newer"})
        self.assertEqual(send.read_text(), later)
        self.assertFalse(send.with_name("SKILL.md.bak").exists())

    def test_versions_are_compared_as_numbers(self):
        skills.install(self.target, "0.10.0")
        self.assertEqual({s["result"] for s in skills.install(self.target, "0.9.0")}, {"newer"})
        later = skills.install(self.target, "0.11.0")
        self.assertEqual({s["result"] for s in later}, {"updated"})
        # Solo cambió la versión de la marca: no hace falta copia.
        self.assertFalse(any("backup" in item for item in later))

    def test_prereleases_are_ordered_before_their_release(self):
        for marked, ours in (("0.3.0", "0.2.0a1"), ("0.3.0a1", "0.2.0")):
            with self.subTest(marked=marked, ours=ours):
                skills.install(self.target, marked)
                self.assertEqual({s["result"] for s in skills.install(self.target, ours)}, {"newer"})
                for name in NAMES:
                    self.path(name).unlink()
        order = ["0.2.0.dev1", "0.2.0a2", "0.2.0a10", "0.2.0b1", "0.2.0rc1", "0.2.0"]
        for earlier, later in zip(order, order[1:]):
            with self.subTest(earlier=earlier, later=later):
                skills.install(self.target, later)
                self.assertEqual({s["result"] for s in skills.install(self.target, earlier)}, {"newer"})
                for name in NAMES:
                    self.path(name).unlink()
                skills.install(self.target, earlier)
                self.assertEqual({s["result"] for s in skills.install(self.target, later)}, {"updated"})
                for name in NAMES:
                    self.path(name).unlink()

    def test_conflict_leaves_everything_alone(self):
        own = self.path("gvsd-send")
        own.parent.mkdir(parents=True)
        own.write_text("mine\n")
        message = self.error("conflict", "skills", "install", "--target", str(self.target))
        self.assertIn(str(own), message)
        self.assertEqual(own.read_text(), "mine\n")
        self.assertFalse(self.path("gvsd-inbox").exists())

    def test_a_file_where_a_skill_folder_goes_is_conflict_and_nothing_is_written(self):
        folder = self.path("gvsd-send").parent
        folder.parent.mkdir(parents=True)
        folder.write_text("a plain file\n")
        message = self.error("conflict", "skills", "install", "--target", str(self.target))
        self.assertIn(str(self.path("gvsd-send")), message)
        self.assertEqual(folder.read_text(), "a plain file\n")
        self.assertFalse(self.path("gvsd-inbox").exists())

    def test_a_folder_where_skill_md_goes_is_conflict_and_nothing_is_written(self):
        self.path("gvsd-send").mkdir(parents=True)
        message = self.error("conflict", "skills", "install", "--target", str(self.target))
        self.assertIn(str(self.path("gvsd-send")), message)
        self.assertTrue(self.path("gvsd-send").is_dir())
        self.assertFalse(self.path("gvsd-inbox").exists())

    def test_target_that_does_not_exist_or_is_not_a_folder_is_usage(self):
        missing = self.target / "nope" / "deeper"
        message = self.error("usage", "skills", "install", "--target", str(missing))
        self.assertIn("not an existing folder", message)
        self.assertFalse((self.target / "nope").exists())
        plain = self.target / "file"
        plain.write_text("x")
        message = self.error("usage", "skills", "install", "--target", str(plain))
        self.assertIn("not an existing folder", message)
        self.assertEqual(plain.read_text(), "x")

    def test_text_output_and_no_data_repo_needed(self):
        code, out, err = self.run_cli("skills", "install", "--target", str(self.target))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[0], f"gvsd: skill gvsd-inbox: installed ({self.path('gvsd-inbox')})")

    def test_default_target_is_the_root_of_the_checkout(self):
        from gvsd import git
        git.run("init", "-q", str(self.target))
        inner = self.target / "a" / "b"
        inner.mkdir(parents=True)
        document = self.succeeds("skills", "install", cwd=inner)
        self.assertEqual(Path(document["skills"][0]["path"]).resolve(), self.path("gvsd-inbox").resolve())

    def test_outside_a_checkout_without_target_is_usage(self):
        message = self.error("usage", "skills", "install", cwd=self.target)
        self.assertIn("--target", message)
        self.assertFalse((self.target / ".claude").exists())


if __name__ == "__main__":
    unittest.main()


class NamedOrdersExistTest(unittest.TestCase):
    """Cada orden y opción de `gvsd` que nombran las skills existe en su `--help`."""

    SUBCOMMANDS = {"consumes", "skills", "repo", "members"}

    def test_orders_and_flags_named_in_skills_exist(self):
        import re
        import subprocess
        import sys

        helps = {}

        def help_of(words):
            if words not in helps:
                run = subprocess.run([sys.executable, "-B", "-m", "gvsd", *words, "--help"],
                                     capture_output=True, text=True)
                helps[words] = run.stdout if run.returncode == 0 else None
            return helps[words]

        for name in NAMES:
            text = (Path(skills.__file__).parent / "skills" / name / "SKILL.md").read_text()
            for span in re.findall(r"`(gvsd [^`]+)`", text):
                words = span.split()[1:]
                if not words or words[0].startswith(("<", "-")):
                    continue
                order = tuple(words[:2]) if words[0] in self.SUBCOMMANDS else (words[0],)
                with self.subTest(skill=name, span=span):
                    found = help_of(order)
                    self.assertIsNotNone(found, f"`gvsd {' '.join(order)}` no existe")
                    for flag in re.findall(r"(?<![\w-])--[a-z][a-z-]*", span):
                        self.assertIn(flag, found, f"{flag} no está en `gvsd {' '.join(order)} --help`")
