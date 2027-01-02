"""Las fixtures de contrato de la app (`app/crates/gvsd-client/tests/fixtures/`): lo que da la CLI real con `--json`.

Un escenario pequeño sobre un remoto local corre cada orden que llama la app (h5-app.md §Contratos) como la llama
ella (`--via gvsd-app`, `--repo` en las que actúan), valida cada documento contra su esquema y lo compara, tras
normalizar lo que cambia en cada ejecución, con la fixture guardada. Un cambio de contrato rompe aquí antes que en
los tests de Rust. Para regenerarlas: `GVSD_WRITE_FIXTURES=1 python3 -B -m unittest tests.test_app_fixtures`.
"""

import json
import os
import re
import unittest
from pathlib import Path

from gvsd import git, ids, schemas
from tests.test_cli_messages import MessagesTestCase
from tests.test_change import GVOICE, GWORLD
from tests.test_cli_publish import PublishTestCase
from tests.test_fetch import commit_files

FIXTURES = Path(__file__).resolve().parents[1] / "app" / "crates" / "gvsd-client" / "tests" / "fixtures"
WRITE = "GVSD_WRITE_FIXTURES"
CHANGE = "change-"  # the fixtures of the Canal `change` come from ChangeFixturesTest
OWN = ("proposal-", "consulta-")  # the ones of v0.7 come from ProposalFixturesTest
REGENERATE = f"{WRITE}=1 python3 -B -m unittest tests.test_app_fixtures"
# Read on import: the tests of the data repo replace the environment while they run.
WRITING = os.environ.get(WRITE) == "1"
VIA = ("--via", "gvsd-app")
GRUN, GART = "acme/galivelop-grun", "acme/gart"

# Lo que cambia en cada ejecución y su marcador fijo (que sigue cumpliendo el esquema).
ULID = re.compile(r"\b[0-7][0-9A-HJKMNP-TV-Z]{25}\b")
INSTANT = re.compile(r"\b[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z\b")
SHA = re.compile(r"\b[0-9a-f]{40}\b")
FIXED_INSTANT = "2000-01-01T00:00:00.000Z"
FIXED_SHA = "0" * 40


class Normalizer:
    """Cambia ULIDs (y sus ids cortos), instantes, shas y la carpeta del test por marcadores fijos.

    Cada ULID recibe un marcador propio por orden de aparición (`00…01`, `00…02`…), igual en todas las fixtures: el
    mismo mensaje se reconoce en el Buzón, la lista y el detalle.
    """

    def __init__(self, root):
        self.root = str(root)
        self.ulids = {}

    def ulid(self, found):
        return self.ulids.setdefault(found, f"{len(self.ulids) + 1:026d}")

    def __call__(self, document):
        text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        for found in ULID.findall(text):
            self.ulid(found)
        for real, marker in self.ulids.items():
            text = text.replace(real, marker)
            text = re.sub(rf"\b([PANCR])-{real[-6:].lower()}\b", rf"\1-{marker[-6:].lower()}", text)
        text = INSTANT.sub(FIXED_INSTANT, text)
        text = SHA.sub(FIXED_SHA, text)
        return text.replace(self.root, "<root>")


