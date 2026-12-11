import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from gvsd import cli, datarepo, git, schemas
from tests import test_cli as base
from tests import test_datarepo

PROXY = "http://local_proxy@127.0.0.1:41234/git/Acme/Galivelop-Grun"
GART = "git@github.com:acme/gart.git"
HUBGRUN = "https://github.com/acme/galivelop-grun.git"


class ReposTestCase(base.CliTestCase):
    def setUp(self):
        super().setUp()
        self.succeeds("init", "--data", self.remote)  # guarda el remoto en config.json: el resto ya no lo pasa
        self.pushed = self.commits()

    def commits(self):
        return int(git.run("rev-list", "--count", "main", cwd=self.remote).stdout)

    def work(self, name, origin=None):
        """Una carpeta con su `origin` (o sin él), como la de un repo en el que corre una sesión."""
        folder = self.root / name
        git.run("init", "-q", str(folder))
        if origin:
            git.run("remote", "add", "origin", origin, cwd=folder)
        return folder

    def validated(self, document, kind):
        self.assertEqual(document["kind"], kind)
        self.assertEqual(schemas.validate(document), [], document)
        return document

    def assert_no_commit(self):
        self.assertEqual(self.commits(), self.pushed)

    def assert_one_commit(self):
        self.assertEqual(self.commits(), self.pushed + 1)
        self.pushed += 1


