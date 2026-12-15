import json
import unittest
from unittest import mock

from gvsd import ops
from gvsd.errors import GvsdError, Refused
from tests import test_datarepo as base

NOW = "2026-12-06T10:00:00.000Z"


class OpsTestCase(base.DataRepoTestCase):
    def setUp(self):
        super().setUp()
        self.repo = self.ready()
        self.outcome = {}

    def add(self, reference, short=None, now=NOW):
        return self.repo.write(ops.add_repo(reference, short, now, self.outcome))

    def subscribe(self, acting, target, remove=False):
        self.outcome = {}
        return self.repo.write(ops.subscribe(acting, target, remove, self.outcome))

    def docs(self):
        return {repo: dict(doc) for repo, doc in self.repo.read().repos.items()}

    def commits(self):
        return int(base.git.run("rev-list", "--count", "main", cwd=self.remote).stdout)

    def refused(self, code, call, *args, **kwargs):
        before = self.remote_head()
        with self.assertRaises(GvsdError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, caught.exception.message)
        self.assertEqual(self.remote_head(), before)
        return caught.exception.message


class AddRepoTest(OpsTestCase):
    def test_default_short_drops_the_prefix(self):
        for repo, short in (("acme/galivelop-grun", "grun"), ("Acme/Galivelop-GRUN", "grun"), ("acme/gart", "gart"),
                            ("acme/galivelop-", "galivelop-"), ("acme/galivelop-x", "x")):
            with self.subTest(repo=repo):
                self.assertEqual(ops.default_short(repo.lower()), short)

    def test_default_short_fits_the_schema(self):
        long_name = "x" * 39 + "-yz" + "w" * 10
        for repo, short in (("acme/foo.js", "foo-js"), ("acme/galivelop-site.io", "site-io"),
                            ("acme/galivelop-.x", "x"), (f"acme/{long_name}", "x" * 39)):
            with self.subTest(repo=repo):
                self.add(repo)
                self.assertEqual(self.docs()[repo]["short"], short)
                self.assertEqual(self.outcome["action"], "added")

    def test_no_usable_default_short_asks_for_one(self):
        message = self.refused("usage", self.add, "acme/galivelop-._")
        self.assertIn("pass one with --short", message)
        self.assertEqual(self.docs(), {})

    def test_first_registration(self):
        result = self.add("Acme/Galivelop-Grun")
        self.assertEqual(result.paths, ("repos/acme__galivelop-grun.json",))
        self.assertEqual(self.docs(), {"acme/galivelop-grun": {
            "kind": "gvsd.repo/1", "repo": "acme/galivelop-grun", "short": "grun", "added": NOW, "subscriptions": []}})
        self.assertEqual(self.outcome["action"], "added")
        self.assertEqual(self.outcome["repo"], "acme/galivelop-grun")
        message = base.git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()
        self.assertEqual(message, "repo add acme/galivelop-grun as grun")

    def test_explicit_short_is_lowercased(self):
        self.add("acme/grun", "Run")
        self.assertEqual(self.docs()["acme/grun"]["short"], "run")

    def test_same_short_again_writes_nothing(self):
        self.add("acme/galivelop-grun")
        commits = self.commits()
        for short in (None, "grun", "GRUN"):
            with self.subTest(short=short), self.assertRaises(ops.Unchanged) as caught:
                self.add("acme/galivelop-grun", short, now="2027-01-01T00:00:00.000Z")
            self.assertIn("already registered as grun", caught.exception.message)
            self.assertEqual(caught.exception.document["added"], NOW)
        self.assertEqual(self.commits(), commits)

    def test_no_short_keeps_a_custom_one(self):
        self.add("acme/galivelop-grun", "rn")
        with self.assertRaises(ops.Unchanged):
            self.add("acme/galivelop-grun")
        self.assertEqual(self.docs()["acme/galivelop-grun"]["short"], "rn")

    def test_changing_the_short_keeps_added_and_subscriptions(self):
        self.add("acme/galivelop-grun")
        self.add("acme/gart")
        self.subscribe("acme/galivelop-grun", "acme/gart")
        self.add("acme/galivelop-grun", "rn", now="2027-01-01T00:00:00.000Z")
        self.assertEqual(self.outcome["action"], "changed")
        self.assertEqual(self.docs()["acme/galivelop-grun"], {
            "kind": "gvsd.repo/1", "repo": "acme/galivelop-grun", "short": "rn", "added": NOW,
            "subscriptions": ["acme/gart"]})

    def test_short_used_by_another_repo_is_a_duplicate(self):
        self.add("acme/galivelop-grun")
        self.add("acme/gart", "other")
        before = self.docs()
        message = self.refused("duplicate", self.add, "other/grun")
        self.assertIn("acme/galivelop-grun", message)
        self.refused("duplicate", self.add, "acme/gart", "grun")
        self.assertEqual(self.docs(), before)
        self.assertIsInstance(Refused("duplicate", "x"), GvsdError)

    def test_a_short_name_given_as_the_repo_must_exist(self):
        self.add("acme/galivelop-grun")
        self.add("grun", "rn")  # el corto vale para cambiar el de un Repo ya dado de alta
        self.assertEqual(self.docs()["acme/galivelop-grun"]["short"], "rn")
        self.assertIn("gvsd repo add", self.refused("unknown_repo", self.add, "nope"))

    def test_unusable_short_names(self):
        self.add("acme/gart")
        for short in ("a.b", "-x", "a b", "x" * 41, ""):
            with self.subTest(short=short):
                self.refused("usage", self.add, "acme/grun", short)
        self.add("acme/foo.bar", "foobar")
        self.assertEqual(sorted(self.docs()), ["acme/foo.bar", "acme/gart"])

    def test_short_taken_from_another_clone_is_seen_before_writing(self):
        other = self.open("b")
        other.write(base.registers("acme/gart", "grun"))
        self.assertIn("acme/gart", self.refused("duplicate", self.add, "acme/galivelop-grun"))


