import http.client
import os
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from gvsd import privacy
from gvsd.errors import GvsdError

REMOTE = "git@github.com:zeldris/gvsd-data.git"
PUBLIC_BODY = b'{"private": false}'
PRIVATE_BODY = b'{"private": true}'


def answer(status, body=b""):
    return lambda url, headers, timeout: (status, body)


def broken(exception):
    def query(url, headers, timeout):
        raise exception
    return query


def never(url, headers, timeout):
    raise AssertionError(f"queried {url}")


class UrlTest(unittest.TestCase):
    def test_github_forms(self):
        for remote in ("https://github.com/zeldris/gvsd-data", "https://github.com/zeldris/gvsd-data.git",
                       "https://github.com/zeldris/gvsd-data.git/", "https://x-token@github.com/zeldris/gvsd-data",  # gw-allow-private: URL de ejemplo
                       REMOTE, "git@github.com:zeldris/gvsd-data", "github.com:zeldris/gvsd-data",
                       "ssh://git@github.com/zeldris/gvsd-data.git", "ssh://git@github.com:22/zeldris/gvsd-data",
                       "ssh://git@ssh.github.com:443/zeldris/gvsd-data", "https://GitHub.com./zeldris/gvsd-data"):
            with self.subTest(remote=remote):
                self.assertEqual(privacy.github_repo(remote), ("zeldris", "gvsd-data"))

    def test_not_github_is_not_queried(self):
        for remote in ("https://github.com.evil.com/o/r", "https://evilgithub.com/o/r", "git@github.com.evil.com:o/r",
                       "https://github.com@evil.com/o/r", "https://evil.com/github.com/o/r", "/srv/github.com/o/r",  # gw-allow-private: host parecido de ejemplo
                       "./github.com:o/r", "C:\\github.com\\r", "file://github.com/o/r", "git@gitlab.com:o/r",
                       "http://127.0.0.1:81/git/o/r", "/tmp/data.git", "https://[bad/o/r"):
            with self.subTest(remote=remote):
                self.assertIsNone(privacy.check(remote, never))
                self.assertIsNone(privacy.require_private(remote, strict=True, query=never))

    def test_github_with_an_odd_path_is_unknown_without_query(self):
        for remote in ("https://github.com/o", "https://github.com/o/r/extra", "git@github.com:o/..",
                       "https://github.com/o/r%20"):
            with self.subTest(remote=remote):
                self.assertEqual(privacy.check(remote, never), privacy.UNKNOWN)


class AliasTest(unittest.TestCase):
    def test_insteadof_alias_to_github_is_checked(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            config = os.path.join(folder, "gitconfig")
            with open(config, "w") as handle:
                handle.write('[url "https://github.com/"]\n insteadOf = gh:\n')
            with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": config, "GIT_CONFIG_NOSYSTEM": "1"}):
                self.assertEqual(privacy.check("gh:zeldris/gvsd-data", answer(200, PUBLIC_BODY)), privacy.PUBLIC)
                with self.assertRaises(GvsdError) as caught:
                    privacy.require_private("gh:zeldris/gvsd-data", strict=True, query=answer(200, PUBLIC_BODY))
                self.assertEqual(caught.exception.code, "public_repo")
                self.assertIsNone(privacy.check("gl:zeldris/gvsd-data", never))

    def test_alias_of_a_github_remote_is_the_one_checked(self):
        import tempfile
        queried = []

        def query(url, headers, timeout):
            queried.append(url)
            return (200, PUBLIC_BODY) if "/acme-public/" in url else (404, b"")
        remote = "https://github.com/acme/gvsd-data"
        with tempfile.TemporaryDirectory() as folder:
            config = os.path.join(folder, "gitconfig")
            with open(config, "w") as handle:
                handle.write('[url "https://github.com/acme-public/"]\n insteadOf = https://github.com/acme/\n'
                             '[url "/srv/mirror/"]\n insteadOf = https://github.com/mirrored/\n')
            with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": config, "GIT_CONFIG_NOSYSTEM": "1",
                                              "HOME": folder, "XDG_CONFIG_HOME": folder}):
                self.assertEqual(privacy.check(remote, query), privacy.PUBLIC)
                self.assertEqual(queried, [f"{privacy.API}acme-public/gvsd-data"])
                with self.assertRaises(GvsdError) as caught:
                    privacy.require_private(remote, strict=True, query=query)
                self.assertEqual(caught.exception.code, "public_repo")
                self.assertIn(remote, caught.exception.message)  # el mensaje nombra el remoto dado
                # Un alias que saca el remoto de GitHub: git no sube a GitHub, no hay consulta.
                self.assertIsNone(privacy.check("https://github.com/mirrored/gvsd-data", never))

    def test_deeply_nested_json_is_unknown(self):
        body = b"[" * 100000 + b"]" * 100000
        self.assertEqual(privacy.check(REMOTE, answer(200, body)), privacy.UNKNOWN)