class RepoAddTest(ReposTestCase):
    def test_json_from_the_origin_of_the_folder(self):
        cases = ((PROXY, "acme/galivelop-grun", "grun"), (GART, "acme/gart", "gart"),
                 ("ssh://git@github.com/Zeldris/Galivelop-Gvsd-Data.git", "zeldris/galivelop-gvsd-data", "gvsd-data"))
        for index, (origin, repo, short) in enumerate(cases):
            with self.subTest(origin=origin):
                document = self.succeeds("repo", "add", cwd=self.work(f"w{index}", origin))
                self.assertEqual({key: document[key] for key in ("repo", "short", "action")},
                                 {"repo": repo, "short": short, "action": "added"})
                self.assertEqual((len(document["commit"]), document["attempts"]), (40, 1))
                self.assert_one_commit()

    def test_text_output(self):
        code, out, err = self.run_cli("repo", "add", cwd=self.work("w", HUBGRUN))
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"^gvsd: registered acme/galivelop-grun as grun \(commit [0-9a-f]{7}\)\n$")
        code, out, err = self.run_cli("repo", "add", cwd=self.work("w2", HUBGRUN))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "gvsd: acme/galivelop-grun is already registered as grun: nothing written\n")

    def test_the_repo_as_an_argument_and_with_a_short_name(self):
        document = self.succeeds("repo", "add", "Acme/Galivelop-Grun", "--short", "Rn")
        self.assertEqual((document["repo"], document["short"]), ("acme/galivelop-grun", "rn"))
        self.assertEqual(self.succeeds("repo", "add", "acme/other")["short"], "other")
        self.assertEqual(self.succeeds("repo", "add", "--repo", "acme/third")["short"], "third")

    def test_an_empty_name_is_a_usage_error(self):
        for index, name in enumerate(("", "  ")):
            with self.subTest(name=name):
                err = self.error("usage", "repo", "add", name, cwd=self.work(f"e{index}", GART))
                self.assertIn("the repo to register is empty", err)
        self.assert_no_commit()

    def test_a_name_and_repo_together_is_a_usage_error(self):
        err = self.error("usage", "repo", "add", "x/argument", "--repo", "acme/other")
        self.assertIn("not both", err)
        self.assert_no_commit()

    def test_repeated_registration_writes_nothing(self):
        self.succeeds("repo", "add", "acme/galivelop-grun")
        self.assert_one_commit()
        for extra in ((), ("--short", "grun")):
            document = self.succeeds("repo", "add", "acme/galivelop-grun", *extra)
            self.assertEqual((document["action"], document["short"], document["commit"], document["attempts"]),
                             ("unchanged", "grun", None, None))
            self.assert_no_commit()

    def test_changing_the_short_name(self):
        self.succeeds("repo", "add", "acme/galivelop-grun")
        self.succeeds("repo", "add", "acme/gart")
        self.succeeds("subscribe", "gart", "--repo", "grun")
        self.pushed = self.commits()
        document = self.succeeds("repo", "add", "grun", "--short", "rn")  # el corto vale como nombre
        self.assertEqual((document["repo"], document["short"], document["action"]),
                         ("acme/galivelop-grun", "rn", "changed"))
        self.assert_one_commit()
        listed = {entry["repo"]: entry for entry in self.succeeds("repo", "list")["repos"]}
        self.assertEqual(listed["acme/galivelop-grun"]["subscriptions"], ["acme/gart"])
        code, out, err = self.run_cli("repo", "add", "acme/galivelop-grun", "--short", "again")
        self.assertRegex(out, r"changed the short name of acme/galivelop-grun as again")

    def test_short_name_of_another_repo_is_a_duplicate(self):
        self.succeeds("repo", "add", "acme/galivelop-grun")
        self.pushed = self.commits()
        self.assertIn("acme/galivelop-grun", self.error("duplicate", "repo", "add", "other/grun"))
        self.assertIn("acme/galivelop-grun", self.error("duplicate", "repo", "add", "other/x", "--short", "grun"))
        self.assert_no_commit()
        code, out, err = self.run_cli("repo", "add", "other/grun")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("gvsd: error [duplicate]", err)

    def test_not_in_a_repo(self):
        for name, origin in (("none", None), ("local", str(self.root / "x.git"))):
            with self.subTest(name=name):
                self.assertIn("--repo", self.error("not_in_repo", "repo", "add", cwd=self.work(name, origin)))
        self.error("not_in_repo", "repo", "add")  # la carpeta de pruebas, sin repo
        self.assert_no_commit()

    def test_bad_arguments(self):
        self.error("unknown_repo", "repo", "add", "grun")  # sin barra es un corto, y no hay ninguno dado de alta
        self.error("usage", "repo", "add", "a/b", "--short", "no good")
        self.error("usage", "repo", "add", "a/b/c")
        self.error("usage", "repo", "add", "a/b", "--no-refresh")
        self.error("usage", "repo")
        self.error("usage", "repo", "remove")
        self.assert_no_commit()

    def test_without_the_data_repo_set_up(self):
        (self.root / "gvsd" / "config.json").unlink()
        self.error("no_data_repo", "repo", "add", "a/b")

    def test_data_option_and_via(self):
        other = self.bare("other-data.git")
        self.succeeds("init", "--data", other)
        document = self.succeeds("repo", "add", "acme/gart", "--data", other, "--via", "session-1")
        self.assertEqual(document["repo"], "acme/gart")
        self.assertEqual(git.run("ls-tree", "-r", "--name-only", "main", cwd=other).stdout.split(),
                         ["README.md", "gvsd-data.json", "repos/acme__gart.json"])
        self.assertEqual(self.remote_files(), ["README.md", "gvsd-data.json"])
        self.error("usage", "repo", "add", "acme/gart", "--via")


