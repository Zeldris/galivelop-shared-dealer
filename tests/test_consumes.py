"""Los Consumos (CTR-1): `gvsd.consumes/1`, su lectura y escritura y `gvsd consumes add|remove|list|scan`."""

import io
import json
import os
import shlex
import subprocess
import unittest
from unittest import mock

from gvsd import cli, consumes, core, git, schemas
from gvsd.datarepo import Write
from tests import test_datarepo
from tests.test_cli_members import ALICE, BOB, MembersTestCase
from tests.test_cli_messages import MessagesTestCase

AT = "2026-12-05T15:32:07.123Z"
LOCK = "grun.lock/1"
OWNERS = {"grun": "galivelop-runtime", "gworld": "galivelop-worlds", "gvsd": "galivelop-shared-dealer",
          "gart": "galivelop-artifacts", "oi": "galivelop-client-catcher"}


def document(repo="acme/galivelop-grun", *contracts):
    return {"kind": "gvsd.consumes/1", "repo": repo, "contracts": [{"id": c, "added": AT} for c in contracts]}


class FormTest(unittest.TestCase):
    def test_the_schema_demands_what_the_design_says(self):
        good = document("acme/x", LOCK)
        self.assertEqual(schemas.validate(good), [])
        good["contracts"][0]["where"] = "app/lock.py"
        self.assertEqual(schemas.validate(good), [])
        for name, change in {
                "extra field": lambda d: d.update(more=1),
                "no repo": lambda d: d.pop("repo"),
                "id not an id": lambda d: d["contracts"][0].update(id="grun.lock"),
                "id with version 01": lambda d: d["contracts"][0].update(id="grun.lock/01"),
                "empty where": lambda d: d["contracts"][0].update(where=""),
                "no added": lambda d: d["contracts"][0].pop("added"),
                "extra in contract": lambda d: d["contracts"][0].update(x=1)}.items():
            with self.subTest(name):
                bad = json.loads(json.dumps(good))
                change(bad)
                self.assertNotEqual(schemas.validate(bad), [])

    def test_ids(self):
        self.assertEqual(consumes.parse_id("gvoice.pack/0"), "gvoice.pack/0")
        for text in ("grun.lock", "GRUN.lock/1", "grun.lock/01", "grun/1", "grun.lock/1\n", " grun.lock/1", ""):
            with self.subTest(text=text), self.assertRaises(Exception) as caught:
                consumes.parse_id(text)
            self.assertEqual(caught.exception.code, "usage")

    def test_path_is_the_one_of_repos_and_windows_safe(self):
        self.assertEqual(consumes.path("Acme/Galivelop-Grun"), "consumes/acme__galivelop-grun.json")
        with self.assertRaises(ValueError):
            consumes.path("not a repo")

    def test_own_namespace_compares_the_repo_name_only(self):
        self.assertTrue(consumes.is_own("grun.lock/1", "other/galivelop-runtime", OWNERS))
        self.assertFalse(consumes.is_own("grun.lock/1", "acme/galivelop-worlds", OWNERS))
        self.assertFalse(consumes.is_own("zzz.x/1", "acme/galivelop-worlds", OWNERS))
        self.assertEqual(consumes.namespaces()["grun"], "galivelop-runtime")  # la tabla de gart, sin `owner/`