class AppFixturesTest(MessagesTestCase):
    def setUp(self):
        super().setUp()
        self.produced = {}
        self.normalize = Normalizer(self.root)

    def write(self, *args, **kwargs):
        return self.succeeds(*args, *VIA, **kwargs)

    def fixture(self, name, document, kind=None):
        """Guarda el documento normalizado con su nombre; si tiene `kind`, primero lo valida contra su esquema."""
        if kind:
            self.assertEqual(document.get("kind"), kind, document)
            self.assertEqual(schemas.validate(document), [], document)
        text = self.normalize(document)
        if kind:  # los marcadores también cumplen el esquema: los tests de Rust leen documentos válidos
            self.assertEqual(schemas.validate(json.loads(text)), [], text)
        self.produced[f"{name}.json"] = text

    def scenario(self):
        """Dos Repos, una Petición con Acuse y respuesta, un Aviso, un Anuncio y un `not_allowed`."""
        self.write("subscribe", "gart", "--repo", "grun")
        request = self.write("send", "gart", "--type", "contrato", "--title", "Need a contract", "--body",
                             "The fields of the contract.", "--repo", "grun")
        self.fixture("write-send", request)
        self.fixture("write-ack", self.write("ack", request["message"], "--repo", "gart"))
        self.fixture("write-reply", self.write("reply", request["message"], "Working on it", "--repo", "gart"))
        self.write("notify", "gart", "--title", "Heads up", "--repo", "grun")
        self.write("announce", "0.4", "--title", "Gart 0.4", "--repo", "gart")

        # `init` takes no `--via` and has no schema; on the remote the setup already marked, `created` is false.
        init = self.succeeds("init", "--data", self.remote)
        init["clone"] = re.sub(r"-[0-9a-f]{8}$", "-00000000", init["clone"])  # the hash comes from the remote path
        self.fixture("init", init)

        self.fixture("repos", self.succeeds("repo", "list", *VIA), "gvsd.repos/1")
        self.fixture("inbox", self.succeeds("inbox", "--repo", "gart", *VIA), "gvsd.inbox/1")
        self.fixture("inboxes", self.succeeds("inbox", "--all", *VIA), "gvsd.inboxes/1")
        self.fixture("list", self.succeeds("list", "--all", *VIA), "gvsd.list/1")
        self.fixture("show", self.succeeds("show", request["short"], *VIA), "gvsd.message/1")

        # El Origen no puede aceptar su propia Petición: la CLI lo niega con el motivo del núcleo.
        code, out, err = self.run_cli("accept", request["message"], "--person", "--repo", "grun", "--json", *VIA)
        self.assertEqual((code, err), (1, ""), out)
        error = json.loads(out)
        self.assertEqual(error["error"]["code"], "not_allowed", out)
        self.assertTrue(error["error"].get("reason"), out)
        self.fixture("error-not-allowed", error)
        self.files_scenario()
        self.message_wait_scenario()

    def message_wait_scenario(self):
        """Una Petición vista en Espera de mensaje de otra abierta; el evento `wait` se escribe a mano.

        Va al final: sus ULIDs reciben los últimos marcadores y las fixtures de arriba no cambian.
        """
        send = ("send", "gart", "--type", "otro", "--repo", "grun")
        other = self.write(*send, "--title", "The other one")
        sent = self.write(*send, "--title", "The one that waits")
        self.write("ack", sent["message"], "--repo", "gart")
        self.hand(sent["message"], "wait", GART, {"wait": {"message": other["message"]}})
        self.fixture("show-wait-message", self.succeeds("show", sent["short"], *VIA), "gvsd.message/1")

    def files_scenario(self):
        """Una Petición `activo` con tres Piezas, entregada, devuelta y entregada otra vez con archivos y una Candidata.

        Va al final: sus ULIDs reciben los últimos marcadores y las fixtures de arriba no cambian.
        """
        pieces = [{"key": "73", "description": "Logo of the app", "format": "png", "width": 512, "height": 512,
                   "path": "assets/logo.png"},
                  {"key": "74", "description": "Hero image", "width": 1920},
                  {"key": "75", "description": "Icon set"}]
        (self.grun / "pieces.json").write_text(json.dumps(pieces), encoding="utf-8")
        sent = self.write("send", "gart", "--type", "activo", "--title", "Brand assets", "--body", "The assets.",
                          "--pieces-file", "pieces.json", "--repo", "grun", cwd=self.grun)
        sha = commit_files(self.gart_tags, {"e/73.png": b"\x89PNG\r\n", "e/74/a.txt": b"uno\r\ndos\n",
                                            "e/74/b.txt": b"x" * 2048, "e/75.svg": b"<svg/>"})
        self.write("ack", sent["message"], "--repo", "gart")
        self.write("accept", sent["message"], "--person", "--repo", "gart")
        code = self.work("gart-code", "https://github.com/acme/gart")
        deliver = ("deliver", sent["message"], "--repo", "gart", "--commit", sha)
        self.write(*deliver, "--piece", "73=e/73.png", "--without", "74", "--without", "75", cwd=code)
        self.write("return", sent["message"], "--reason", "The logo has the wrong colours", "--repo", "grun")
        self.write(*deliver, "--piece", "73=e/73.png", "--candidate", "74=e/74", "--piece", "75=e/75.svg", cwd=code)
        self.fixture("show-files", self.succeeds("show", sent["short"], *VIA), "gvsd.message/1")

    def test_fixtures_match_what_the_cli_gives(self):
        self.scenario()
        if WRITING:
            FIXTURES.mkdir(parents=True, exist_ok=True)
            for stale in FIXTURES.glob("*.json"):
                if stale.name not in self.produced and not stale.name.startswith((CHANGE, *OWN)):
                    stale.unlink()
            for name, text in self.produced.items():
                (FIXTURES / name).write_text(text, encoding="utf-8")
        stored = {path.name for path in FIXTURES.glob("*.json") if not path.name.startswith((CHANGE, *OWN))}
        self.assertEqual(stored, set(self.produced), f"the fixtures in {FIXTURES} differ from the scenario; "
                                                     f"regenerate them with: {REGENERATE}")
        for name, text in sorted(self.produced.items()):
            with self.subTest(fixture=name):
                self.assertEqual((FIXTURES / name).read_text(encoding="utf-8"), text,
                                 f"{name} differs from what the CLI gives (a contract change?); review it and "
                                 f"regenerate the fixtures with: {REGENERATE}")

    def test_normalizer_keeps_one_marker_per_message(self):
        message = ids.new_ulid()
        normalize = Normalizer("/tmp/x")
        first = normalize({"message": message, "short": ids.short_id("request", message),
                           "at": ids.now_instant(), "commit": "a" * 40, "path": "/tmp/x/data"})
        again = normalize({"id": message})
        self.assertEqual(json.loads(first), {"message": "0" * 25 + "1", "short": "P-000001", "at": FIXED_INSTANT,
                                             "commit": FIXED_SHA, "path": "<root>/data"})
        self.assertEqual(json.loads(again), {"id": "0" * 25 + "1"})


