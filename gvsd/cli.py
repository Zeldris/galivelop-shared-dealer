"""La CLI `gvsd`; en H2 solo `init` (`docs/design/h2-repo-datos.md`, «`gvsd init`»).

Todo lo que se imprime pasa por `Redactor`: un remoto puede llevar una contraseña o un token (el `origin` de una
sesión en la nube) y no sale en ninguna salida. `config.json` y el clon guardan el remoto entero, como git.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from typing import Callable, List, Mapping, Optional, Sequence, TextIO
from urllib.parse import unquote

from gvsd import git, home as homes, privacy
from gvsd.datarepo import DataRepo
from gvsd.errors import GvsdError

GH = "gh"
GH_TIMEOUT = 60.0
HIDDEN = "***"
_USERINFO = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*)://(?P<userinfo>[^/\s'\"<>]*)@")
_SSH_SCHEMES = {"ssh", "git+ssh", "ssh+git"}
# Un secreto más corto se tapa solo dentro de su URL: suelto, taparlo destrozaría el mensaje.
_MIN_PASSWORD = 4
_MIN_USER = 8

# Los argumentos de `gh` -> su resultado; lanza OSError si no se puede ejecutar y TimeoutExpired si no acaba.
Gh = Callable[[Sequence[str]], git.GitResult]


class Redactor:
    """Tapa la parte secreta del `usuario:contraseña@` de las URL, y sus secretos aunque salgan sueltos."""

    def __init__(self) -> None:
        self._secrets: set = set()

    def learn(self, text: str) -> None:
        for match in _USERINFO.finditer(text):
            user, _, password = match["userinfo"].partition(":")
            # Con contraseña, el usuario es un nombre (suele ser el `owner`); sin ella, en http puede ser un token.
            if password:
                secret, shortest = password, _MIN_PASSWORD
            elif match["scheme"].lower() not in _SSH_SCHEMES:
                secret, shortest = user, _MIN_USER
            else:
                continue
            if len(secret) >= shortest:
                self._secrets.update({secret, unquote(secret)})

    def __call__(self, text: str) -> str:
        self.learn(text)
        for secret in sorted(self._secrets, key=len, reverse=True):
            text = text.replace(secret, HIDDEN)
        return _USERINFO.sub(_hide, text)


def _hide(match: re.Match) -> str:
    scheme = match["scheme"]
    user, colon, _ = match["userinfo"].partition(":")
    if scheme.lower() not in _SSH_SCHEMES:
        return f"{scheme}://{HIDDEN}@"
    return f"{scheme}://{user}{':' + HIDDEN if colon else ''}@"


def run_gh(args: Sequence[str]) -> git.GitResult:
    """El `gh` de verdad, sin preguntas y contra github.com; pasado el tiempo límite muere su grupo de procesos."""
    env = dict(os.environ, GH_HOST="github.com", GH_PROMPT_DISABLED="1")
    process = subprocess.Popen(
        [GH, *args], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace", **git._group_options(sys.platform))
    try:
        stdout, stderr = process.communicate(timeout=GH_TIMEOUT)
    except BaseException:
        git._stop(process)
        raise
    return git.GitResult(process.returncode, stdout, stderr)


def init(repo: DataRepo, *, create: bool, gh: Gh) -> dict:
    """Los pasos 2 a 6 de `gvsd init`; devuelve el documento de `--json`, sin redactar."""
    if not repo.reachable():
        _create(repo.remote, create, gh)
    result = repo.init()
    # Un remoto con credenciales sacado del `origin` no se escribe en disco: se vuelve a derivar en cada orden.
    stored = not (repo.source == "origin" and homes.has_credentials(repo.remote))
    if stored:
        homes.write_config(repo.home, repo.remote)
    return {"data": repo.remote, "clone": str(result.clone), "branch": result.branch, "created": result.created,
            "private": result.private, "stored": stored}


def _create(remote: str, create: bool, gh: Gh) -> None:
    """Para un remoto que no responde: con `--create` y de GitHub, lo crea privado; si no, `no_remote`."""
    silent = f"the data repo {remote} does not answer to git ls-remote"
    github = privacy.github_repo(remote)
    if github is None:
        why = "; --create only works with a github.com owner/name remote" if create else ""
        raise GvsdError("no_remote", f"{silent}{why}. Create it as a private repository where it lives (a local "
                                     f"one: git init --bare <path>) or check the address and your credentials")
    args = ["repo", "create", f"{github[0]}/{github[1]}", "--private"]
    how = f"create it with `{GH} {' '.join(args)}`"
    if not create:
        raise GvsdError("no_remote", f"{silent}. If it does not exist, {how} or run gvsd init --create; if it "
                                     f"does, check your credentials")
    try:
        result = gh(args)
    except FileNotFoundError as exc:
        raise GvsdError("no_remote", f"{silent} and {GH} is not installed: install it and {how}, or create it as "
                                     f"a private repository on github.com") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GvsdError("no_remote", f"{silent} and {GH} could not run ({exc}): {how} by hand") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise GvsdError("no_remote", f"{silent} and `{GH} {' '.join(args)}` failed ({result.returncode}): {detail}")


class _Parser(argparse.ArgumentParser):
    """Sin abreviaturas (`--cre` no crea nada) y con los errores de uso como `GvsdError`."""

    def __init__(self, *args, **kwargs) -> None:
        kwargs["allow_abbrev"] = False
        super().__init__(*args, **kwargs)

    def error(self, message: str):
        raise GvsdError("usage", f"{message} ({self.format_usage().strip()})")


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="gvsd", description="GVSDealer: messages between repos.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    command = commands.add_parser("init", help="set up the data repo", description="Set up the data repo.")
    command.add_argument("--data", metavar="REMOTE", help="data repo: git URL, path or owner/name")
    command.add_argument("--create", action="store_true",
                         help="if it does not answer and is on github.com, create it (private) with gh")
    command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: Optional[Sequence[str]] = None, *, env: Optional[Mapping[str, str]] = None,
         cwd: str | os.PathLike | None = None, query: privacy.Query = privacy.http_status, gh: Gh = run_gh,
         stdout: Optional[TextIO] = None, stderr: Optional[TextIO] = None) -> int:
    """Ejecuta la orden y devuelve el código de salida: 0, o 1 con cualquier error."""
    args: List[str] = list(sys.argv[1:] if argv is None else argv)
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    redact = Redactor()
    for argument in args:
        redact.learn(argument)
    as_json = "--json" in args

    def warn(message: str) -> None:
        print(f"gvsd: warning: {redact(message)}", file=err)

    try:
        options = _parser().parse_args(args)
        repo = DataRepo.open(options.data, env=env, cwd=cwd, query=query, warn=warn)
        redact.learn(repo.remote)
        document = init(repo, create=options.create, gh=gh)
    except GvsdError as exc:
        return _fail(exc.code, redact(exc.message), as_json, out, err)
    except Exception as exc:  # `--json` promete un documento también ante un fallo no previsto
        return _fail("internal", redact(f"unexpected error: {type(exc).__name__}: {exc}"), as_json, out, err)
    document = {key: redact(value) if isinstance(value, str) else value for key, value in document.items()}
    if options.json:
        print(json.dumps(document), file=out)
    else:
        mark = "mark created" if document["created"] else "mark already there"
        checked = "private" if document["private"] else "privacy not checked"
        print(f"gvsd: data repo {document['data']} ready: branch {document['branch']}, {mark}, {checked}\n"
              f"gvsd: clone in {document['clone']}", file=out)
        if not document["stored"]:
            print("gvsd: not saved in config.json: it carries credentials and comes from origin, which gives it "
                  "again on every command", file=out)
    return 0


def _fail(code: str, message: str, as_json: bool, out: TextIO, err: TextIO) -> int:
    if as_json:
        print(json.dumps({"error": {"code": code, "message": message}}), file=out)
    else:
        print(f"gvsd: error [{code}]: {message}", file=err)
    return 1
