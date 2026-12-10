import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from gvsd import cli, datarepo, git, home
from gvsd.errors import GvsdError
from tests import test_datarepo as base

TOKEN = "tok-SECRET-1234567890"  # gw-allow-secret: token inventado
GITHUB = "https://github.com/acme/gvsd-data.git"
WITH_TOKEN = f"https://x-access-token:{TOKEN}@github.com/acme/gvsd-data.git"  # gw-allow-private: token inventado


class FakeGh:
    """Un `gh` que apunta sus llamadas y, si sale bien, crea el remoto con `make`."""

    def __init__(self):
        self.calls, self.make, self.returncode, self.stderr, self.raises = [], None, 0, "", None

    def __call__(self, args):
        self.calls.append(list(args))
        if self.raises:
            raise self.raises
        if self.returncode == 0 and self.make:
            self.make()
        return git.GitResult(self.returncode, "", self.stderr)


class CliTestCase(base.DataRepoTestCase):
    def setUp(self):
        super().setUp()
        os.environ["GIT_ALLOW_PROTOCOL"] = "file"  # ningún test sale a la red
        self.env = {"GVSD_HOME": str(self.root / "gvsd"), "HOME": str(self.root)}
        self.queries = []
        self.status = 404
        self.private = False
        self.gh = FakeGh()

    def query(self, url, headers, timeout):
        self.queries.append(url)
        body = b'{"private": true}' if self.private else b'{"private": false}'
        return self.status, body if self.status == 200 else b""

    def run_cli(self, *args, cwd=None):
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(list(args), env=self.env, cwd=cwd or self.root, query=self.query, gh=self.gh, stdout=out,
                        stderr=err)
        return code, out.getvalue(), err.getvalue()

    def succeeds(self, *args, **kwargs):
        code, out, err = self.run_cli(*args, "--json", **kwargs)
        self.assertEqual((code, err), (0, ""), out)
        return json.loads(out)

    def error(self, code, *args, **kwargs):
        status, out, err = self.run_cli(*args, "--json", **kwargs)
        self.assertEqual((status, err), (1, ""), out)
        document = json.loads(out)["error"]
        self.assertEqual(document["code"], code, document["message"])
        return document["message"]

    def config(self):
        return home.read_config(self.root / "gvsd")

    def github(self, url=GITHUB, exists=False):
        """git lleva `url` a una carpeta local: un remoto «de GitHub» sin red. Devuelve la orden que lo crea."""
        target = self.root / "hub.git"
        git.run("config", "--global", f"url.{target}.insteadOf", url)
        # El alias solo evita la red: la comprobación de privacidad tiene que ver la URL de GitHub.
        patcher = mock.patch.object(datarepo.privacy, "resolve_alias", side_effect=lambda remote: remote)
        patcher.start()
        self.addCleanup(patcher.stop)

        def make():
            self.bare("hub.git")
        if exists:
            make()
        self.remote = str(target)
        return make

    def assert_untouched(self):
        """El remoto sigue sin ningún commit y no se guardó nada."""
        self.assertEqual(git.run("for-each-ref", cwd=self.remote).stdout, "")
        self.assertEqual(self.config(), {})


