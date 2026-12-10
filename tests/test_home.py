import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gvsd import git, home
from gvsd.errors import GvsdError


class HomeDirTest(unittest.TestCase):
    def test_variable_wins_and_is_absolute(self):
        self.assertEqual(home.home_dir(dict(GVSD_HOME="/x/y"), "win32"), Path("/x/y"))
        self.assertEqual(home.home_dir(dict(GVSD_HOME="rel"), "linux"), Path.cwd() / "rel")

    def test_posix_default(self):
        for platform in ("linux", "darwin"):
            self.assertEqual(home.home_dir(dict(HOME="/h", GVSD_HOME=""), platform), Path("/h/.local/share/gvsd"))

    def test_windows_default(self):
        self.assertEqual(home.home_dir(dict(LOCALAPPDATA="/app"), "win32"), Path("/app/gvsd"))
        self.assertEqual(home.home_dir(dict(USERPROFILE="/u"), "win32"), Path("/u/AppData/Local/gvsd"))


class TemporaryCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.home = self.root / "gvsd"
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GVSD_"))}
        clean.update(HOME=str(self.root), XDG_CONFIG_HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1",
                     GIT_CEILING_DIRECTORIES=str(self.root.parent))
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def repo(self, origin=None):
        path = self.root / "repo"
        path.mkdir()
        git.run("init", "-q", cwd=path)
        if origin:
            git.run("remote", "add", "origin", origin, cwd=path)
        return path


class ConfigTest(TemporaryCase):
    def write(self, content: bytes):
        self.home.mkdir(exist_ok=True)
        (self.home / "config.json").write_bytes(content)

    def test_missing(self):
        self.assertEqual(home.read_config(self.home), dict())

    def test_round_trip_keeps_other_keys_and_leaves_no_temporary(self):
        self.write(b'{"data": "old", "other": 1}')
        home.write_config(self.home, "git@github.com:z/gvsd-data.git")
        self.assertEqual(home.read_config(self.home), dict(data="git@github.com:z/gvsd-data.git", other=1))
        self.assertEqual(os.listdir(self.home), ["config.json"])

    def test_creates_the_folder_and_replaces_a_broken_file(self):
        home.write_config(self.home, "a")
        self.write(b"{broken")
        home.write_config(self.home, "b")
        self.assertEqual(json.loads((self.home / "config.json").read_text()), dict(data="b"))

    def test_bom(self):
        self.write(b'\xef\xbb\xbf{"data": "x"}')
        self.assertEqual(home.read_config(self.home), dict(data="x"))

    def test_broken_or_odd(self):
        for content, reason in ((b"{broken", "Expecting"), (b"", "Expecting"), (b"\xff\xfe\x00", "decode"),
                                (b"[1]", "not a JSON object"), (b'{"data": 3}', "non-empty string"),
                                (b'{"data": ""}', "non-empty string"), (b'{"data": null}', "non-empty string")):
            with self.subTest(content=content):
                self.write(content)
                with self.assertRaisesRegex(GvsdError, reason) as caught:
                    home.read_config(self.home)
                self.assertEqual(caught.exception.code, "no_data_repo")