class RepoListTest(ReposTestCase):
    def test_empty(self):
        document = self.validated(self.succeeds("repo", "list"), "gvsd.repos/1")
        self.assertEqual(document, {"kind": "gvsd.repos/1", "repos": []})
        code, out, err = self.run_cli("repo", "list")
        self.assertEqual((code, err, out), (0, "", "gvsd: no repos registered: run gvsd repo add\n"))

    def test_sorted_by_short_name_and_valid(self):
        for repo, short in (("acme/galivelop-grun", None), ("acme/gart", None), ("other/aaa", "zz")):
            self.succeeds("repo", "add", repo, *(("--short", short) if short else ()))
        self.succeeds("subscribe", "gart", "--repo", "grun")
        document = self.validated(self.succeeds("repo", "list"), "gvsd.repos/1")
        self.assertEqual([entry["short"] for entry in document["repos"]], ["gart", "grun", "zz"])
        for entry in document["repos"]:
            self.validated(entry, "gvsd.repo/1")
        self.assertEqual(document["repos"][1]["subscriptions"], ["acme/gart"])
        self.assertNotIn("stale", document)
        code, out, err = self.run_cli("repo", "list")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines(), ["gart  acme/gart            subscribed to: -",
                                            "grun  acme/galivelop-grun  subscribed to: acme/gart",
                                            "zz    other/aaa            subscribed to: -"])

    def test_list_needs_no_acting_repo(self):
        self.succeeds("repo", "add", "acme/gart")
        self.assertEqual(len(self.succeeds("repo", "list", cwd=self.work("none"))["repos"]), 1)

    def test_stale_read_warns_and_says_when_it_was_synced(self):
        self.succeeds("repo", "add", "acme/gart")
        self.unplug()
        code, out, err = self.run_cli("repo", "list", "--json")
        self.assertEqual(code, 0, err)
        self.assertIn("gvsd: warning: could not refresh", err)
        document = self.validated(json.loads(out), "gvsd.repos/1")
        self.assertIs(document["stale"], True)
        self.assertRegex(document["synced"], r"^\d{4}-\d\d-\d\dT[\d:.]+Z$")
        self.assertEqual([entry["short"] for entry in document["repos"]], ["gart"])
        self.assertIn(document["synced"], err)
        code, out, err = self.run_cli("repo", "list")
        self.assertEqual(code, 0)
        self.assertIn("gart", out)
        self.assertIn("could not refresh", err)
        self.plug()
        self.assertNotIn("stale", self.succeeds("repo", "list"))

    def test_no_refresh_reads_the_clone_without_the_network(self):
        self.succeeds("repo", "add", "acme/gart")
        self.unplug()
        document = self.validated(self.succeeds("repo", "list", "--no-refresh"), "gvsd.repos/1")
        self.assertNotIn("stale", document)
        self.assertEqual(len(document["repos"]), 1)
        self.plug()
        self.succeeds("repo", "add", "acme/new")
        # el clon local no se mueve sin refresco
        self.assertEqual(len(self.succeeds("repo", "list", "--no-refresh")["repos"]), 2)

    def test_no_refresh_without_a_clone_is_a_network_error(self):
        self.env["GVSD_HOME"] = str(self.root / "elsewhere")
        self.assertIn("no local clone", self.error("network", "repo", "list", "--data", self.remote, "--no-refresh"))

    def test_stale_without_a_clone_is_a_network_error(self):
        self.env["GVSD_HOME"] = str(self.root / "elsewhere")
        self.unplug()
        self.error("network", "repo", "list", "--data", self.remote)

    def test_list_does_not_write(self):
        self.succeeds("repo", "add", "acme/gart")
        self.pushed = self.commits()
        self.succeeds("repo", "list")
        self.assert_no_commit()