class ReadWriteTest(test_datarepo.DataRepoTestCase):
    PATH = "consumes/acme__galivelop-grun.json"

    def test_a_data_repo_without_consumes_reads_the_same(self):
        self.assertEqual(self.ready().read().consumes, {})

    def test_read_and_rewrite(self):
        repo = self.ready()
        doc = document("acme/galivelop-grun", LOCK)
        repo.write(lambda snapshot: Write({self.PATH: doc}, "consumes add"))
        self.assertEqual(repo.read().consumes, {"acme/galivelop-grun": doc})
        repo.write(lambda snapshot: Write({self.PATH: document("acme/galivelop-grun")}, "consumes remove"))
        self.assertEqual(repo.read().consumes["acme/galivelop-grun"]["contracts"], [])

    def test_a_bad_file_in_consumes_is_a_problem_and_does_not_hide_the_rest(self):
        good = document("acme/b", LOCK)
        self.seed({"consumes/acme__a.json": "{", "consumes/acme__b.json": good,
                   "consumes/acme__c.json": document("acme/c", "grun.lock"), "consumes/other.json": good,
                   "consumes/acme__d.json": {**document("acme/d", LOCK), "contracts": [
                       {"id": LOCK, "added": "2026-13-05T15:32:07.123Z"}]},
                   "consumes/acme__e.json": document("acme/e", LOCK, LOCK), "consumes/x/y.json": good,
                   "consumes/readme.txt": "x", "repos/acme__b.json": test_datarepo.repo_doc("acme/b", "b")})
        snapshot = self.open().read()
        self.assertEqual(list(snapshot.consumes), ["acme/b"])
        self.assertEqual(list(snapshot.repos), ["acme/b"])
        self.assertEqual(dict(snapshot.problems), {
            "consumes/acme__a.json": "bad_json", "consumes/acme__c.json": "invalid",
            "consumes/other.json": "misplaced", "consumes/acme__d.json": "invalid",
            "consumes/acme__e.json": "invalid", "consumes/x/y.json": "unknown_file",
            "consumes/readme.txt": "unknown_file"})

    def test_an_unreadable_file_is_not_rewritten(self):
        self.seed({self.PATH: "{"})
        message = self.fails("bad_write", self.open().write, lambda snapshot: Write(
            {self.PATH: document("acme/galivelop-grun", LOCK)}, "x"))
        self.assertIn("bad_json", message)

    def test_write_rules(self):
        repo = self.ready()
        for path, doc, reason in (
                ("consumes/other.json", document("acme/x", LOCK), "does not match its document"),
                (self.PATH, document("acme/x", LOCK), "does not match its document"),
                (self.PATH, document("acme/galivelop-grun", LOCK, LOCK), "declared twice"),
                (self.PATH, {"kind": "gvsd.consumes/1", "repo": "acme/galivelop-grun"}, "not a valid")):
            with self.subTest(path=path, reason=reason):
                self.assertIn(reason, self.fails("bad_write", repo.write, lambda snapshot: Write({path: doc}, "x")))

    def test_names_that_differ_only_in_case_are_refused(self):
        self.seed({"consumes/ACME__galivelop-grun.json": document("ACME/galivelop-grun", LOCK)})
        snapshot = self.open().read()
        self.assertEqual(snapshot.consumes, {})
        self.assertEqual(dict(snapshot.problems), {"consumes/ACME__galivelop-grun.json": "invalid"})

    def test_a_rejected_push_keeps_both_declarations(self):
        repo, other = self.ready("a"), self.open("b")
        seen = []

        def declare(contract):
            def op(snapshot):
                current = snapshot.consumes.get("acme/galivelop-grun")
                found = [e["id"] for e in current["contracts"]] if current else []
                return Write({self.PATH: document("acme/galivelop-grun", *sorted({*found, contract}))}, "add")
            return op

        def mine(snapshot):
            seen.append(snapshot.consumes.get("acme/galivelop-grun"))
            if len(seen) == 1:
                other.write(declare("gworld.pack/1"))
            return declare(LOCK)(snapshot)

        self.assertEqual(repo.write(mine).attempts, 2)
        self.assertEqual([e["id"] for e in repo.read().consumes["acme/galivelop-grun"]["contracts"]],
                         [LOCK, "gworld.pack/1"])


class ConsumesCli(MessagesTestCase):
    """`grun` (acme/galivelop-grun) es el Repo que actúa; `gart` el otro."""

    def declared(self, repo="acme/galivelop-grun"):
        out = git.run("show", f"main:{consumes.path(repo)}", cwd=self.remote, check=False)
        return json.loads(out.stdout) if out.returncode == 0 else None

    def add(self, *args, cwd=None):
        document = self.succeeds("consumes", "add", *args, cwd=cwd or self.grun)
        return document