class SubscribeTest(OpsTestCase):
    def setUp(self):
        super().setUp()
        self.add("acme/galivelop-grun")
        self.add("acme/gart")

    def test_subscribe_and_remove(self):
        result = self.subscribe("acme/galivelop-grun", "gart")
        self.assertEqual(result.paths, ("repos/acme__galivelop-grun.json",))
        self.assertEqual((self.outcome["action"], self.outcome["repo"], self.outcome["target"]),
                         ("added", "acme/galivelop-grun", "acme/gart"))
        self.assertEqual(self.docs()["acme/galivelop-grun"]["subscriptions"], ["acme/gart"])
        self.assertEqual(self.docs()["acme/gart"]["subscriptions"], [])
        self.subscribe("grun", "Acme/Gart", remove=True)
        self.assertEqual(self.outcome["action"], "removed")
        self.assertEqual(self.docs()["acme/galivelop-grun"]["subscriptions"], [])
        message = base.git.run("log", "-1", "--format=%s", "main", cwd=self.remote).stdout.strip()
        self.assertEqual(message, "unsubscribe acme/galivelop-grun from acme/gart")

    def test_repeated_subscription_and_removal_of_a_missing_one_write_nothing(self):
        self.subscribe("acme/galivelop-grun", "acme/gart")
        commits = self.commits()
        with self.assertRaises(ops.Unchanged) as caught:
            self.subscribe("acme/galivelop-grun", "acme/gart")
        self.assertIn("already subscribed to acme/gart", caught.exception.message)
        self.subscribe("acme/galivelop-grun", "acme/gart", remove=True)
        commits += 1
        with self.assertRaises(ops.Unchanged) as caught:
            self.subscribe("acme/galivelop-grun", "acme/gart", remove=True)
        self.assertIn("is not subscribed to acme/gart", caught.exception.message)
        self.assertEqual(self.commits(), commits)

    def test_unregistered_repos_say_which_command_is_missing(self):
        message = self.refused("unknown_repo", self.subscribe, "acme/new", "acme/gart")
        self.assertIn("gvsd repo add acme/new", message)
        message = self.refused("unknown_repo", self.subscribe, "acme/gart", "acme/new")
        self.assertIn("gvsd repo add acme/new", message)
        self.refused("unknown_repo", self.subscribe, "acme/gart", "nope")  # un corto que no existe
        self.refused("unknown_repo", self.subscribe, "nope", "acme/gart")

    def test_removing_needs_only_the_acting_repo(self):
        with self.assertRaises(ops.Unchanged):
            self.subscribe("acme/gart", "acme/new", remove=True)

    def test_a_repo_does_not_subscribe_to_itself(self):
        self.refused("not_allowed", self.subscribe, "acme/gart", "gart")

    def test_the_file_is_a_valid_repo_document(self):
        self.subscribe("acme/galivelop-grun", "acme/gart")
        text = base.git.run("show", "main:repos/acme__galivelop-grun.json", cwd=self.remote).stdout
        self.assertEqual(json.loads(text)["subscriptions"], ["acme/gart"])