class CheckTest(unittest.TestCase):
    def test_query_is_anonymous(self):
        calls = []

        def query(url, headers, timeout):
            calls.append((url, headers, timeout))
            return 404, b""

        self.assertEqual(privacy.check("https://x-token@github.com/zeldris/gvsd-data.git", query), privacy.PRIVATE)  # gw-allow-private: URL de ejemplo
        url, headers, timeout = calls[0]
        self.assertEqual((url, timeout), ("https://api.github.com/repos/zeldris/gvsd-data", 10))
        self.assertEqual(headers["User-Agent"], "gvsd")
        self.assertNotIn("authorization", [name.lower() for name in headers])

    def test_statuses(self):
        for status, expected in ((200, "public"), (404, "private"), (403, "unknown"), (429, "unknown"),
                                 (500, "unknown"), (301, "unknown"), (204, "unknown")):
            with self.subTest(status=status):
                self.assertEqual(privacy.check(REMOTE, answer(status, PUBLIC_BODY)), expected)

    def test_no_network(self):
        for exception in (urllib.error.URLError("down"), TimeoutError(), ConnectionResetError(),
                          http.client.RemoteDisconnected("gone"), http.client.BadStatusLine("x")):
            with self.subTest(exception=exception):
                self.assertEqual(privacy.check(REMOTE, broken(exception)), privacy.UNKNOWN)


class RequireTest(unittest.TestCase):
    def test_public_always_fails(self):
        for strict in (True, False):
            with self.assertRaisesRegex(GvsdError, "is public") as caught:
                privacy.require_private(REMOTE, strict=strict, query=answer(200, PUBLIC_BODY))
            self.assertEqual(caught.exception.code, "public_repo")

    def test_private(self):
        self.assertIs(privacy.require_private(REMOTE, strict=True, query=answer(404)), True)

    def test_private_seen_with_credentials(self):
        """Con un proxy que pone credenciales, un repo privado responde 200: decide el campo `private`."""
        self.assertIs(privacy.require_private(REMOTE, strict=True, query=answer(200, PRIVATE_BODY)), True)

    def test_200_without_private_field_is_unknown(self):
        for body in (b"", b"not json", b"[]", b'{"name": "gvsd-data"}', b'{"private": "yes"}'):
            with self.subTest(body=body):
                self.assertEqual(privacy.check(REMOTE, answer(200, body)), privacy.UNKNOWN)

    def test_unknown(self):
        with self.assertRaisesRegex(GvsdError, "cannot tell") as caught:
            privacy.require_private(REMOTE, strict=True, query=answer(403))
        self.assertEqual(caught.exception.code, "privacy_unknown")
        warnings = []
        self.assertIsNone(privacy.require_private(REMOTE, strict=False, query=answer(403), warn=warnings.append))
        self.assertEqual(len(warnings), 1)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.seen.append(dict(self.headers))
        body = PUBLIC_BODY
        self.send_response(int(self.path.strip("/")))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class HttpStatusTest(unittest.TestCase):
    """La consulta de verdad, contra un servidor en esta máquina."""

    def test_status_and_headers(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        server.seen = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}/"
        with mock.patch.dict(os.environ, dict(no_proxy="*", NO_PROXY="*")):
            self.assertEqual(privacy.http_get(base + "200", privacy.HEADERS, 5), (200, PUBLIC_BODY))
            for status in (404, 503):
                self.assertEqual(privacy.http_get(base + str(status), privacy.HEADERS, 5), (status, b""))
        self.assertEqual(server.seen[0]["User-Agent"], "gvsd")
        self.assertNotIn("Authorization", server.seen[0])