class AddRemoveTest(ConsumesCli):
    def test_add_writes_one_commit_and_the_file_is_valid(self):
        result = self.add(LOCK, "--where", "app/lock.py")
        self.assert_one_commit()
        self.assertEqual({k: result[k] for k in ("repo", "action", "changed", "unchanged", "contracts")},
                         {"repo": "acme/galivelop-grun", "action": "added", "changed": [LOCK], "unchanged": [],
                          "contracts": [LOCK]})
        stored = self.declared()
        self.assertEqual(schemas.validate(stored), [])
        self.assertEqual([(c["id"], c["where"]) for c in stored["contracts"]], [(LOCK, "app/lock.py")])
        self.assertIsNotNone(core.parse_instant(stored["contracts"][0]["added"]))
        self.assertEqual(self.succeeds("check")["ok"], True)

    def test_declaring_the_same_twice_writes_nothing(self):
        self.add(LOCK, "--where", "a.py")
        self.pushed = self.commits()
        for args in ((LOCK,), (LOCK, "--where", "a.py")):
            result = self.add(*args)
            self.assertEqual((result["action"], result["commit"], result["unchanged"]), ("unchanged", None, [LOCK]))
            self.assert_no_commit()

    def test_another_where_changes_it_and_keeps_added(self):
        self.add(LOCK, "--where", "a.py")
        before = self.declared()["contracts"][0]
        self.assertEqual(self.add(LOCK, "--where", "b.py")["changed"], [LOCK])
        after = self.declared()["contracts"][0]
        self.assertEqual((after["where"], after["added"]), ("b.py", before["added"]))

    def test_several_at_once_sorted_and_without_repeats(self):
        result = self.add("gworld.pack/1", LOCK, LOCK)
        self.assertEqual(result["changed"], ["gworld.pack/1", LOCK])
        self.assertEqual([c["id"] for c in self.declared()["contracts"]], [LOCK, "gworld.pack/1"])
        self.assertEqual(self.add(LOCK, "oi.x/2")["unchanged"], [LOCK])

    def test_malformed_ids_are_usage_and_nothing_is_written(self):
        for text in ("grun.lock", "grun.lock/01", "Grun.lock/1", "x"):
            with self.subTest(text=text):
                self.assertIn(repr(text), self.error("usage", "consumes", "add", text, cwd=self.grun))
                self.assert_no_commit()

    def test_an_id_of_the_acting_repo_is_not_allowed(self):
        self.succeeds("repo", "add", "acme/galivelop-runtime")
        self.pushed = self.commits()
        message = self.error("not_allowed", "consumes", "add", "grun.lock/1", "--repo", "acme/galivelop-runtime",
                             cwd=self.grun)
        self.assertIn("grun.lock/1", message)
        self.assert_no_commit()
        # con otro dueño del mismo nombre de Repo también: la tabla guarda solo el nombre
        self.succeeds("repo", "add", "someone/galivelop-runtime", "--short", "rt2")
        self.pushed = self.commits()
        self.error("not_allowed", "consumes", "add", "grun.lock/1", "gworld.pack/1", "--repo", "rt2", cwd=self.grun)
        self.assert_no_commit()

    def test_the_acting_repo_must_be_registered(self):
        message = self.error("unknown_repo", "consumes", "add", LOCK, "--repo", "acme/nope", cwd=self.grun)
        self.assertIn("gvsd repo add acme/nope", message)

    def test_a_namespace_that_is_not_in_the_table_is_accepted(self):
        self.assertEqual(self.add("zzz.thing/3")["changed"], ["zzz.thing/3"])

    def test_remove(self):
        self.add(LOCK, "gworld.pack/1")
        self.pushed = self.commits()
        result = self.succeeds("consumes", "remove", LOCK, "oi.nope/1", cwd=self.grun)
        self.assertEqual((result["action"], result["changed"], result["unchanged"], result["contracts"]),
                         ("removed", [LOCK], ["oi.nope/1"], ["gworld.pack/1"]))
        self.assert_one_commit()
        gone = self.succeeds("consumes", "remove", LOCK, cwd=self.grun)
        self.assertEqual((gone["action"], gone["commit"]), ("unchanged", None))
        self.assert_no_commit()
        self.succeeds("consumes", "remove", "gworld.pack/1", cwd=self.grun)
        self.assertEqual(self.declared()["contracts"], [])  # el archivo queda, vacío

    def test_remove_without_a_file_writes_nothing(self):
        result = self.succeeds("consumes", "remove", LOCK, cwd=self.grun)
        self.assertEqual((result["action"], result["contracts"]), ("unchanged", []))
        self.assert_no_commit()

    def test_where_is_not_empty(self):
        self.assertIn("empty", self.error("usage", "consumes", "add", LOCK, "--where", "  ", cwd=self.grun))

    def test_text_output(self):
        code, out, err = self.run_cli("consumes", "add", LOCK, cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("acme/galivelop-grun now consumes grun.lock/1 (commit ", out)
        code, out, _ = self.run_cli("consumes", "add", LOCK, cwd=self.grun)
        self.assertIn("already declares grun.lock/1: nothing written", out)


class ListTest(ConsumesCli):
    def test_list_and_filter(self):
        empty = self.succeeds("consumes", "list")
        self.assertEqual(empty["consumes"], [])
        self.assertIn("nothing declared", self.run_cli("consumes", "list")[1])
        self.add(LOCK, "--where", "a.py")
        self.add("gworld.pack/1")
        self.add(LOCK, "--repo", "acme/gart")
        listed = self.succeeds("consumes", "list")
        self.assertEqual(schemas.validate(listed), [])
        self.assertEqual([(e["repo"], [c["id"] for c in e["contracts"]]) for e in listed["consumes"]],
                         [("acme/galivelop-grun", [LOCK, "gworld.pack/1"]), ("acme/gart", [LOCK])])
        only = self.succeeds("consumes", "list", "--contract", LOCK)
        self.assertEqual(schemas.validate(only), [])
        self.assertEqual([(e["repo"], [c["id"] for c in e["contracts"]]) for e in only["consumes"]],
                         [("acme/galivelop-grun", [LOCK]), ("acme/gart", [LOCK])])
        self.assertEqual(self.succeeds("consumes", "list", "--contract", "oi.x/1")["consumes"], [])
        self.assertIn("acme/galivelop-grun  grun.lock/1  (a.py)", self.run_cli("consumes", "list")[1])
        self.error("usage", "consumes", "list", "--contract", "nope")

    def test_without_the_network_it_reads_the_clone(self):
        self.add(LOCK)
        self.assertEqual(len(self.succeeds("consumes", "list", "--no-refresh")["consumes"]), 1)

    def test_a_broken_file_is_in_check_and_does_not_stop_list(self):
        self.add(LOCK)
        self.seed({"consumes/acme__gart.json": "{"})
        checked = self.run_cli("check", "--json")
        self.assertEqual(checked[0], 1)
        problems = json.loads(checked[1])["problems"]
        self.assertEqual([(p["path"], p["code"]) for p in problems], [("consumes/acme__gart.json", "bad_json")])
        code, out, err = self.run_cli("consumes", "list", "--json")
        self.assertEqual((code, len(json.loads(out)["consumes"])), (0, 1))
        self.assertIn("consumes/acme__gart.json is bad_json", err)  # y lo dice, aparte del documento
        self.assertEqual(len(self.succeeds("list")["items"]), 0)  # lo demás se lee

    def test_check_reports_a_consumer_that_is_not_registered(self):
        self.seed({"consumes/acme__ghost.json": document("acme/ghost", LOCK)})
        problems = json.loads(self.run_cli("check", "--json")[1])["problems"]
        self.assertEqual([(p["path"], p["code"]) for p in problems], [("consumes/acme__ghost.json", "unregistered_repo")])


class TwoMachinesTest(ConsumesCli):
    def test_a_push_rejected_by_another_machine_keeps_both_declarations(self):
        """Por la CLI: otra máquina declara otro contrato justo antes del push; el `add` se rehace sobre ese estado."""
        real = subprocess.Popen
        hooks = []

        def other_machine():
            env = {"GVSD_HOME": str(self.root / "other"), "HOME": str(self.root)}
            out, err = io.StringIO(), io.StringIO()
            code = cli.main(["consumes", "add", "gworld.pack/1", "--data", self.remote, "--json"], env=env,
                            cwd=self.grun, query=self.query, gh=self.gh, stdout=out, stderr=err)
            self.assertEqual(code, 0, out.getvalue() + err.getvalue())

        hooks.append(other_machine)

        def popen(args, *positional, **options):
            if "push" in args and hooks:
                hooks.pop()()
            return real(args, *positional, **options)

        with mock.patch("gvsd.git.subprocess.Popen", popen):
            document = self.add(LOCK)
        self.pushed += 2
        self.assertEqual((document["attempts"], document["changed"]), (2, [LOCK]))
        self.assertEqual([entry["id"] for entry in self.declared()["contracts"]], [LOCK, "gworld.pack/1"])
        self.assertEqual(document["contracts"], [LOCK, "gworld.pack/1"])


class BrokenOwnFileTest(ConsumesCli):
    PATH = "consumes/acme__galivelop-grun.json"

    def broken(self):
        self.seed({self.PATH: document("acme/galivelop-grun", LOCK, LOCK)})
        self.pushed = self.commits()

    def test_add_and_remove_are_refused_and_say_which_file_and_why(self):
        self.broken()
        for verb in ("add", "remove"):
            with self.subTest(verb):
                message = self.error("bad_write", "consumes", verb, "gworld.pack/1", cwd=self.grun)
                self.assertIn(self.PATH, message)
                self.assertIn("invalid", message)
                self.assert_no_commit()

    def test_scan_and_list_warn_on_stderr_and_keep_stdout_json(self):
        self.broken()
        for args in (("consumes", "scan"), ("consumes", "list")):
            with self.subTest(args[1]):
                code, out, err = self.run_cli(*args, "--json", cwd=self.grun)
                self.assertEqual(code, 0)
                json.loads(out)  # solo el documento
                self.assertIn(f"{self.PATH} is invalid", err)
                self.assertTrue(err.startswith("gvsd: warning:"), err)
        self.assertEqual(self.run_cli("consumes", "scan", cwd=self.gart)[2], "")  # otro Repo: nada que avisar


class PermissionsTest(MembersTestCase):
    def test_only_who_receives_or_sends_on_the_repo_changes_its_consumes(self):
        self.activate("--receives", "acme/gart")  # Bob solo recibe en gart
        git.run("init", "-q", str(self.root / "bob"))
        bob = self.as_(self.root / "bob", BOB)
        message = self.refusal("not_permitted", "consumes", "add", LOCK, "--repo", "acme/galivelop-grun", cwd=bob)
        self.assertIn("consumes of acme/galivelop-grun", message)
        self.refusal("not_permitted", "consumes", "remove", LOCK, "--repo", "acme/galivelop-grun", cwd=bob)
        self.assertIsNone(self.consumes_file("acme/galivelop-grun"))
        # sobre gart sí; y un admin, sobre cualquiera
        self.succeeds("consumes", "add", LOCK, "--repo", "acme/gart", cwd=bob)
        self.pushed += 1
        self.succeeds("consumes", "add", LOCK, "--repo", "acme/galivelop-grun", cwd=self.admin)
        self.pushed += 1

    def test_a_sender_may_too_and_no_email_is_asked_for(self):
        self.activate("--sends", "acme/galivelop-grun:acme/gart")
        bob = self.root / "bob"
        git.run("init", "-q", str(bob))
        self.as_(bob, BOB)
        self.succeeds("consumes", "add", LOCK, "--repo", "acme/galivelop-grun", cwd=bob)
        self.pushed += 1
        nobody = self.root / "nobody"
        git.run("init", "-q", str(nobody))
        self.as_(nobody, None)
        self.refusal("no_email", "consumes", "add", "gworld.pack/1", "--repo", "acme/galivelop-grun", cwd=nobody)

    def test_without_permissions_anyone_declares(self):
        self.succeeds("consumes", "add", LOCK, "--repo", "acme/gart", cwd=self.admin)

    def test_an_unreadable_consumes_folder_does_not_close_the_permissions(self):
        self.activate("--receives", "acme/gart")
        self.seed({"consumes/acme__zzz.json": "{"})
        self.succeeds("consumes", "add", LOCK, "--repo", "acme/galivelop-grun", cwd=self.admin)
        code, out, err = self.run_cli("consumes", "list", "--json", cwd=self.admin)
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["consumes"]), 1)
        self.assertIn("consumes/acme__zzz.json is bad_json", err)
        self.assertEqual(self.succeeds("members", "list", cwd=self.admin)["active"], True)

    def consumes_file(self, repo):
        out = git.run("show", f"main:{consumes.path(repo)}", cwd=self.remote, check=False)
        return json.loads(out.stdout) if out.returncode == 0 else None