class BadContentTest(OpsTestCase):
    ACTOR = {"kind": "agent", "via": "test"}

    def test_explain_names_the_piece_or_the_path(self):
        self.add("acme/a")
        self.add("acme/b")
        pieces = [{"key": "k1", "description": "x"}, {"key": "k1", "description": "y"}]
        message = self.refused("not_allowed", lambda: self.repo.write(ops.create(
            "acme/a", "request", "acme/b", "T", None, "activo", None, self.ACTOR, {}, pieces=pieces)))
        self.assertIn("(bad_content): the piece key 'k1' is repeated", message)

    def event(self, **data):
        return {"event": "deliver", "data": data}

    def test_explain_bad_content_cases(self):
        sha = "a" * 64
        item = lambda path, **kw: dict({"path": path, "size": 1, "sha256": sha}, **kw)
        message = mock.Mock(pieces=[{"key": "73", "description": "x"}])
        cases = (({"files": [item("/etc/x")]}, "the file path '/etc/x' must be relative"),
                 ({"files": [item("a/../b")]}, "the file path 'a/../b' must be relative"),
                 ({"files": [item("a"), item("a")]}, "the file path 'a' is repeated"),
                 ({"files": [item("a", piece="99")]}, "the file 'a' is for the piece '99', which the request does not have"),
                 ({"pieces": [{"key": "k"}, {"key": "k"}]}, "the piece key 'k' is repeated"))
        for data, text in cases:
            self.assertTrue(ops._explain_bad_content(self.event(**data), message).startswith(text), text)
        self.assertEqual(ops._explain_bad_content(self.event(), message), "the content of the event is not valid")


class CheckPiecesTest(unittest.TestCase):
    MESSAGE = type("M", (), {"pieces": [{"key": "73"}, {"key": "74"}]})()

    def check(self, keys, without=()):
        ops._check_pieces(self.MESSAGE, "P-x", keys, without)

    def raised(self, keys, without=()):
        with self.assertRaises(GvsdError) as caught:
            self.check(keys, without)
        return caught.exception

    def test_complete_deliveries_pass(self):
        self.check({"73": "a", "74": "b"})
        self.check({"73": "a"}, ["74"])

    def test_a_missing_piece_lists_the_keys(self):
        error = self.raised({"74": "b"})
        self.assertEqual(error.code, "missing_piece")
        self.assertIn("no file for the pieces 73: give them", error.message)

    def test_unknown_keys_and_a_without_that_has_a_file(self):
        error = self.raised({"73": "a", "74": "b", "9": "e/x"})
        self.assertEqual((error.code, error.reason), ("not_allowed", "bad_content"))
        self.assertIn("'e/x' is for the piece '9'", error.message)
        error = self.raised({"73": "a", "74": "b"}, ["9"])
        self.assertEqual(error.code, "usage")
        self.assertIn("no piece with that key", error.message)
        self.assertEqual(self.raised({"73": "a", "74": "b"}, ["73"]).code, "usage")


if __name__ == "__main__":
    unittest.main()