class InitTest(CliTestCase):
    def test_empty_remote_gets_the_mark_and_the_config(self):
        document = self.succeeds("init", "--data", self.remote)
        clone = home.clone_path(self.root / "gvsd", self.remote)
        self.assertEqual(document, {"data": self.remote, "clone": str(clone), "branch": "main", "created": True,
                                    "private": None, "stored": True})
        self.assertEqual(self.remote_files(), ["README.md", "gvsd-data.json"])
        self.assertEqual(self.config(), {"data": self.remote})
        self.assertEqual((self.queries, self.gh.calls), ([], []))

    def test_repo_with_only_readme_and_gitignore_gets_the_mark(self):
        self.seed({"README.md": "x", ".gitignore": "y"}, mark=False)
        self.assertTrue(self.succeeds("init", "--data", self.remote)["created"])

    def test_repo_with_other_files_is_refused_and_not_stored(self):
        self.seed({"code.py": "x"}, mark=False)
        head = self.remote_head()
        self.assertIn("code.py", self.error("not_a_data_repo", "init", "--data", self.remote))
        self.assertEqual((self.remote_head(), self.config()), (head, {}))

    def test_second_init_reuses_the_clone(self):
        first = self.succeeds("init", "--data", self.remote)
        head = self.remote_head()
        second = self.succeeds("init")
        self.assertEqual(second, dict(first, created=False))
        self.assertEqual(self.remote_head(), head)

    def test_relative_path_is_stored_resolved(self):
        first = self.succeeds("init", "--data", "./data.git")
        self.assertEqual(self.config(), {"data": self.remote})
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        self.assertEqual(self.succeeds("init", cwd=elsewhere)["clone"], first["clone"])

    def test_text_output(self):
        code, out, err = self.run_cli("init", "--data", self.remote)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"data repo {self.remote} ready: branch main, mark created", out)

    def test_no_remote_to_resolve(self):
        self.error("no_data_repo", "init")
        self.error("no_data_repo", "init", "--data", "")

    def test_broken_config_is_not_silently_replaced(self):
        (self.root / "gvsd").mkdir()
        (self.root / "gvsd" / "config.json").write_text("{", encoding="utf-8")
        self.error("no_data_repo", "init")

    def test_missing_remote_without_create(self):
        message = self.error("no_remote", "init", "--data", str(self.root / "none.git"))
        self.assertIn("git init --bare", message)
        self.assertEqual((self.gh.calls, self.config()), ([], {}))

    def test_missing_github_remote_is_never_created_without_create(self):
        self.gh.make = self.github()
        message = self.error("no_remote", "init", "--data", GITHUB)
        self.assertIn("gh repo create acme/gvsd-data --private", message)
        self.assertEqual((self.gh.calls, self.config()), ([], {}))
        self.assertFalse(Path(self.remote).exists())

    def test_create_is_not_accepted_abbreviated(self):
        self.gh.make = self.github()
        self.error("usage", "init", "--data", GITHUB, "--cre")
        self.assertEqual(self.gh.calls, [])

    def test_create_makes_a_private_github_repo(self):
        self.gh.make = self.github()
        document = self.succeeds("init", "--data", GITHUB, "--create")
        self.assertEqual(self.gh.calls, [["repo", "create", "acme/gvsd-data", "--private"]])
        self.assertEqual((document["data"], document["created"], document["private"]), (GITHUB, True, True))
        self.assertEqual(self.config(), {"data": GITHUB})
        self.assertEqual(self.queries, ["https://api.github.com/repos/acme/gvsd-data"])

    def test_create_does_not_call_gh_when_the_remote_answers(self):
        self.github(exists=True)
        self.succeeds("init", "--data", GITHUB, "--create")
        self.assertEqual(self.gh.calls, [])

    def test_create_on_a_remote_that_is_not_github(self):
        for remote in (str(self.root / "none.git"), "https://example.com/acme/gvsd-data.git",
                       "https://github.com/acme/group/gvsd-data.git"):
            with self.subTest(remote=remote):
                self.assertIn("--create only works", self.error("no_remote", "init", "--data", remote, "--create"))
        self.assertEqual(self.gh.calls, [])

    def test_gh_missing(self):
        self.github()
        self.gh.raises = FileNotFoundError("gh")
        self.assertIn("gh is not installed", self.error("no_remote", "init", "--data", GITHUB, "--create"))
        self.assertEqual(self.config(), {})

    def test_gh_that_cannot_run_or_never_ends(self):
        self.github()
        for failure in (PermissionError("denied"), subprocess.TimeoutExpired("gh", 1)):
            with self.subTest(failure=failure):
                self.gh.raises = failure
                self.assertIn("could not run", self.error("no_remote", "init", "--data", GITHUB, "--create"))

    def test_gh_failing(self):
        self.github()
        self.gh.returncode, self.gh.stderr = 1, "HTTP 422: name already exists"
        message = self.error("no_remote", "init", "--data", GITHUB, "--create")
        self.assertIn("name already exists", message)
        self.assertEqual(self.config(), {})

    def test_public_repo_is_not_used(self):
        self.github(exists=True)
        self.status = 200
        self.error("public_repo", "init", "--data", GITHUB)
        self.assert_untouched()

    def test_private_200_is_used(self):
        self.github(exists=True)
        self.status = 200
        self.private = True
        document = self.succeeds("init", "--data", GITHUB)
        self.assertEqual(self.queries, ["https://api.github.com/repos/acme/gvsd-data"])
        self.assertTrue(document["private"], document)

    def test_unknown_privacy_fails(self):
        self.github(exists=True)
        self.status = 403
        self.error("privacy_unknown", "init", "--data", GITHUB)
        self.assert_untouched()