if __name__ == "__main__":
    unittest.main()


class SameRepoTest(unittest.TestCase):
    def test_same_repo(self):
        same = [("/x/data.git", "/x/data.git"),
                ("https://github.com/Zeldris/gvsd-data", "git@github.com:zeldris/gvsd-data.git"),
                ("ssh://git@ssh.github.com/zeldris/gvsd-data.git", "https://github.com/zeldris/GVSD-data/"),
                # Otros hosts: el `pushInsteadOf` de ssh a https de siempre, `.git`, barra final, usuario y puerto.
                ("https://gitlab.com/acme/data", "git@gitlab.com:acme/data.git"),
                ("https://GitLab.com/acme/sub/data.git/", "ssh://git@gitlab.com:22/acme/sub/data"),
                ("https://user:secret@example.com/acme/data", "https://example.com/acme/data.git"),
                # El usuario `git` (o ninguno) de ssh frente a https; el mismo usuario y el puerto por defecto en ssh.
                ("https://gitlab.com/g/x", "git@gitlab.com:g/x"), ("git@h.example:data", "ssh://git@h.example/data"),
                ("https://h.example/data", "ssh://h.example/data"),
                ("alice@h.example:/srv/data", "ssh://alice@h.example:22/srv/data.git"),
                ("https://h.example:443/data", "https://h.example/data"),
                # Rutas locales: `file://`, barra final o repetida, `\\` de Windows y la letra de unidad.
                ("/x/data.git", "/x/data.git/"), ("/x/data.git", "file:///x/data.git"),
                ("/x//data.git", "file://localhost/x/data.git/"), ("C:\\x\\d.git", "c:/x/d.git"),
                ("C:/x/d.git", "file:///C:/x/d.git"), ("/x/my data.git", "file:///x/my%20data.git")]
        different = [("/x/data.git", "/x/other.git"),
                     ("https://github.com/zeldris/gvsd-data", "git@github.com:someone/gvsd-data.git"),
                     ("https://github.com/zeldris/gvsd-data", "https://gitlab.com/zeldris/gvsd-data"),
                     # Otro host, otro owner, otra ruta: nunca el mismo, aunque el resto case.
                     ("https://gitlab.com/acme/data", "https://gitlab.example.com/acme/data"),
                     ("https://gitlab.com/acme/data", "git@gitlab.com:evil/data.git"),
                     ("https://gitlab.com/acme/data", "https://gitlab.com/acme/data2"),
                     ("https://gitlab.com/acme/data", "https://gitlab.com/acme/sub/data"),
                     ("https://gitlab.com/acme/data", "https://gitlab.com/ACME/data"),
                     ("https://gitlab.com/acme/data", "/acme/data"),
                     ("https://gitlab.com/acme/data", "https://gitlab.com/acme/x/../data"),
                     ("/x/data", "/x/data.git"), ("/x/data.git", "x/data.git"), ("/x/data.git", "file://host/x/data.git"),
                     ("/x/a/../data.git", "/x/data.git"), ("https://gitlab.com/", "https://gitlab.com/.git"),
                     # Otro usuario de ssh, otro puerto o la carpeta del usuario frente a la raíz: otro repositorio.
                     ("alice@h.example:data.git", "bob@h.example:data.git"),
                     ("ssh://alice@h.example/data", "ssh://bob@h.example/data"),
                     ("ssh://h.example:2222/data", "ssh://h.example/data"),
                     ("https://h.example:8443/data", "https://h.example/data"),
                     ("h.example:data", "ssh://h.example/data"), ("alice@h.example:data", "ssh://alice@h.example/data"),
                     ("ssh://h.example/data", "ssh://git@h.example/data"),
                     ("ssh://alice@h.example/data", "https://h.example/data"),
                     ("bob@h.example:/data", "https://h.example/data"),
                     ("file:///x/data.git", "file://localhost:2222/x/data.git")]
        for first, second in same:
            with self.subTest(first=first, second=second):
                self.assertTrue(privacy.same_repo(first, second))
        for first, second in different:
            with self.subTest(first=first, second=second):
                self.assertFalse(privacy.same_repo(first, second))