class ChangeFixturesTest(PublishTestCase):
    """Las fixtures `change-*` (Canal «Cambio de contrato», v0.6): un cambio con dos Consumidores, una Conformidad, una
    Objeción contestada, publicado y adaptado por uno. Mismo patrón y misma orden de regenerar que `AppFixturesTest`."""

    def setUp(self):
        super().setUp()
        self.produced = {}
        self.normalize = Normalizer(self.root)

    def fixture(self, name, document, kind=None):
        if kind:
            self.assertEqual(schemas.validate(document), [], document)
        text = self.normalize(document)
        if kind:
            self.assertEqual(schemas.validate(json.loads(text)), [], text)
        self.produced[f"{CHANGE}{name}.json"] = text

    def scenario(self):
        write = lambda *args, **kwargs: self.succeeds(*args, *VIA, **kwargs)  # noqa: E731
        sent = self.change()
        short = sent["short"]
        self.fixture("write-change", sent)
        self.fixture("inbox-consumer-ack", write("inbox", "--repo", "gworld"), "gvsd.inbox/1")
        write("ack", short, "--repo", "gworld")
        write("ack", short, "--repo", "gvoice")
        self.fixture("inbox-consumer-decide", write("inbox", "--repo", "gworld"), "gvsd.inbox/1")
        self.fixture("write-agree", write("agree", short, "--repo", "gvoice", "--person", "--reason", "fine"))
        self.fixture("write-object", write("object", short, "--repo", "gworld", "--person", "--reason",
                                           "worlds reads pid on Windows"))
        self.fixture("inbox-owner-answer", write("inbox", "--repo", "owner"), "gvsd.inbox/1")
        write("reply", short, "--objection", "gworld", "pid stays", "--repo", "owner")
        self.fixture("show", write("show", short), "gvsd.message/1")
        write("agree", short, "--repo", "gworld", "--person")
        self.fixture("inbox-owner-publish", write("inbox", "--repo", "owner"), "gvsd.inbox/1")
        write("publish", short, "--commit", self.draft, "--repo", "owner", cwd=self.code)
        self.fixture("inbox-consumer-adapt", write("inbox", "--repo", "gvoice"), "gvsd.inbox/1")
        self.fixture("show-published", write("show", short), "gvsd.message/1")
        # `--version` sin Anuncio solo avisa por stderr: se llama sin `succeeds`.
        code, out, err = self.run_cli("adapt", short, "--repo", "gvoice", "--version", "1.0", "--json", *VIA,
                                      cwd=self.code)
        self.assertEqual(code, 0, out)
        self.assertIn("has not announced version 1.0", err)
        self.fixture("write-adapt", json.loads(out))
        self.fixture("show-adapted", write("show", short), "gvsd.message/1")
        code, out, err = self.run_cli("agree", short, "--person", "--repo", "owner", "--json", *VIA)
        self.assertEqual((code, err), (1, ""), out)
        error = json.loads(out)
        self.assertEqual((error["error"]["code"], error["error"].get("reason")), ("not_allowed", "wrong_repo"), out)
        self.fixture("error-agree", error)
        self.other_scenarios()

    def other_scenarios(self):
        """Lo que el cambio de arriba no cubre: publicado con `--version`, `--without` y `--despite-objections`,
        adaptado con `--commit` y con `--dropped`, un Consumidor que solo vio el cambio, y un cambio cerrado.

        Va al final: sus ULIDs reciben los últimos marcadores y las fixtures de arriba no cambian.
        """
        write = lambda *args, **kwargs: self.succeeds(*args, *VIA, **kwargs)  # noqa: E731
        ours = "schemas/grun.other.2.json"
        draft = self.commit({ours: '{"$id": "grun.other/2"}'})
        self.push()
        for repo in (GWORLD, GVOICE):
            self.declare(repo, "grun.other/1")
        sent = self.succeeds(*self.args("--also", "gart", contract="grun.other/1", to="grun.other/2", commit=draft,
                                        schema=ours), cwd=self.code)
        short = sent["short"]
        write("ack", short, "--repo", "gworld")  # solo lo ha visto
        write("ack", short, "--repo", "gvoice")
        write("object", short, "--repo", "gvoice", "--person", "--reason", "needs the old pid")
        write("reply", short, "--objection", "gvoice", "pid stays", "--repo", "owner")
        self.fixture("show-seen", write("show", short), "gvsd.message/1")
        code, out, err = self.run_cli("publish", short, "--version", "0.5.0", "--without", "gart", "--without",
                                      "gworld", "--despite-objections", "--reason", "it has to go", "--person",
                                      "--repo", "owner", "--json", *VIA, cwd=self.code)
        self.assertEqual(code, 0, out)
        self.assertIn("has not announced version 0.5.0", err)
        self.fixture("write-publish", json.loads(out))
        self.tags_remote("gvoice")
        mine = self.work("gvoice-code", "https://github.com/acme/gvoice")
        for args in (("checkout", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@x")):
            git.run(*args, cwd=mine)
        (mine / "a.txt").write_text("a", encoding="utf-8")
        git.run("add", "-A", cwd=mine)
        git.run("commit", "-q", "-m", "x", cwd=mine)
        sha = git.run("rev-parse", "HEAD", cwd=mine).stdout.strip()
        git.run("push", "-q", "origin", "main", cwd=mine)
        self.fixture("write-adapt-commit", write("adapt", short, "--repo", "gvoice", "--commit", sha, cwd=mine))
        self.succeeds("consumes", "remove", "grun.other/1", "--repo", "gworld")
        self.fixture("write-adapt-dropped", write("adapt", short, "--repo", "gworld", "--dropped", cwd=self.code))
        self.fixture("show-adapted-commit-dropped", write("show", short), "gvsd.message/1")
        # gworld still declares grun.lock/1: a compatible change reaches it alone, and the Dueño closes it.
        quiet = self.succeeds(*self.args(to=None, schema="lock.md"), cwd=self.code)
        write("publish", quiet["short"], "--commit", self.draft, "--repo", "owner", cwd=self.code)
        self.fixture("write-close", write("close", quiet["short"], "--repo", "owner", "--person", "--reason",
                                          "not needed any more"))
        self.fixture("show-closed", write("show", quiet["short"]), "gvsd.message/1")

    def test_change_fixtures_match_what_the_cli_gives(self):
        self.scenario()
        if WRITING:
            FIXTURES.mkdir(parents=True, exist_ok=True)
            for stale in FIXTURES.glob(f"{CHANGE}*.json"):
                if stale.name not in self.produced:
                    stale.unlink()
            for name, text in self.produced.items():
                (FIXTURES / name).write_text(text, encoding="utf-8")
        stored = {path.name for path in FIXTURES.glob(f"{CHANGE}*.json")}
        self.assertEqual(stored, set(self.produced), f"the fixtures in {FIXTURES} differ from the scenario; "
                                                     f"regenerate them with: {REGENERATE}")
        for name, text in sorted(self.produced.items()):
            with self.subTest(fixture=name):
                self.assertEqual((FIXTURES / name).read_text(encoding="utf-8"), text,
                                 f"{name} differs from what the CLI gives (a contract change?); review it and "
                                 f"regenerate the fixtures with: {REGENERATE}")


class ProposalFixturesTest(MessagesTestCase):
    """Las fixtures `proposal-*` y `consulta-*` (v0.7): una Propuesta diferida, aceptada y aplicada, y una Consulta
    con su alcance, su plazo y su respuesta. Mismo patrón y misma orden de regenerar que `AppFixturesTest`."""

    def setUp(self):
        super().setUp()
        self.produced = {}
        self.normalize = Normalizer(self.root)

    def fixture(self, name, document, kind=None):
        if kind:
            self.assertEqual(schemas.validate(document), [], document)
        text = self.normalize(document)
        if kind:
            self.assertEqual(schemas.validate(json.loads(text)), [], text)
        self.produced[f"{name}.json"] = text

    def write(self, *args, **kwargs):
        return self.succeeds(*args, *VIA, **kwargs)

    def scenario(self):
        sent = self.write("propose", "gart", "--title", "Add a rule", "--body", "Why it helps.", "--repos", GRUN,
                          "--commit", "0123abc", "--repo", "grun")
        self.fixture("proposal-write-propose", sent)
        short, message = sent["short"], sent["message"]
        self.fixture("proposal-inbox-ack", self.write("inbox", "--repo", "gart"), "gvsd.inbox/1")
        self.write("ack", message, "--repo", "gart")
        self.write("defer", message, "--person", "--reason", "next quarter", "--repo", "gart")
        self.fixture("proposal-inbox-decide", self.write("inbox", "--repo", "gart"), "gvsd.inbox/1")
        self.fixture("proposal-show-deferred", self.write("show", short), "gvsd.message/1")
        self.write("accept", message, "--person", "--repo", "gart")
        self.fixture("proposal-inbox-apply", self.write("inbox", "--repo", "gart"), "gvsd.inbox/1")
        self.fixture("proposal-write-apply", self.write("apply", message, "--version", "0.12.0", "--repo", "gart"))
        self.fixture("proposal-show-applied", self.write("show", short), "gvsd.message/1")
        self.fixture("proposal-list", self.write("list", "--channel", "proposal", "--all"), "gvsd.list/1")
        self.consulta_scenario()

    def consulta_scenario(self):
        """Va al final: sus ULIDs reciben los últimos marcadores y las fixtures de arriba no cambian."""
        sent = self.write("send", "gart", "--type", "consulta", "--title", "How does gart pick a font?", "--body",
                          "Where is the choice made?", "--path", "src/fonts.rs", "--path", "docs", "--commit",
                          "0123abc", "--deadline", "9999-12-31", "--repo", "grun")
        short, message = sent["short"], sent["message"]
        self.fixture("consulta-inbox", self.write("inbox", "--repo", "gart"), "gvsd.inbox/1")
        self.fixture("consulta-show", self.write("show", short), "gvsd.message/1")
        self.write("ack", message, "--repo", "gart")
        self.write("accept", message, "--person", "--repo", "gart")
        answer = "It is chosen in src/fonts.rs by the first match.\nSee also docs/fonts.md."
        self.write("deliver", message, "--answer", answer, "--repo", "gart")
        self.fixture("consulta-show-answered", self.write("show", short), "gvsd.message/1")

    def test_proposal_fixtures_match_what_the_cli_gives(self):
        self.scenario()
        mine = lambda path: path.name.startswith(OWN)  # noqa: E731
        if WRITING:
            FIXTURES.mkdir(parents=True, exist_ok=True)
            for stale in FIXTURES.glob("*.json"):
                if mine(stale) and stale.name not in self.produced:
                    stale.unlink()
            for name, text in self.produced.items():
                (FIXTURES / name).write_text(text, encoding="utf-8")
        stored = {path.name for path in FIXTURES.glob("*.json") if mine(path)}
        self.assertEqual(stored, set(self.produced), f"the fixtures in {FIXTURES} differ from the scenario; "
                                                     f"regenerate them with: {REGENERATE}")
        for name, text in sorted(self.produced.items()):
            with self.subTest(fixture=name):
                self.assertEqual((FIXTURES / name).read_text(encoding="utf-8"), text,
                                 f"{name} differs from what the CLI gives (a contract change?); review it and "
                                 f"regenerate the fixtures with: {REGENERATE}")


if __name__ == "__main__":
    unittest.main()