class ArgumentsTest(CliTestCase):
    def test_version_needs_no_data_repo(self):
        import gvsd
        code, out, err = self.run_cli("--version", cwd=self.root)
        self.assertEqual((code, out, err), (0, f"gvsd {gvsd.__version__}\n", ""))

    BAD = ((), ("nope",), ("init", "--nope"), ("init", "--data"))

    def test_bad_arguments_with_json(self):
        for args in self.BAD:
            with self.subTest(args=args):
                self.assertIn("usage:", self.error("usage", *args))

    def test_bad_arguments_without_json(self):
        for args in self.BAD:
            with self.subTest(args=args):
                code, out, err = self.run_cli(*args)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("gvsd: error [usage]", err)

    def test_error_without_json_goes_to_stderr(self):
        code, out, err = self.run_cli("init")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("gvsd: error [no_data_repo]", err)

    def test_unexpected_exception(self):
        with mock.patch.object(datarepo.DataRepo, "init", side_effect=RuntimeError("boom")):
            self.assertIn("RuntimeError: boom", self.error("internal", "init", "--data", self.remote))
            code, out, err = self.run_cli("init", "--data", self.remote)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("RuntimeError: boom", err)
        self.assertNotIn("Traceback", err)


class SecretsTest(CliTestCase):
    def assert_hidden(self, *args, **kwargs):
        text = ""
        for extra in ((), ("--json",)):
            _, out, err = self.run_cli(*args, *extra, **kwargs)
            self.assertNotIn(TOKEN, out + err)
            self.assertIn("***", out + err)
            text += out + err
        return text

    def test_success_hides_the_token_derived_from_origin(self):
        self.github(WITH_TOKEN, exists=True)
        work = self.root / "grun"
        git.run("init", "-q", str(work))
        git.run("remote", "add", "origin", WITH_TOKEN.replace("gvsd-data", "grun"), cwd=work)
        text = self.assert_hidden("init", cwd=work)
        self.assertIn("https://***@github.com/acme/gvsd-data.git", text)  # gw-allow-private: URL de ejemplo
        self.assertEqual(self.config(), {})  # Q-27: con credenciales y del origin, no se escribe en disco
        self.assertFalse(self.succeeds("init", cwd=work)["stored"])
        self.assertEqual(self.config(), {})
        _, out, _ = self.run_cli("init", cwd=work)
        self.assertIn("not saved in config.json", out)

    def test_short_name_completed_with_origin_token_is_not_stored(self):
        self.github(WITH_TOKEN, exists=True)
        work = self.root / "grun"
        git.run("init", "-q", str(work))
        git.run("remote", "add", "origin", WITH_TOKEN.replace("gvsd-data", "grun"), cwd=work)
        self.assertFalse(self.succeeds("init", "--data", "acme/gvsd-data", cwd=work)["stored"])
        self.assertEqual(self.config(), {})  # Q-27: el token viene del origin
        self.env["GVSD_DATA"] = "acme/gvsd-data"
        _, out, _ = self.run_cli("init", cwd=work)
        self.assertIn("not saved in config.json", out)
        self.assertEqual(self.config(), {})

    def test_origin_without_credentials_and_explicit_tokens_are_stored(self):
        self.github(WITH_TOKEN, exists=True)
        self.assertTrue(self.succeeds("init", "--data", WITH_TOKEN)["stored"])
        self.assertEqual(self.config(), {"data": WITH_TOKEN})  # dado a mano: se guarda como hasta ahora
        (self.root / "gvsd" / "config.json").unlink()
        self.env["GVSD_DATA"] = WITH_TOKEN
        self.assertTrue(self.succeeds("init")["stored"])
        self.assertEqual(self.config(), {"data": WITH_TOKEN})

    def test_no_remote_hides_the_token(self):
        self.github(WITH_TOKEN)
        self.assert_hidden("init", "--data", WITH_TOKEN)

    def test_gh_stderr_with_the_token_is_hidden(self):
        self.github(WITH_TOKEN)
        self.gh.returncode, self.gh.stderr = 1, f"bad credentials {TOKEN} for {WITH_TOKEN}"
        self.assert_hidden("init", "--data", WITH_TOKEN, "--create")

    def test_git_stderr_with_the_token_is_hidden(self):
        user_token = f"https://{TOKEN}@github.com/acme/gvsd-data.git"  # gw-allow-private: token inventado
        for url in (WITH_TOKEN, user_token):
            echo = GvsdError("git", f"git fetch failed: fatal: unable to access '{url}/': bad token {TOKEN}")
            with self.subTest(url=url), mock.patch.object(datarepo.DataRepo, "reachable", return_value=True), \
                    mock.patch.object(datarepo.DataRepo, "init", side_effect=echo):
                self.assertIn("unable to access", self.assert_hidden("init", "--data", url))

    def test_unexpected_exception_and_bad_arguments_hide_the_token(self):
        with mock.patch.object(datarepo.DataRepo, "reachable", side_effect=RuntimeError(f"at {WITH_TOKEN}")):
            self.assert_hidden("init", "--data", WITH_TOKEN)
        self.assert_hidden("init", WITH_TOKEN)

    def test_user_next_to_a_password_is_not_secret(self):
        name = "zeldris12"
        url = f"https://{name}:{TOKEN}@github.com/{name}/gvsd-data.git"  # gw-allow-private: token inventado
        shown = f"https://***@github.com/{name}/gvsd-data.git"  # gw-allow-private: URL de ejemplo
        self.env["GVSD_HOME"] = str(self.root / name / "gvsd")
        self.gh.make = self.github(url)
        self.assertIn(f"gh repo create {name}/gvsd-data --private", self.error("no_remote", "init", "--data", url))
        document = self.succeeds("init", "--data", url, "--create")
        clone = home.clone_path(self.root / name / "gvsd", url)
        self.assertEqual((document["data"], document["clone"]), (shown, str(clone)))

    def test_what_is_not_secret_stays(self):
        redact = cli.Redactor()
        for text in ("git@github.com:acme/gvsd-data.git", "ssh://git@github.com/acme/gvsd-data.git",  # gw-allow-private
                     "https://github.com/acme/gvsd-data.git", "/srv/a@b/gvsd-data.git"):
            self.assertEqual(redact(text), text)
        self.assertEqual(redact("ssh://git:hunter22@host/r"), "ssh://git:***@host/r")  # gw-allow-private
        self.assertEqual(redact("git said hunter22"), "git said ***")