class SubscribeCliTest(ReposTestCase):
    def setUp(self):
        super().setUp()
        self.succeeds("repo", "add", "acme/galivelop-grun")
        self.succeeds("repo", "add", "acme/gart")
        self.pushed = self.commits()
        self.grun = self.work("grun", PROXY)

    def subscriptions(self):
        return {entry["short"]: entry["subscriptions"] for entry in self.succeeds("repo", "list")["repos"]}

    def test_subscribe_from_the_origin_of_the_folder(self):
        document = self.succeeds("subscribe", "gart", cwd=self.grun)
        self.assertEqual({key: document[key] for key in ("repo", "subscription", "action", "subscriptions")},
                         {"repo": "acme/galivelop-grun", "subscription": "acme/gart", "action": "added",
                          "subscriptions": ["acme/gart"]})
        self.assertEqual((len(document["commit"]), document["attempts"]), (40, 1))
        self.assert_one_commit()
        self.assertEqual(self.subscriptions(), {"grun": ["acme/gart"], "gart": []})

    def test_text_output(self):
        code, out, err = self.run_cli("subscribe", "Acme/Gart", cwd=self.grun)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"^gvsd: acme/galivelop-grun subscribed to acme/gart \(commit [0-9a-f]{7}\)\n$")
        code, out, err = self.run_cli("subscribe", "gart", cwd=self.grun)
        self.assertEqual((code, err, out), (0, "", "gvsd: acme/galivelop-grun is already subscribed to acme/gart: "
                                                   "nothing written\n"))
        code, out, err = self.run_cli("subscribe", "--remove", "gart", cwd=self.grun)
        self.assertRegex(out, r"^gvsd: acme/galivelop-grun unsubscribed from acme/gart \(commit [0-9a-f]{7}\)\n$")
        code, out, err = self.run_cli("subscribe", "--remove", "gart", cwd=self.grun)
        self.assertEqual(out, "gvsd: acme/galivelop-grun is not subscribed to acme/gart: nothing written\n")

    def test_repo_option_with_a_short_or_a_full_name(self):
        for acting in ("grun", "ACME/Galivelop-Grun"):
            with self.subTest(acting=acting):
                self.assertEqual(self.succeeds("subscribe", "gart", "--repo", acting)["repo"], "acme/galivelop-grun")
                self.succeeds("subscribe", "gart", "--remove", "--repo", acting)

    def test_repeated_and_missing_subscriptions_write_nothing(self):
        self.succeeds("subscribe", "gart", cwd=self.grun)
        self.assert_one_commit()
        again = self.succeeds("subscribe", "gart", cwd=self.grun)
        self.assertEqual((again["action"], again["commit"], again["attempts"], again["subscriptions"]),
                         ("unchanged", None, None, ["acme/gart"]))
        self.succeeds("subscribe", "gart", "--remove", cwd=self.grun)
        self.assert_one_commit()
        again = self.succeeds("subscribe", "gart", "--remove", cwd=self.grun)
        self.assertEqual((again["action"], again["commit"], again["subscriptions"]), ("unchanged", None, []))
        self.assert_no_commit()

    def test_unregistered_repos_name_the_missing_command(self):
        self.assertIn("gvsd repo add acme/new", self.error("unknown_repo", "subscribe", "acme/new", cwd=self.grun))
        stranger = self.work("stranger", "git@github.com:acme/stranger.git")
        self.assertIn("gvsd repo add acme/stranger", self.error("unknown_repo", "subscribe", "gart", cwd=stranger))
        self.error("unknown_repo", "subscribe", "nope", cwd=self.grun)
        self.assert_no_commit()

    def test_other_refusals(self):
        self.error("not_allowed", "subscribe", "grun", cwd=self.grun)
        self.error("not_in_repo", "subscribe", "gart", cwd=self.work("none"))
        self.error("usage", "subscribe")
        self.error("usage", "subscribe", "gart", "--no-refresh", cwd=self.grun)
        self.assert_no_commit()


class SecretsInReposTest(ReposTestCase):
    """Un remoto con credenciales, sacado del `origin`, no sale en ninguna salida de las órdenes nuevas."""

    def setUp(self):
        base.CliTestCase.setUp(self)
        self.gh.make = self.github(base.WITH_TOKEN, exists=True)
        self.grun = self.work("grun", base.WITH_TOKEN.replace("gvsd-data", "galivelop-grun"))
        self.succeeds("init", cwd=self.grun)  # el remoto viene del origin: no se guarda
        self.pushed = self.commits()

    def commits(self):
        return int(git.run("rev-list", "--count", "main", cwd=self.remote).stdout)

    def test_no_output_carries_the_token(self):
        commands = (("repo", "add"), ("repo", "add"), ("repo", "list"), ("repo", "add", "acme/gart"),
                    ("subscribe", "gart"), ("subscribe", "gart"), ("subscribe", "--remove", "gart"),
                    ("repo", "add", base.WITH_TOKEN), ("repo", "add", "a/b", "--repo", base.TOKEN),
                    ("subscribe", base.WITH_TOKEN), ("repo", "list", "--data", base.WITH_TOKEN))
        for args in commands:
            for extra in ((), ("--json",)):
                with self.subTest(args=args, extra=extra):
                    code, out, err = self.run_cli(*args, *extra, cwd=self.grun)
                    self.assertNotIn(base.TOKEN, out + err)
        self.assertEqual(self.config(), {})
        # y lo que se escribió en el Repo de datos tampoco lo lleva
        files = git.run("grep", "-l", base.TOKEN, "main", cwd=self.remote, check=False)
        self.assertEqual(files.stdout, "")

    def test_failure_with_the_token_in_the_message_is_hidden(self):
        code, out, err = self.run_cli("repo", "add", f"https://user:{base.TOKEN}@host/o/n/x", cwd=self.grun)
        self.assertEqual(code, 1)
        self.assertNotIn(base.TOKEN, out + err)
        self.assertIn("***", err)