class PatternTest(unittest.TestCase):
    def found(self, text, owners=None):
        regex = consumes.pattern(owners or OWNERS)
        return [m.group(1).decode() for m in regex.finditer(text.encode())]

    def test_matches_whole_ids_only(self):
        for text, expected in (
                ("grun.lock/1", ["grun.lock/1"]),
                ('"grun.lock/1"', ["grun.lock/1"]),
                ("see grun.lock/1.", ["grun.lock/1"]),
                ("(grun.lock/1), gworld.pack/0;", ["grun.lock/1", "gworld.pack/0"]),
                ("gworld.pack/01", []), ("xgrun.lock/1", []), ("grun.lock/1.5", []), ("grun.lock/12abc", []),
                ("1grun.lock/1", []), ("_grun.lock/1", []), ("a.grun.lock/1", []), ("grun.lock/1_x", []),
                ("w3.org/2000", []), ("ci.example/9", []), ("GRUN.lock/1", []), ("grun.lock/", []),
                ("grun.lock/10", ["grun.lock/10"]), ("schemas/grun.lock/1", ["grun.lock/1"]),
                ("gvsdx.thing/1", []), ("oi.x/1 oi.y/2", ["oi.x/1", "oi.y/2"])):
            with self.subTest(text=text):
                self.assertEqual(self.found(text), expected)