@unittest.skipIf(sys.platform == "win32", "el gh de mentira es un script de shell")
class RunGhTest(CliTestCase):
    """El ejecutor real de `gh`, contra un `gh` de mentira en el PATH."""

    def fake(self, body):
        folder = self.root / "bin"
        folder.mkdir(exist_ok=True)
        script = folder / "gh"
        script.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        script.chmod(0o755)
        os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"

    def test_arguments_environment_and_status(self):
        self.fake('echo "$GH_HOST $GH_PROMPT_DISABLED $*"; echo bad >&2; exit 3')
        result = cli.run_gh(["repo", "create", "a/b", "--private"])
        self.assertEqual(result, git.GitResult(3, "github.com 1 repo create a/b --private\n", "bad\n"))

    def test_timeout_kills_the_whole_group(self):
        self.fake("sleep 30 & wait")
        with mock.patch.object(cli, "GH_TIMEOUT", 0.2), self.assertRaises(subprocess.TimeoutExpired):
            cli.run_gh([])

    def test_missing_gh(self):
        with mock.patch.object(cli, "GH", str(self.root / "no-gh")), self.assertRaises(FileNotFoundError):
            cli.run_gh([])


class EndToEndTest(CliTestCase):
    def module(self, *args, cwd):
        env = dict(os.environ, GVSD_HOME=str(self.root / "gvsd"), PYTHONPATH=str(base.ROOT))
        return subprocess.run([sys.executable, "-B", "-m", "gvsd", *args], cwd=cwd, env=env, capture_output=True,
                              text=True, timeout=120)

    def test_python_m_gvsd_init(self):
        self.bare("gvsd-data.git")
        work = self.root / "grun"
        git.run("init", "-q", str(work))
        git.run("remote", "add", "origin", str(self.root / "grun.git"), cwd=work)
        result = self.module("init", "--json", cwd=work)
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        document = json.loads(result.stdout)
        self.assertEqual((document["data"], document["created"]), (str(self.root / "gvsd-data.git"), True))

    def test_python_m_gvsd_error_exit(self):
        result = self.module("init", cwd=self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("gvsd: error [no_data_repo]", result.stderr)


if __name__ == "__main__":
    unittest.main()