class CommonOptionsTest(ReposTestCase):
    def test_via_is_optional_in_the_parser(self):
        self.assertEqual(cli._parser().parse_args(["repo", "add", "a/b"]).via, None)
        self.assertEqual(cli._parser().parse_args(["repo", "list", "--via", "x", "--no-refresh"]).via, "x")

    def test_every_command_takes_the_common_options(self):
        for args in (("repo", "add"), ("repo", "list"), ("subscribe", "x")):
            parsed = cli._parser().parse_args([*args, "--json", "--data", "d", "--repo", "r", "--via", "v"])
            self.assertEqual((parsed.json, parsed.data, parsed.repo, parsed.via), (True, "d", "r", "v"))

    def test_no_refresh_is_for_reads_only(self):
        self.assertTrue(cli._parser().parse_args(["repo", "list", "--no-refresh"]).no_refresh)
        for args in (("repo", "add", "a/b"), ("subscribe", "x")):
            with self.subTest(args=args):
                self.error("usage", *args, "--no-refresh")

    def test_abbreviations_are_not_accepted(self):
        self.error("usage", "repo", "list", "--no-ref")
        self.error("usage", "repo", "add", "a/b", "--sh", "x")

    def test_init_is_unchanged(self):
        self.assertEqual(self.succeeds("init")["created"], False)
        self.error("usage", "init", "--repo", "x")

    def test_unexpected_exception_in_a_new_command(self):
        with mock.patch.object(datarepo.DataRepo, "read", side_effect=RuntimeError("boom")):
            self.assertIn("RuntimeError: boom", self.error("internal", "repo", "list"))
            code, out, err = self.run_cli("repo", "list")
        self.assertEqual((code, out), (1, ""))
        self.assertNotIn("Traceback", err)


class EndToEndReposTest(base.CliTestCase):
    """`python -m gvsd` de verdad, con su proceso, su entorno y su código de salida."""

    def module(self, *args, cwd):
        env = dict(os.environ, GVSD_HOME=str(self.root / "gvsd"), PYTHONPATH=str(test_datarepo.ROOT))
        return subprocess.run([sys.executable, "-B", "-m", "gvsd", *args], cwd=cwd, env=env, capture_output=True,
                              text=True, timeout=120)

    def test_python_m_gvsd_repo_add_list_and_subscribe(self):
        self.bare("gvsd-data.git")
        grun = self.root / "grun"
        git.run("init", "-q", str(grun))
        git.run("remote", "add", "origin", str(self.root / "grun.git"), cwd=grun)
        self.assertEqual(self.module("init", "--json", cwd=grun).returncode, 0)  # el remoto de datos queda guardado
        git.run("remote", "set-url", "origin", HUBGRUN, cwd=grun)
        for args in (("repo", "add"), ("repo", "add", "acme/gart"), ("subscribe", "gart")):
            result = self.module(*args, "--json", cwd=grun)
            self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        listing = json.loads(self.module("repo", "list", "--json", cwd=grun).stdout)
        self.assertEqual(schemas.validate(listing), [])
        self.assertEqual([(e["short"], e["subscriptions"]) for e in listing["repos"]],
                         [("gart", []), ("grun", ["acme/gart"])])
        failed = self.module("subscribe", "nope", cwd=grun)
        self.assertEqual(failed.returncode, 1)
        self.assertIn("gvsd: error [unknown_repo]", failed.stderr)


if __name__ == "__main__":
    unittest.main()