class ResolveTest(TemporaryCase):
    def resolve(self, data=None, env=(), cwd=None):
        return home.resolve_remote(data, env=dict(env), home=self.home, cwd=cwd or self.root)

    def test_order_of_the_four_sources(self):
        repo = self.repo("https://example.com/o/grun.git")
        self.assertEqual(self.resolve(cwd=repo), "https://example.com/o/gvsd-data.git")
        home.write_config(self.home, "https://example.com/o/from-config")
        self.assertEqual(self.resolve(cwd=repo), "https://example.com/o/from-config")
        env = dict(GVSD_DATA="https://example.com/o/from-env")
        self.assertEqual(self.resolve(env=env, cwd=repo), "https://example.com/o/from-env")
        self.assertEqual(self.resolve("https://example.com/o/from-arg", env, repo), "https://example.com/o/from-arg")

    def test_broken_config_only_matters_when_reached(self):
        self.home.mkdir()
        (self.home / "config.json").write_text("{")
        self.assertEqual(self.resolve("git@h.example:a.git"), "git@h.example:a.git")
        with self.assertRaisesRegex(GvsdError, "cannot use"):
            self.resolve(cwd=self.repo("https://example.com/o/r"))

    def test_none(self):
        for cwd in (self.root, self.repo()):
            with self.assertRaisesRegex(GvsdError, "no data repo") as caught:
                self.resolve(cwd=cwd)
            self.assertEqual(caught.exception.code, "no_data_repo")

    def test_empty_values(self):
        with self.assertRaisesRegex(GvsdError, "--data is empty"):
            self.resolve("  ")
        with self.assertRaisesRegex(GvsdError, "no data repo"):
            self.resolve(env=dict(GVSD_DATA=""))

    def test_home_comes_from_the_environment(self):
        home.write_config(self.home, "git@h.example:a.git")
        env = dict(GVSD_HOME=str(self.home))
        self.assertEqual(home.resolve_remote(env=env, cwd=self.root), "git@h.example:a.git")

    def test_short_name_without_origin(self):
        self.assertEqual(self.resolve("zeldris/gvsd-data"), "https://github.com/zeldris/gvsd-data")
        self.assertEqual(self.resolve(env=dict(GVSD_DATA="o/d")), "https://github.com/o/d")

    def test_short_name_takes_protocol_and_host_of_origin(self):
        repo = self.repo("git@gitlab.example:a/b.git")
        for origin, expected in (
                ("git@gitlab.example:a/b.git", "git@gitlab.example:o/d.git"),
                ("git@h.example:/srv/a/b", "git@h.example:/srv/o/d"),
                ("h.example:b.git", "h.example:o/d"),
                ("http://proxy/git/a/b", "http://proxy/git/o/d"),
                ("http://proxy:8080/git/a/b.git/", "http://proxy:8080/git/o/d.git"),
                ("https://h.example/b", "https://h.example/o/d"),
                ("ssh://git@h.example:22/a/b", "ssh://git@h.example:22/o/d"),
                ("http://user@127.0.0.1:8080/a/b", "http://user@127.0.0.1:8080/o/d"),
                ("file:///srv/a/b.git", "https://github.com/o/d"),
                ("/srv/a/b.git", "https://github.com/o/d")):
            with self.subTest(origin=origin):
                git.run("remote", "set-url", "origin", origin, cwd=repo)
                self.assertEqual(self.resolve("o/d", cwd=repo), expected)

    def test_short_name_is_lowercased(self):
        self.assertEqual(self.resolve("Zeldris/GVSD-Data"), "https://github.com/zeldris/gvsd-data")
        self.assertEqual(self.resolve("https://h.example/Z/D"), "https://h.example/Z/D")  # una URL, tal cual

    def test_source_of_the_remote(self):
        repo = self.repo("https://h.example/z/grun")
        self.assertEqual(home.resolve("o/d", env={}, home=self.home, cwd=repo)[1], "data")
        self.assertEqual(home.resolve(env={"GVSD_DATA": "o/d"}, home=self.home, cwd=repo)[1], "env")
        self.assertEqual(home.resolve(env={}, home=self.home, cwd=repo),
                         ("https://h.example/z/gvsd-data", "origin"))
        home.write_config(self.home, "o/d")
        self.assertEqual(home.resolve(env={}, home=self.home, cwd=repo), ("https://h.example/o/d", "config"))

    def test_credentials(self):
        for remote, expected in (
                ("https://u:p@h.example/o/d", True), ("https://tok@h.example/o/d", True),
                ("http://u@127.0.0.1:81/o/d", True), ("ssh://git:pw@h.example/o/d", True),
                ("ssh://git@h.example/o/d", False), ("git@h.example:o/d", False),
                ("https://h.example/o/d", False), ("/srv/u@h/d", False)):
            with self.subTest(remote=remote):
                self.assertEqual(home.has_credentials(remote), expected)

    def test_relative_paths_become_absolute(self):
        self.assertEqual(self.resolve("./data.git"), str(self.root / "data.git"))
        self.assertEqual(self.resolve("../d", cwd=self.root / "a"), str(self.root / "d"))
        self.assertEqual(self.resolve("/abs/d"), "/abs/d")
        self.assertEqual(self.resolve("C:\\repos\\d"), "C:\\repos\\d")

    def test_relative_origin_is_relative_to_the_repo_root(self):
        repo = self.repo("../remotes/grun.git")
        (repo / "sub").mkdir()
        self.assertEqual(self.resolve(cwd=repo / "sub"), str(self.root / "remotes" / "gvsd-data.git"))

    def test_derivation(self):
        for origin, expected in (
                ("git@github.com:zeldris/grun.git", "git@github.com:zeldris/gvsd-data.git"),
                ("git@github.com:zeldris/grun", "git@github.com:zeldris/gvsd-data"),
                ("host.example:grun.git", "host.example:gvsd-data.git"),
                ("ssh://git@github.com/zeldris/grun.git", "ssh://git@github.com/zeldris/gvsd-data.git"),
                ("https://github.com/zeldris/grun", "https://github.com/zeldris/gvsd-data"),
                ("https://github.com/zeldris/grun.git/", "https://github.com/zeldris/gvsd-data.git"),
                ("https://github.com/zeldris/grun/", "https://github.com/zeldris/gvsd-data"),
                ("http://u@127.0.0.1:81/git/z/grun", "http://u@127.0.0.1:81/git/z/gvsd-data"),
                ("file:///srv/grun.git", "file:///srv/gvsd-data.git"),
                ("/srv/grun.git", "/srv/gvsd-data.git"),
                ("C:\\srv\\grun.git\\", "C:\\srv\\gvsd-data.git"),
                ("https://github.com", None), ("https://github.com/", None), ("/", None)):
            with self.subTest(origin=origin):
                self.assertEqual(home.derive_remote(origin), expected)


    def test_origin_without_owner_is_refused(self):
        for origin in ("https://github.com/grun", "https://github.com/grun.git/", "ssh://git@github.com/grun"):
            with self.subTest(origin=origin):
                with self.assertRaises(GvsdError) as caught:
                    home.derive_remote(origin)
                self.assertEqual(caught.exception.code, "no_data_repo")
                self.assertIn("has no owner", str(caught.exception))

    def test_owner_case_matches_short_name(self):
        for origin in ("https://github.com/Zeldris/grun", "git@github.com:Zeldris/grun.git",
                       "http://u@127.0.0.1:81/git/Zeldris/grun"):
            with self.subTest(origin=origin):
                derived = home.derive_remote(origin)
                self.assertEqual(derived, home.complete_short(origin, "zeldris/gvsd-data"))
                self.assertEqual(home.clone_path(Path("/h"), derived),
                                 home.clone_path(Path("/h"), home.complete_short(origin, "zeldris/gvsd-data")))


class ClonePathTest(unittest.TestCase):
    def test_name_and_hash(self):
        remote = "git@github.com:z/gvsd-data.git"
        name = "gvsd-data-" + hashlib.sha256(remote.encode()).hexdigest()[:8]
        self.assertEqual(home.clone_path(Path("/h"), remote), Path("/h/clones") / name)
        self.assertEqual(home.lock_path(Path("/h"), remote), Path("/h/clones") / (name + ".lock"))
        self.assertEqual(home.hooks_path(Path("/h")), Path("/h/no-hooks"))

    def test_two_remotes_do_not_share(self):
        self.assertNotEqual(home.clone_name("a/gvsd-data"), home.clone_name("b/gvsd-data"))

    def test_odd_remotes_give_portable_names(self):
        for remote, prefix in (("host:data.git", "data-"), ("/x/my data?/", "my_data_-"), ("/x/..", "data-"),
                               ("C:\\x\\d.git", "d-"), ("/", "data-")):
            with self.subTest(remote=remote):
                self.assertRegex(home.clone_name(remote), "^" + prefix + "[0-9a-f]{8}$")


if __name__ == "__main__":
    unittest.main()