class ScanTest(ConsumesCli):
    def put(self, files, track=True):
        for name, content in files.items():
            target = os.path.join(os.fsencode(self.grun), os.fsencode(name))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as handle:
                handle.write(content if isinstance(content, bytes) else content.encode())
        if track:
            git.run("add", "-f", "--", *files, cwd=self.grun)

    def scan(self, *extra):
        document = self.succeeds("consumes", "scan", *extra, cwd=self.grun)
        self.assertEqual(schemas.validate(document), [], document)
        return document

    def test_finds_a_copy_of_the_schema_and_a_constant(self):
        self.put({"schemas/grun.lock.1.schema.json": '{"$id": "grun.lock/1"}',
                  "app/lock.py": 'KIND = "gworld.pack/2"\nOTHER = "gworld.pack/2"\n',
                  "README.md": "uses oi.x/3 and grun.lock/1"})
        document = self.scan()
        self.assertEqual(document["found"], [
            {"id": "grun.lock/1", "paths": ["schemas/grun.lock.1.schema.json"], "declared": False},
            {"id": "gworld.pack/2", "paths": ["app/lock.py"], "declared": False}])
        self.assertEqual(document["docs"], [{"id": "oi.x/3", "paths": ["README.md"]}])  # lo de .md, aparte
        self.assertEqual((document["gone"], document["skipped"]), ([], []))
        self.assert_no_commit()  # scan solo lee

    def test_marks_what_is_declared_and_shows_what_is_gone(self):
        self.add(LOCK, "gworld.pack/1", "--where", "somewhere")
        self.pushed = self.commits()
        self.put({"a.py": "grun.lock/1"})
        document = self.scan()
        self.assertEqual(document["found"], [{"id": LOCK, "paths": ["a.py"], "declared": True}])
        self.assertEqual(document["gone"], [{"id": "gworld.pack/1", "where": "somewhere"}])
        self.assertEqual(self.declared()["contracts"][1]["id"], "gworld.pack/1")  # no se quita
        self.assert_no_commit()
        text = self.run_cli("consumes", "scan", cwd=self.grun)[1]
        self.assertIn("gworld.pack/1  declared, not seen in the tracked files (somewhere)", text)
        self.assertNotIn("remove", text)  # lo que no se vio no es lo que ya no se usa: quitarlo no se sugiere nunca

    def test_a_declared_id_that_only_stays_in_docs_is_gone(self):
        self.add(LOCK)
        self.put({"README.md": "grun.lock/1"})
        document = self.scan()
        self.assertEqual((document["found"], document["gone"], [d["id"] for d in document["docs"]]),
                         ([], [{"id": LOCK}], [LOCK]))

    def test_no_false_positives(self):
        self.put({"a.txt": "http://www.w3.org/2000/svg w3.org/2000 ci.example/9 xgrun.lock/1 gworld.pack/01 "
                           "grun.lock/1.5 grun.lock/1a",
                  "gart/schemas/x.json": '{"$id": "grun.lock/1", "x": "gworld.pack/1"}',
                  "bin.dat": b"\0\0grun.lock/1", "own.py": "gvsd.event/1 gart.thing/1"})
        document = self.scan()
        self.assertEqual(document["found"], [{"id": "gart.thing/1", "paths": ["own.py"], "declared": False},
                                             {"id": "gvsd.event/1", "paths": ["own.py"], "declared": False}])

    def test_own_namespaces_are_skipped(self):
        self.succeeds("repo", "add", "acme/galivelop-runtime")
        self.put({"a.py": "grun.lock/1 gworld.pack/1"})
        document = self.succeeds("consumes", "scan", "--repo", "acme/galivelop-runtime", cwd=self.grun)
        self.assertEqual([item["id"] for item in document["found"]], ["gworld.pack/1"])

    def test_only_tracked_files_and_a_deleted_one_is_not_a_failure(self):
        self.put({"tracked.py": "grun.lock/1", "gone.py": "gworld.pack/1"})
        self.put({"untracked.py": "oi.x/1"}, track=False)
        os.remove(self.grun / "gone.py")  # con seguimiento, borrado del disco
        document = self.scan()
        self.assertEqual([item["id"] for item in document["found"]], [LOCK])

    def test_odd_names_come_through_whole(self):
        names = ["with space.py", "año/ñandú.py", "line\nbreak.py", "tab\tname.py"]
        if os.name == "nt":
            names = names[:2]
        self.put({name: "grun.lock/1" for name in names})
        document = self.scan()
        self.assertEqual(document["found"][0]["paths"], sorted(names))
        text = self.run_cli("consumes", "scan", cwd=self.grun)[1]
        self.assertIn('"line\\nbreak.py"', text)  # el salto de línea no parte la salida
        self.assertEqual(len(text.splitlines()), 3)

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_links_are_not_followed(self):
        self.put({"real.py": "x = 1"})
        os.symlink("/etc/hostname", self.grun / "link.txt")
        outside = self.root / "outside.txt"
        outside.write_text("grun.lock/1")
        os.symlink(outside, self.grun / "out.txt")
        git.run("add", "link.txt", "out.txt", cwd=self.grun)
        self.assertEqual(self.scan()["found"], [])

    def test_submodules_are_skipped(self):
        git.run("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub", cwd=self.grun)
        self.put({"a.py": "grun.lock/1"})
        self.assertEqual([item["paths"] for item in self.scan()["found"]], [["a.py"]])

    def test_a_huge_file_is_skipped_and_said(self):
        self.put({"big.txt": b"x" * (consumes.MAX_BYTES + 1) + b" grun.lock/1", "ok.txt": "gworld.pack/1"})
        document = self.scan()
        self.assertEqual(([item["id"] for item in document["found"]], document["skipped"]),
                         (["gworld.pack/1"], ["big.txt"]))

    def test_a_file_that_cannot_be_read_is_not_a_failure(self):
        self.put({"a.py": "grun.lock/1", "b.py": "gworld.pack/1"})
        real = open

        def deny(file, *args, **kwargs):
            if os.fspath(file).endswith("a.py"):
                raise PermissionError(13, "Permission denied")
            return real(file, *args, **kwargs)

        with mock.patch("gvsd.consumes.open", deny, create=True):
            document = self.scan()
        self.assertEqual([item["id"] for item in document["found"]], ["gworld.pack/1"])
        self.assertEqual(document["unreadable"], [{"path": "a.py", "reason": "Permission denied"}])  # y no se queda sin decir
        with mock.patch("gvsd.consumes.open", deny, create=True):
            text = self.run_cli("consumes", "scan", cwd=self.grun)[1]
        self.assertIn("could not be read (Permission denied): a.py", text)

    def test_a_namespace_outside_the_table_is_searched_when_declared(self):
        self.add("zzz.thing/3", "--where", "app.py")
        self.pushed = self.commits()
        self.put({"app.py": 'X = "zzz.thing/3"', "other.py": 'Y = "zzy.thing/3"'})
        document = self.scan()
        self.assertEqual(document["found"], [{"id": "zzz.thing/3", "paths": ["app.py"], "declared": True}])
        self.assertEqual(document["gone"], [])

    def test_what_could_not_be_searched_is_not_called_gone_nor_removable(self):
        self.add("gvsd.inbox/1", "--where", "lo lee gvsd.py, por --json")
        self.put({"big.txt": b"x" * (consumes.MAX_BYTES + 1)})
        text = self.run_cli("consumes", "scan", cwd=self.grun)[1]
        self.assertIn("gvsd.inbox/1  declared, not seen in the tracked files (lo lee gvsd.py, por --json)", text)
        self.assertIn("skipped (too large): big.txt", text)
        self.assertIn("some files were not read", text)
        self.assertNotIn("remove", text)
        self.assertNotIn("no longer", text)

    def test_a_file_in_a_merge_conflict_is_listed_once(self):
        self.put({"c.txt": "x", "big.txt": b"x" * (consumes.MAX_BYTES + 1)})
        for name in ("c.txt", "big.txt"):
            blob = git.run("rev-parse", f":{name}", cwd=self.grun).stdout.strip()
            git.run("rm", "-q", "--cached", name, cwd=self.grun)
            index = "".join(f"100644 {blob} {stage}\t{name}\n" for stage in (1, 2, 3))
            subprocess.run(["git", "update-index", "--index-info"], input=index, text=True, cwd=self.grun, check=True)
        self.assertEqual(sorted(name for _, name in consumes.tracked(self.grun)), ["big.txt", "c.txt"])
        self.assertEqual(self.scan()["skipped"], ["big.txt"])

    def test_suggested_command_keeps_repo_and_data_quoted(self):
        self.put({"a.py": "grun.lock/1"})
        text = self.run_cli("consumes", "scan", "--repo", "acme/galivelop-grun", "--data", self.remote,
                            cwd=self.grun)[1]
        self.assertIn(cli._shell_line(["gvsd", "consumes", "add", LOCK, "--repo", "acme/galivelop-grun", "--data",
                                       self.remote]), text)
        self.assertIn("gvsd consumes add grun.lock/1\n", self.run_cli("consumes", "scan", cwd=self.grun)[1])
        if os.name != "nt":
            self.assertEqual(shlex.split(cli._shell_line(["a b", "$x"])), ["a b", "$x"])

    def test_scan_json_says_when_the_copy_is_stale(self):
        self.put({"a.py": "grun.lock/1"})
        self.unplug()
        code, out, err = self.run_cli("consumes", "scan", "--json", cwd=self.grun)
        document = json.loads(out)
        self.assertEqual((code, schemas.validate(document), document["stale"]), (0, [], True))
        self.assertRegex(document["synced"], r"^\d{4}-")
        self.assertIn("could not refresh", err)
        self.plug()
        self.assertNotIn("stale", self.scan())

    def test_where_with_control_characters_cannot_forge_lines_or_escapes(self):
        self.add(LOCK, "gworld.pack/1", "--where", "ok\nFAKE line\x1b[31m")
        self.pushed = self.commits()
        self.put({"a.py": "grun.lock/1"})
        for args in (("scan",), ("list",)):
            with self.subTest(args[0]):
                text = self.run_cli("consumes", *args, cwd=self.grun)[1]
                self.assertNotIn("\x1b", text)
                self.assertFalse(any(line.startswith("FAKE") for line in text.splitlines()), text)
                self.assertIn('"ok\\nFAKE line\\u001b[31m"', text)

    def test_outside_a_checkout_is_usage(self):
        folder = self.root / "plain"
        folder.mkdir()
        self.assertIn("not inside a git checkout", self.error("usage", "consumes", "scan", "--repo", "acme/gart",
                                                              cwd=folder))

    def test_from_a_subfolder_it_scans_the_whole_checkout(self):
        self.put({"top.py": "grun.lock/1", "sub/inner.py": "gworld.pack/1"})
        document = self.succeeds("consumes", "scan", cwd=self.grun / "sub")
        self.assertEqual([item["id"] for item in document["found"]], [LOCK, "gworld.pack/1"])

    def test_text_output_proposes_what_is_missing(self):
        self.put({"a.py": "grun.lock/1", "b.py": "gworld.pack/1"})
        text = self.run_cli("consumes", "scan", cwd=self.grun)[1]
        self.assertIn("grun.lock/1  NOT declared  a.py", text)
        self.assertIn("gvsd consumes add grun.lock/1 gworld.pack/1", text)
        self.assertIn("no contract", self.run_cli("consumes", "scan", cwd=self.gart)[1])


if __name__ == "__main__":
    unittest.main()
