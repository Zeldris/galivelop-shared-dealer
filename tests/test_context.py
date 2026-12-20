import tempfile
import unittest
from pathlib import Path

from gvsd import context, core, git, ids
from gvsd.errors import GvsdError

AT = "2026-12-05T15:32:07.123Z"
REPOS = {"acme/galivelop-grun": {"short": "grun"}, "acme/gart": {"short": "gart"}}


def created(ulid, channel="request", at=AT, **data):
    body = {"channel": channel, "title": "t"}
    if channel == "request":
        body.update(to="acme/gart", request_type="otro")
    elif channel in ("notice", "proposal"):
        body.update(to="acme/gart")
        if channel == "proposal":
            body.update(body="b")
    else:
        body.update(version="1.0")
    body.update(data)
    return {"kind": "gvsd.event/1", "id": ids.new_ulid(), "message": ulid, "event": "created", "at": at,
            "repo": "acme/grun", "actor": {"kind": "agent", "via": "t"}, "data": body}


def ulid(suffix, time_ms=1_700_000_000_000):
    """Un ULID válido que acaba en `suffix` (6 caracteres)."""
    return ids.new_ulid(time_ms)[:-6] + suffix


class Failing(unittest.TestCase):
    def fails(self, code, call, *args):
        with self.assertRaises(GvsdError) as caught:
            call(*args)
        self.assertEqual(caught.exception.code, code, caught.exception.message)
        return caught.exception.message


class RepoOfOriginTest(Failing):
    def test_origins_that_name_a_repo(self):
        for origin, expected in (
                ("git@github.com:Acme/Galivelop-Grun.git", "acme/galivelop-grun"),
                ("ssh://git@github.com/acme/grun.git", "acme/grun"),
                ("https://github.com/acme/grun", "acme/grun"),
                ("https://github.com/acme/grun/", "acme/grun"),
                ("https://x-access-token:abc@github.com/Acme/grun.git", "acme/grun"),  # gw-allow-private: URL de ejemplo
                # el proxy de la nube: lo que va antes de owner/nombre se ignora
                ("http://local_proxy@127.0.0.1:41234/git/acme/grun", "acme/grun"),
                ("http://local_proxy@127.0.0.1:41234/git/acme/grun.git", "acme/grun"),
                ("git@host:/srv/git/acme/grun.git", "acme/grun"),
                ("host:acme/grun", "acme/grun")):
            with self.subTest(origin=origin):
                self.assertEqual(context.repo_of_origin(origin), expected)

    def test_origins_that_do_not(self):
        for origin in (None, "", "/srv/git/acme/grun.git", "./acme/grun", "../grun.git", "file:///srv/acme/grun.git",
                       "C:/work/acme/grun", "https://github.com/grun", "https://github.com/", "git@github.com:grun.git",
                       "https://github.com/acme/grun name"):
            with self.subTest(origin=origin):
                message = self.fails("not_in_repo", context.repo_of_origin, origin)
                self.assertIn("--repo", message)

    def test_the_message_does_not_carry_the_origin(self):
        message = self.fails("not_in_repo", context.repo_of_origin, "https://user:hunter22@host/grun")
        self.assertNotIn("hunter22", message)

    def test_reference_from_the_option_or_the_origin(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder).resolve()
            self.assertEqual(context.acting_reference(" grun ", work), "grun")
            self.fails("not_in_repo", context.acting_reference, None, work)  # ni siquiera es un repo
            git.run("init", "-q", cwd=work)
            self.fails("not_in_repo", context.acting_reference, None, work)  # sin origin
            git.run("remote", "add", "origin", str(work / "other.git"), cwd=work)
            self.fails("not_in_repo", context.acting_reference, None, work)  # origin local
            git.run("remote", "set-url", "origin", "git@github.com:Acme/Grun.git", cwd=work)
            self.assertEqual(context.acting_reference(None, work), "acme/grun")
            self.assertEqual(context.acting_reference("other/x", work), "other/x")  # --repo manda
            self.fails("usage", context.acting_reference, "  ", work)


class ResolveRepoTest(Failing):
    def test_full_name_is_lowercased_and_need_not_be_registered(self):
        self.assertEqual(context.resolve_repo("Acme/Galivelop-Grun", REPOS), "acme/galivelop-grun")
        self.assertEqual(context.resolve_repo("other/new", REPOS), "other/new")
        self.assertEqual(context.resolve_repo("other/new", {}), "other/new")

    def test_a_git_suffix_is_dropped_like_in_the_origin(self):
        self.assertEqual(context.parse_repo("Acme/Gart.GIT"), "acme/gart")
        self.assertEqual(context.resolve_repo("acme/gart.git", {}), "acme/gart")
        self.assertIn("not a repo name", self.fails("usage", context.parse_repo, "acme/.git"))

    def test_short_name_of_a_registered_repo(self):
        self.assertEqual(context.resolve_repo("grun", REPOS), "acme/galivelop-grun")
        self.assertEqual(context.resolve_repo(" GART ", REPOS), "acme/gart")

    def test_unknown_short_name_says_what_is_registered(self):
        message = self.fails("unknown_repo", context.resolve_repo, "nope", REPOS)
        self.assertIn("gart, grun", message)
        self.assertIn("gvsd repo add", message)
        self.assertIn("none", self.fails("unknown_repo", context.resolve_repo, "nope", {}))

    def test_a_bad_name_is_a_usage_error(self):
        for text in ("a/b/c", "a/", "/b", "ac me/x"):
            with self.subTest(text=text):
                self.fails("usage", context.resolve_repo, text, REPOS)


class ResolveMessageTest(Failing):
    def setUp(self):
        self.request = ulid("7F3A2C")
        self.notice = ulid("7F3A2D")
        self.announcement = ulid("0A0A0A")
        self.other = ulid("0A0B0B")
        self.result = core.compute([
            created(self.request), created(self.notice, "notice"), created(self.announcement, "announcement"),
            created(self.other, "notice")])
        self.assertEqual(sorted(self.result.messages), sorted([self.request, self.notice, self.announcement,
                                                               self.other]))

    def find(self, text):
        return context.resolve_message(text, self.result).id

    def test_full_id(self):
        self.assertEqual(self.find(self.request), self.request)
        self.assertEqual(self.find(self.request.lower()), self.request)
        self.assertEqual(self.find(f"  {self.request} "), self.request)

    def test_short_id_checks_the_channel_letter(self):
        self.assertEqual(self.find("P-7f3a2c"), self.request)
        self.assertEqual(self.find("p-7F3A2C"), self.request)
        self.assertEqual(self.find("A-7f3a2d"), self.notice)
        self.assertEqual(self.find("N-0a0a0a"), self.announcement)

    def test_proposal_letter_is_r(self):
        proposal = ulid("7F3A2E")
        self.result = core.compute([created(self.request), created(proposal, "proposal")])
        self.assertEqual(self.find("R-7f3a2e"), proposal)
        self.assertEqual(self.find("r-7F3A2E"), proposal)
        message = self.fails("unknown_message", self.find, "P-7f3a2e")
        self.assertIn("R-7f3a2e", message)

    def test_wrong_letter_is_unknown_and_says_the_right_one(self):
        message = self.fails("unknown_message", self.find, "A-7f3a2c")
        self.assertIn("P-7f3a2c", message)
        self.fails("unknown_message", self.find, "P-7f3a2d")

    def test_six_characters_alone(self):
        self.assertEqual(self.find("7f3a2c"), self.request)
        self.assertEqual(self.find("7F3A2D"), self.notice)

    def test_ambiguous_suffix_lists_the_full_ids(self):
        twin = ulid("7F3A2C", 1_700_000_100_000)
        self.result = core.compute([created(self.request), created(twin), created(self.notice, "notice")])
        message = self.fails("ambiguous_id", self.find, "7f3a2c")
        self.assertIn(self.request, message)
        self.assertIn(twin, message)
        self.assertNotIn(self.notice, message)
        self.fails("ambiguous_id", self.find, "P-7f3a2c")
        self.assertEqual(self.find(twin), twin)  # el ULID entero desambigua

    def test_same_suffix_in_two_channels_is_ambiguous_without_a_letter_only(self):
        twin = ulid("7F3A2C", 1_700_000_100_000)
        self.result = core.compute([created(self.request), created(twin, "notice")])
        self.fails("ambiguous_id", self.find, "7f3a2c")
        self.assertEqual(self.find("P-7f3a2c"), self.request)
        self.assertEqual(self.find("A-7f3a2c"), twin)

    def test_unknown(self):
        self.fails("unknown_message", self.find, "P-000000")
        self.fails("unknown_message", self.find, "000000")
        self.fails("unknown_message", self.find, ulid("ABCDEF"))
        self.fails("unknown_message", context.resolve_message, "7f3a2c", core.compute([]))

    def test_not_an_id(self):
        for text in ("", "7f3a2", "7f3a2cc", "X-7f3a2c", "P7f3a2c", "7f3a-c"):
            with self.subTest(text=text):
                self.fails("usage", self.find, text)


class ActorTest(Failing):
    def test_via_option_then_environment_then_default(self):
        self.assertEqual(context.resolve_via("sesion", {"GVSD_VIA": "env"}), "sesion")
        self.assertEqual(context.resolve_via(None, {"GVSD_VIA": " env "}), "env")
        self.assertEqual(context.resolve_via(None, {"GVSD_VIA": " "}), "gvsd-cli")
        self.assertEqual(context.resolve_via(None, {}), "gvsd-cli")
        self.fails("usage", context.resolve_via, "  ", {})

    def test_actor(self):
        self.assertEqual(context.actor("agent", "x"), {"kind": "agent", "via": "x"})
        self.assertEqual(context.actor("person", "x"), {"kind": "person", "via": "x"})
        with self.assertRaises(ValueError):
            context.actor("robot", "x")


class ChangeId(unittest.TestCase):
    def test_the_short_id_of_a_contract_change(self):
        full = ulid("7F3A2C")
        data = {"channel": "change", "title": "t", "body": "b", "consumers": ["acme/gart"],
                "contract": {"current": "grun.lock/1", "next": "grun.lock/2", "breaking": True},
                "draft": {"commit": "abc1234", "schema": "s.json"}}
        result = core.compute([dict(created(full), data=data)])
        for given in (full, "C-7f3a2c", "c-7F3A2C", "7f3a2c"):
            self.assertEqual(context.resolve_message(given, result).id, full)
        with self.assertRaisesRegex(GvsdError, "did you mean C-7f3a2c"):
            context.resolve_message("P-7f3a2c", result)


if __name__ == "__main__":
    unittest.main()
