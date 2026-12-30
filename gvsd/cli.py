"""La CLI `gvsd`: `init` (`docs/design/h2-repo-datos.md`) y los subcomandos de H3 (`docs/design/h3-cli.md`).

Todo lo que se imprime pasa por `Redactor`: un remoto puede llevar una contraseña o un token (el `origin` de una
sesión en la nube) y no sale en ninguna salida. Solo las rutas de los archivos que `fetch` ha escrito
(`fetch.Verbatim`) van tal cual. `config.json` y el clon guardan el remoto entero, como git.
"""

from __future__ import annotations

import argparse
import contextlib
from datetime import datetime
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, TextIO, Tuple, Union
from urllib.parse import unquote

from gvsd import __version__, change, consumes as consumption, context, core, delivery, fetch, git, home as homes, ids, inbox, members as team, ops, privacy, skillsinstall as skills, versions, views
from gvsd.datarepo import DataRepo, Snapshot, WriteResult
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
        self.late: Optional[str] = None  # el argumento opcional que puede ir tras una opción (`parse_known_args`)

    def parse_known_args(self, args=None, namespace=None):
        """Como argparse, que da por vacío un argumento opcional si una opción lo separa del anterior
        (`reply C-7f3a2c --objection gworld "text"`) y deja el texto sin reconocer: aquí va a `late`."""
        found, extras = super().parse_known_args(args, namespace)
        if self.late is not None and getattr(found, self.late, None) is None:
            # Un `-` con un espacio no es una opción (argparse lo deja pasar en 3.14, no en 3.10): `"- punto uno"`.
            plain = len(extras) == 1 and (not extras[0].startswith("-") or " " in extras[0])
            if plain or len(extras) == 2 and extras[0] == "--":
                setattr(found, self.late, extras[-1])
                extras = []
        return found, extras

    def error(self, message: str):
        raise GvsdError("usage", f"{message} ({self.format_usage().strip()})")


def _common(*, read: bool) -> argparse.ArgumentParser:
    """Las opciones de todos los subcomandos (`docs/design/h3-cli.md`, «Convenciones comunes»)."""
    common = _Parser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output")
    common.add_argument("--data", metavar="REMOTE", help="data repo: git URL, path or owner/name")
    common.add_argument("--repo", metavar="REPO", help="the acting repo: owner/name or a short name "
                                                       "(default: the origin of the current folder)")
    common.add_argument("--via", metavar="TEXT", help=f"who writes (default: ${context.VIA_VARIABLE}, then "
                                                      f"{context.DEFAULT_VIA})")
    if read:
        common.add_argument("--no-refresh", action="store_true", help="read the local clone without the network")
    return common


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="gvsd", description="GVSDealer: messages between repos.")
    parser.add_argument("--version", action="version", version=f"gvsd {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    command = commands.add_parser("init", help="set up the data repo", description="Set up the data repo.")
    command.add_argument("--data", metavar="REMOTE", help="data repo: git URL, path or owner/name")
    command.add_argument("--create", action="store_true",
                         help="if it does not answer and is on github.com, create it (private) with gh")
    command.add_argument("--json", action="store_true", help="machine-readable output")
    command.set_defaults(run=_run_init)

    repo = commands.add_parser("repo", help="the registered repos", description="The registered repos.")
    repo_commands = repo.add_subparsers(dest="subcommand", required=True, metavar="subcommand")
    add = repo_commands.add_parser("add", parents=[_common(read=False)], help="register a repo",
                                   description="Register a repo (default: the acting one).")
    add.add_argument("name", nargs="?", metavar="owner/name", help="the repo to register")
    add.add_argument("--short", metavar="SHORT", help=f"its short name (default: the name without {ops.PREFIX})")
    add.set_defaults(run=_run_repo_add)
    listing = repo_commands.add_parser("list", parents=[_common(read=True)], help="list the registered repos",
                                       description="List the registered repos.")
    listing.set_defaults(run=_run_repo_list)

    subscribe = commands.add_parser("subscribe", parents=[_common(read=False)],
                                    help="receive the announcements of a repo",
                                    description="Subscribe the acting repo to the announcements of another.")
    subscribe.add_argument("target", metavar="repo", help="owner/name or short name of a registered repo")
    subscribe.add_argument("--remove", action="store_true", help="unsubscribe instead")
    subscribe.set_defaults(run=_run_subscribe)
    _add_consumes_commands(commands)
    _add_members_commands(commands)
    _add_settings_command(commands)
    _add_message_commands(commands)
    _add_delivery_commands(commands)
    _add_read_commands(commands)
    group = commands.add_parser("skills", help="the skills gvsd ships", description="The skills gvsd ships.")
    group_commands = group.add_subparsers(dest="subcommand", required=True, metavar="subcommand")
    install = group_commands.add_parser("install", help="copy the skills to .claude/skills/",
                                        description="Copy the skills of gvsd to <target>/.claude/skills/ (no "
                                                    "network, no data repo).")
    install.add_argument("--target", metavar="FOLDER", help="where to install (default: the root of the git "
                                                            "checkout of the current folder)")
    install.add_argument("--json", action="store_true", help="machine-readable output")
    install.set_defaults(run=_run_skills_install)
    return parser


def _add_read_commands(commands: Any) -> None:
    """`inbox`, `list`, `show`, `fetch` y `check` (`docs/design/h3-cli.md`, «Leer»)."""
    box = commands.add_parser("inbox", parents=[_common(read=True)], help="what the acting repo has pending",
                              description="The inbox of the acting repo.")
    box.add_argument("--ack", action="store_true", help="acknowledge everything that waits for an ack, in one commit")
    box.add_argument("--all", action="store_true", help="the inbox of every registered repo (read only)")
    box.set_defaults(run=_run_inbox)
    listing = commands.add_parser("list", parents=[_common(read=True)], help="list messages",
                                  description="List messages (default: the not final ones and the announcements of "
                                              f"the last {views.RECENT_DAYS} days).")
    listing.add_argument("--channel", choices=("request", "notice", "proposal", "announcement", "change"),
                         help="only this channel")
    listing.add_argument("--status", choices=views.ALL_STATUSES, help="only this status (final ones included)")
    listing.add_argument("--from", dest="origin", metavar="REPO", help="only messages from this repo")
    listing.add_argument("--to", metavar="REPO", help="only messages to this repo (a contract change, to one of its "
                                                      "consumers)")
    listing.add_argument("--all", action="store_true", help="final messages and old announcements too")
    listing.set_defaults(run=_run_list)
    show = commands.add_parser("show", parents=[_common(read=True)], help="show a message with its thread and events",
                               description="Show a message, its thread, delivery, wait and events.")
    show.add_argument("message", metavar="id", help="the message: full id, P-xxxxxx or its 6 characters")
    show.set_defaults(run=_run_show)
    bring = commands.add_parser("fetch", parents=[_common(read=True)], help="bring the files of a delivery, checked",
                                description="Write the files of a delivery, checked, in a folder of the origin's "
                                            "checkout. All or nothing; it writes no event.")
    bring.add_argument("message", metavar="id", help="the request: full id, P-xxxxxx or its 6 characters")
    bring.add_argument("--into", metavar="FOLDER", required=True,
                       help="where to write them, inside the checkout (created if missing)")
    bring.add_argument("--piece", metavar="KEY", action="append", default=[],
                       help="only the files of the piece KEY (repeatable)")
    bring.add_argument("--force", action="store_true", help="replace the files that are already there and differ")
    bring.set_defaults(run=_run_fetch)
    check = commands.add_parser("check", parents=[_common(read=True)], help="report what does not enter the state",
                                description="Report problems of the data repo; exit 1 if there are any.")
    check.set_defaults(run=_run_check)


def _add_consumes_commands(commands: Any) -> None:
    """`consumes add|remove|list|scan` (`docs/design/h3-cli.md`, «Consumos»)."""
    group = commands.add_parser("consumes", help="the contracts a repo consumes",
                                description="The contracts (galivelop-artifacts ids) each repo says it consumes.")
    group_commands = group.add_subparsers(dest="subcommand", required=True, metavar="subcommand")
    for name, help_text in (("add", "declare that the acting repo consumes contracts"),
                            ("remove", "declare that the acting repo no longer consumes contracts")):
        command = group_commands.add_parser(name, parents=[_common(read=False)], help=help_text,
                                            description=f"{help_text[0].upper()}{help_text[1:]}.")
        command.add_argument("contracts", metavar="contract", nargs="+", help="like grun.lock/1")
        if name == "add":
            command.add_argument("--where", metavar="TEXT", help="a path or a note on where it is read")
        command.set_defaults(run=_run_consumes_change, remove=name == "remove")
    listing = group_commands.add_parser("list", parents=[_common(read=True)], help="list what each repo consumes",
                                        description="List the declared consumes of every repo.")
    listing.add_argument("--contract", metavar="ID", help="only the repos that consume this contract")
    listing.set_defaults(run=_run_consumes_list)
    scanning = group_commands.add_parser(
        "scan", parents=[_common(read=True)], help="look for contracts in this checkout",
        description="Look in the tracked files of the current checkout for contract ids of other repos, and show what "
                    "is not declared yet and what is declared but no longer found. Writes nothing.")
    scanning.set_defaults(run=_run_consumes_scan)


def _add_members_commands(commands: Any) -> None:
    """`members add|set|remove|list` (`docs/design/h3-cli.md`, «Equipos»)."""
    group = commands.add_parser("members", help="the members of the data repo and their permissions",
                                description="The members of the data repo and what each may receive and send.")
    group_commands = group.add_subparsers(dest="subcommand", required=True, metavar="subcommand")
    for name, help_text in (("add", "add a member (the first one turns the permissions on)"),
                            ("set", "change the permissions of a member"),
                            ("remove", "remove a member")):
        command = group_commands.add_parser(name, parents=[_common(read=False)], help=help_text,
                                            description=f"{help_text[0].upper()}{help_text[1:]}. Only an admin.")
        command.add_argument("email", metavar="email", help="the member's git email")
        if name != "remove":
            if name == "add":
                command.add_argument("--admin", action="store_true", default=None, help="the member is an admin")
            else:
                admin = command.add_mutually_exclusive_group()
                admin.add_argument("--admin", dest="admin", action="store_true", default=None, help="make them admin")
                admin.add_argument("--no-admin", dest="admin", action="store_false", help="make them not admin")
            command.add_argument("--receives", metavar="REPO", nargs="+", action="extend",
                                 help="repos whose requests and notices they see: owner/name or owner/*"
                                      + (" (replaces the list)" if name == "set" else ""))
            command.add_argument("--sends", metavar="FROM:TO", nargs="+", action="extend",
                                 help="pairs they may send, like acme/a:acme/*"
                                      + (" (replaces the list)" if name == "set" else ""))
        command.set_defaults(run=_run_members_change, action=name)
    listing = group_commands.add_parser("list", parents=[_common(read=True)], help="list the members",
                                        description="List the members and their current permissions.")
    listing.set_defaults(run=_run_members_list)


def _add_settings_command(commands: Any) -> None:
    command = commands.add_parser("settings", parents=[_common(read=True)], help="the settings of the data repo",
                                  description="Show the settings of the data repo, or change them (with members, "
                                              "only an admin).")
    command.add_argument("--idle-days", type=int, metavar="N",
                         help="days without movement after which a message is late (1-365)")
    command.set_defaults(run=_run_settings)


def _add_message_commands(commands: Any) -> None:
    """`send`, `notify` y las transiciones (`docs/design/h3-cli.md`, «Crear» y «Transiciones»)."""
    send = commands.add_parser("send", parents=[_common(read=False)], help="send a request to another repo",
                               description="Send a request (a message that asks the destination for something).")
    send.add_argument("target", metavar="destination", help="owner/name or short name of a registered repo")
    send.add_argument("--type", required=True, choices=ops.REQUEST_TYPES, help="the kind of request")
    send.add_argument("--wait", metavar="REPO@VERSION",
                      help="the destination cannot ack it until that repo publishes that version")
    _add_text(send, "--title", "--body", "--body-file")
    send.add_argument("--pieces-file", metavar="PATH",
                      help="a JSON array of the pieces asked for, with --type activo (- for stdin)")
    send.add_argument("--path", metavar="PATH", action="append", default=[],
                      help="a file or folder of the destination the question is about, from its root (repeatable; "
                           "only with --type consulta)")
    send.add_argument("--commit", metavar="SHA",
                      help="a commit of the destination the question is about (only with --type consulta)")
    send.add_argument("--deadline", metavar="YYYY-MM-DD",
                      help="the date by which the request is wanted (the answer, for a consulta)")
    send.set_defaults(run=_run_send)
    notify = commands.add_parser("notify", parents=[_common(read=False)], help="notify another repo",
                                 description="Send a notice (a message that asks for nothing but to be seen).")
    notify.add_argument("target", metavar="destination", help="owner/name or short name of a registered repo")
    _add_text(notify, "--title", "--body", "--body-file")
    notify.set_defaults(run=_run_notify)
    proposing = commands.add_parser("propose", parents=[_common(read=False)], help="propose a change to the workflow",
                                    description="Send a proposal to the workflow repo (it transports; the workflow "
                                                "decides). gvsd does not know which repo is the workflow: any registered repo is accepted.")
    proposing.add_argument("target", metavar="destination", help="owner/name or short name of the workflow repo")
    _add_text(proposing, "--title", "--body", "--body-file")
    proposing.add_argument("--repos", metavar="A,B", help="the repos the proposal affects, comma separated")
    proposing.add_argument("--commit", metavar="SHA", help="a commit that shows it (hex, 7 to 64 characters)")
    proposing.set_defaults(run=_run_propose)
    changing = commands.add_parser("change", parents=[_common(read=False)], help="tell the consumers of a contract "
                                                                                 "that it changes",
                                   description="Send a contract change to every repo that declares the contract. Run "
                                               "it in a checkout of the owner, with the draft already pushed.")
    changing.add_argument("contract", metavar="contract", help="the contract as it is now, like grun.lock/1")
    changing.add_argument("--to", dest="following", metavar="CONTRACT",
                          help="the version that breaks it, like grun.lock/2 (without it, the change is compatible)")
    changing.add_argument("--breaking", action="store_true", help="it breaks without a new version: only in a /0 one")
    _add_text(changing, "--title", "--body", "--body-file")
    changing.add_argument("--commit", metavar="SHA", required=True,
                          help="the commit with the draft, on a remote branch of the owner")
    changing.add_argument("--schema", metavar="PATH", required=True,
                          help="the schema in that commit, from the repo root; if it is JSON, its $id is checked")
    changing.add_argument("--also", metavar="REPO", action="append", default=[],
                          help="one more consumer, that does not declare it (repeatable)")
    changing.set_defaults(run=_run_change)
    publishing = commands.add_parser("publish", parents=[_common(read=False)], help="publish a contract change (the "
                                                                                    "owner)",
                                     description="Publish a contract change: from now on its consumers adapt to it. Run "
                                                 "it in a checkout of the owner, with the commit already pushed.")
    publishing.add_argument("message", metavar="id", help="the message: full id, C-xxxxxx or its 6 characters")
    what = publishing.add_mutually_exclusive_group(required=True)
    what.add_argument("--commit", metavar="SHA", help="the commit that publishes it, on a remote branch of the owner")
    what.add_argument("--version", metavar="VERSION", help="the version that publishes it, like 0.5.0 (no v)")
    publishing.add_argument("--without", metavar="REPO", action="append", default=[],
                            help="publish without the answer of this consumer, knowingly (repeatable)")
    publishing.add_argument("--despite-objections", dest="despite", action="store_true",
                            help="publish although answered objections are maintained (needs --reason and --person)")
    publishing.add_argument("--reason", metavar="TEXT", help="why it is published despite the objections")
    publishing.add_argument("--person", action="store_true", help="the person decided it")
    publishing.set_defaults(run=_run_publish)
    adapting = commands.add_parser("adapt", parents=[_common(read=False)], help="say a consumer has adapted to a "
                                                                                "published contract change",
                                   description="Say the acting repo has adapted to a published contract change; its "
                                               "declaration moves to the new contract. Run it in a checkout of the "
                                               "consumer for --commit.")
    adapting.add_argument("message", metavar="id", help="the message: full id, C-xxxxxx or its 6 characters")
    what = adapting.add_mutually_exclusive_group(required=True)
    what.add_argument("--commit", metavar="SHA", help="the commit that adapts it, on a remote branch of the consumer")
    what.add_argument("--version", metavar="VERSION", help="the version that adapts it, like 0.5.0 (no v)")
    what.add_argument("--dropped", action="store_true",
                      help="it no longer uses the contract (remove it first with `gvsd consumes remove`)")
    adapting.set_defaults(run=_run_adapt)

    for name, help_text in (("ack", "acknowledge a message (the destination has seen it)"),
                            ("accept", "accept a request (the person's decision)"),
                            ("reject", "reject a request or a proposal (the person's decision)"),
                            ("defer", "defer a proposal (the person's decision)"),
                            ("apply", "say an accepted proposal is applied, in a workflow version"),
                            ("agree", "agree with a contract change (a consumer; the person's decision)"),
                            ("object", "object to a contract change (a consumer; the person's decision)"),
                            ("close", "close a delivered request, or a published contract change (the origin)"),
                            ("return", "return a delivery that does not do (the origin)"),
                            ("withdraw", "withdraw a message (the origin)")):
        command = commands.add_parser(name, parents=[_common(read=False)], help=help_text, description=help_text)
        command.add_argument("message", metavar="id", help="the message: full id, P-xxxxxx or its 6 characters")
        if name in ("accept", "reject", "defer"):
            command.add_argument("--person", action="store_true",
                                 help="the person decided it (only the person accepts or rejects)")
        if name in ("agree", "object"):
            command.add_argument("--person", action="store_true",
                                 help="the person decided it (only the person agrees or objects)")
        if name == "close":
            command.add_argument("--person", action="store_true",
                                 help="the person decided it (a contract change needs it, and --reason)")
        if name in ("reject", "close", "withdraw", "agree"):
            command.add_argument("--reason", metavar="TEXT", help="why")
        if name == "object":
            command.add_argument("--reason", metavar="TEXT", required=True, help="why the change does not do")
        if name == "defer":
            command.add_argument("--reason", metavar="TEXT", required=True, help="why it is deferred")
        if name == "apply":
            command.add_argument("--version", metavar="VERSION", required=True,
                                 help="the workflow version that applies it, like 0.12.0 (no v)")
        if name == "return":
            command.add_argument("--reason", metavar="TEXT", required=True, help="why the delivery does not do")
        command.set_defaults(run=_run_transition, event=name)
    reply = commands.add_parser("reply", parents=[_common(read=False)], help="reply in the thread of a message",
                                description="Add a reply to the thread of a request or a contract change.")
    reply.add_argument("message", metavar="id", help="the message: full id, P-xxxxxx or its 6 characters")
    reply.add_argument("text", nargs="?", help="the reply")
    reply.add_argument("--text-file", metavar="PATH", help="read the reply from a file (- for stdin)")
    reply.add_argument("--objection", metavar="REPO",
                       help="the consumer whose objection to a contract change it answers (the owner)")
    reply.late = "text"
    reply.set_defaults(run=_run_transition, event="reply")
    wait = commands.add_parser("wait", parents=[_common(read=False)], help="make a request wait for a version",
                               description="Make an open request wait until a repo publishes a version.")
    wait.add_argument("message", metavar="id", help="the message: full id, P-xxxxxx or its 6 characters")
    wait.add_argument("until", metavar="REPO@VERSION", help="the repo and the version, like grun@0.4")
    wait.set_defaults(run=_run_transition, event="wait")
    deadline = commands.add_parser("deadline", parents=[_common(read=False)], help="set the deadline of a request (the "
                                                                                  "origin)",
                                   description="Set or change the date by which a request is wanted.")
    deadline.add_argument("message", metavar="id", help="the message: full id, P-xxxxxx or its 6 characters")
    deadline.add_argument("date", metavar="YYYY-MM-DD", help="the new deadline")
    deadline.set_defaults(run=_run_transition, event="deadline")


def _add_delivery_commands(commands: Any) -> None:
    """`deliver` y `announce` (`docs/design/h3-cli.md`, «Entrega» y «Crear»)."""
    deliver = commands.add_parser("deliver", parents=[_common(read=False)], help="deliver an accepted request",
                                  description="Deliver an accepted request, checked in the destination's checkout.")
    deliver.add_argument("message", metavar="id", help="the message: full id, P-xxxxxx or its 6 characters")
    what = deliver.add_mutually_exclusive_group()
    what.add_argument("--commit", metavar="SHA", help="a commit that is on a remote branch")
    what.add_argument("--version", metavar="VERSION", help="a version, like 0.4 (not checked)")
    what.add_argument("--file", metavar="PATH", help="a file of the default branch of origin, from the repo root")
    what.add_argument("--answer", metavar="TEXT", help="the answer of a consulta, as text (no files)")
    what.add_argument("--answer-file", metavar="PATH", help="the answer of a consulta, from a file (- for stdin)")
    deliver.add_argument("--files", metavar="PATH", action="append", default=[],
                         help="a file or folder of the commit, from the repo root (repeatable; needs --commit)")
    deliver.add_argument("--piece", metavar="KEY=PATH", action="append", default=[],
                         help="a file or folder that is the piece KEY (repeatable; needs --commit)")
    deliver.add_argument("--candidate", metavar="KEY=PATH", action="append", default=[],
                         help="a file or folder that is a candidate for the piece KEY (repeatable; needs --commit)")
    deliver.add_argument("--without", metavar="KEY", action="append", default=[],
                         help="deliver without the piece KEY, knowingly (repeatable; needs a file option)")
    deliver.set_defaults(run=_run_deliver)
    announce = commands.add_parser("announce", parents=[_common(read=False)], help="announce a version",
                                   description="Announce a version of the acting repo to its subscribers.")
    announce.add_argument("version", metavar="version", help="the version, like 0.4 (no v)")
    announce.add_argument("--title", metavar="TEXT", help="the title (default: <short> <version>)")
    announce.add_argument("--body", metavar="TEXT", help="the body")
    announce.add_argument("--body-file", metavar="PATH", help="read the body from a file (- for stdin)")
    announce.set_defaults(run=_run_announce)


def _add_text(command: argparse.ArgumentParser, title: str, body: str, body_file: str) -> None:
    command.add_argument(title, required=True, metavar="TEXT", help="the title (one line)")
    command.add_argument(body, metavar="TEXT", help="the body")
    command.add_argument(body_file, metavar="PATH", help="read the body from a file (- for stdin)")


# Lo que devuelve cada orden: el documento de `--json` y las líneas de texto para personas.
Output = Tuple[Dict[str, Any], Sequence[Union[str, fetch.Line]]]


class _Call:
    """Lo que necesita una orden además de sus opciones."""

    def __init__(self, options: argparse.Namespace, repo: Optional[DataRepo], env: Optional[Mapping[str, str]],
                 cwd: str | os.PathLike, warn: Callable[[str], None], gh: Gh, stdin: TextIO) -> None:
        self.options, self.repo, self.env, self.cwd, self.warn, self.gh = options, repo, env, cwd, warn, gh
        self.stdin = stdin
        self.learn: Callable[[str], None] = lambda text: None  # enseña a `Redactor` un remoto que puede llevar secretos
        self.email: Optional[str] = None
        self.email_read = False  # `_git_email` lee git una sola vez por orden
        self.exit_code = 0  # `check` sale con 1 si hay problemas, con su documento en stdout


def _run_init(call: _Call) -> Output:
    document = init(call.repo, create=call.options.create, gh=call.gh)
    lines = [f"gvsd: data repo {document['data']} ready: branch {document['branch']}, "
             f"{'mark created' if document['created'] else 'mark already there'}, "
             f"{'private' if document['private'] else 'privacy not checked'}",
             f"gvsd: clone in {document['clone']}"]
    if not document["stored"]:
        lines.append("gvsd: not saved in config.json: it carries credentials and comes from origin, which gives it "
                     "again on every command")
    return document, lines


def _written(result: Optional[WriteResult]) -> Dict[str, Any]:
    """`commit` y `attempts` de una escritura; `null` si no hubo escritura (`Unchanged`)."""
    return {"commit": result.commit if result else None, "attempts": result.attempts if result else None}


def _run_skills_install(call: _Call) -> Output:
    target = Path(call.options.target) if call.options.target else skills.repo_root(call.cwd)
    if call.options.target:
        target = target if target.is_absolute() else Path(call.cwd) / target
        if not target.is_dir():
            raise GvsdError("usage", f"--target is not an existing folder: {target}")
    done = skills.install(target)
    lines = [f"gvsd: skill {item['name']}: {item['result']} ({item['path']})"
             + (f"; previous copy in {item['backup']}" if "backup" in item else "") for item in done]
    return {"ok": True, "skills": done}, lines


def _run_repo_add(call: _Call) -> Output:
    options = call.options
    if options.name is None:
        reference = context.acting_reference(options.repo, call.cwd)
    elif options.repo is not None:
        raise GvsdError("usage", "give the repo to register as an argument or with --repo, not both")
    else:
        reference = options.name.strip()
        if not reference:
            raise GvsdError("usage", "the repo to register is empty")
    outcome: Dict[str, Any] = {}
    try:
        result = call.repo.write(ops.add_repo(reference, options.short, ids.now_instant(), outcome,
                                              email=lambda: _git_email(call)))
    except ops.Unchanged as unchanged:
        document = {"repo": unchanged.document["repo"], "short": unchanged.document["short"],
                    "action": "unchanged", **_written(None)}
        return document, [f"gvsd: {unchanged.message}: nothing written"]
    registered = outcome["document"]
    document = {"repo": registered["repo"], "short": registered["short"], "action": outcome["action"],
                **_written(result)}
    verb = "registered" if outcome["action"] == "added" else "changed the short name of"
    return document, [f"gvsd: {verb} {registered['repo']} as {registered['short']} (commit {result.commit[:7]})"]


def _run_repo_list(call: _Call) -> Output:
    snapshot = call.repo.read(refresh=not call.options.no_refresh)
    document = repos_document(snapshot.repos, snapshot.stale, snapshot.synced)
    if snapshot.stale:
        call.warn(f"could not refresh the data repo: showing the local copy synced at {snapshot.synced or 'never'}")
    rows = [(entry["short"], entry["repo"], ", ".join(entry["subscriptions"]) or "-") for entry in document["repos"]]
    if not rows:
        return document, ["gvsd: no repos registered: run gvsd repo add"]
    width = max(len(row[0]) for row in rows)
    width_repo = max(len(row[1]) for row in rows)
    return document, [f"{short:<{width}}  {name:<{width_repo}}  subscribed to: {subscriptions}"
                      for short, name, subscriptions in rows]


def repos_document(repos: Mapping[str, Mapping[str, Any]], stale: bool, synced: Optional[str]) -> Dict[str, Any]:
    """El documento `gvsd.repos/1`: los Repos dados de alta, por nombre corto."""
    ordered = sorted(repos.values(), key=lambda entry: (entry["short"], entry["repo"]))
    document: Dict[str, Any] = {"kind": "gvsd.repos/1", "repos": [dict(entry) for entry in ordered]}
    if stale:
        document["stale"] = True
        if synced:
            document["synced"] = synced
    return document


def _run_subscribe(call: _Call) -> Output:
    options = call.options
    acting = context.acting_reference(options.repo, call.cwd)
    outcome: Dict[str, Any] = {}
    try:
        result = call.repo.write(ops.subscribe(acting, options.target, options.remove, outcome,
                                               email=lambda: _git_email(call)))
    except ops.Unchanged as unchanged:
        document = {"repo": outcome["repo"], "subscription": outcome["target"], "action": "unchanged",
                    "subscriptions": unchanged.document["subscriptions"], **_written(None)}
        return document, [f"gvsd: {unchanged.message}: nothing written"]
    changed = outcome["document"]
    document = {"repo": outcome["repo"], "subscription": outcome["target"], "action": outcome["action"],
                "subscriptions": changed["subscriptions"], **_written(result)}
    verb = "unsubscribed" if options.remove else "subscribed"
    preposition = "from" if options.remove else "to"
    return document, [f"gvsd: {outcome['repo']} {verb} {preposition} {outcome['target']} (commit {result.commit[:7]})"]


def _run_consumes_change(call: _Call) -> Output:
    options = call.options
    acting = context.acting_reference(options.repo, call.cwd)
    contracts = [consumption.parse_id(text) for text in options.contracts]
    where = _text(getattr(options, "where", None), None, "--where", call)
    outcome: Dict[str, Any] = {}
    try:
        result = call.repo.write(ops.consumes_change(acting, contracts, options.remove, where, outcome,
                                                     email=lambda: _git_email(call)))
    except ops.Unchanged as unchanged:
        document = {"repo": outcome["repo"], "action": "unchanged", "changed": [], "unchanged": outcome["unchanged"],
                    "contracts": consumption.declared(unchanged.document), **_written(None)}
        return document, [f"gvsd: {unchanged.message}: nothing written"]
    document = {"repo": outcome["repo"], "action": outcome["action"], "changed": outcome["changed"],
                "unchanged": outcome["unchanged"], "contracts": consumption.declared(outcome["document"]),
                **_written(result)}
    verb = "now consumes" if outcome["action"] == "added" else "no longer consumes"
    return document, [f"gvsd: {outcome['repo']} {verb} {', '.join(outcome['changed'])} (commit {result.commit[:7]})"]


def _run_consumes_list(call: _Call) -> Output:
    options = call.options
    contract = consumption.parse_id(options.contract) if options.contract else None
    snapshot = call.repo.read(refresh=not options.no_refresh)
    if snapshot.stale:
        _warn_stale(call, snapshot)
    for file, reason in snapshot.problems:
        if file.startswith(f"{consumption.FOLDER}/"):
            call.warn(f"{file} is {reason} in the data repo, so it is not listed: see gvsd check")
    document = views.with_stale(consumption.list_document(snapshot.consumes, contract), snapshot.stale,
                                snapshot.synced)
    lines = []
    for entry in document["consumes"]:
        for item in entry["contracts"]:
            note = f"  ({consumption.show(item['where'])})" if "where" in item else ""
            lines.append(f"{entry['repo']}  {item['id']}{note}")
    return document, lines or ["gvsd: nothing declared" + (f" for {contract}" if contract else "")
                               + ": run gvsd consumes scan, then gvsd consumes add"]


def _run_consumes_scan(call: _Call) -> Output:
    options = call.options
    snapshot = call.repo.read(refresh=not options.no_refresh)
    if snapshot.stale:
        _warn_stale(call, snapshot)
    repo = context.resolve_repo(context.acting_reference(options.repo, call.cwd), snapshot.repos)
    top = git.run("rev-parse", "--show-toplevel", cwd=call.cwd, check=False)
    if top.returncode != 0 or not top.stdout.strip():
        raise GvsdError("usage", f"{call.cwd} is not inside a git checkout: run gvsd consumes scan in the repo")
    own_file = consumption.path(repo)
    for file, reason in snapshot.problems:
        if file == own_file:
            call.warn(f"{file} is {reason} in the data repo: what {repo} declares cannot be read, so nothing is "
                      f"marked as declared (see gvsd check)")
    current = snapshot.consumes.get(repo)
    result = consumption.scan(top.stdout.rstrip("\n"), repo, declared=consumption.declared(current))
    document = views.with_stale(consumption.scan_document(repo, result, current), snapshot.stale, snapshot.synced)
    lines = [f"gvsd: scan of {repo}"]
    for item in document["found"]:
        mark = "declared" if item["declared"] else "NOT declared"
        lines.append(f"  {item['id']}  {mark}  {consumption.preview(item['paths'])}")
    if not document["found"]:
        lines.append("  no contract of another repo found in the tracked files")
    todo = [item["id"] for item in document["found"] if not item["declared"]]
    if todo:
        lines.append("gvsd: to declare them: " + _shell_line(
            ["gvsd", "consumes", "add", *todo, *_given(options, "repo", "data")]))
    for item in document["docs"]:
        lines.append(f"  {item['id']}  only in docs, not proposed  {consumption.preview(item['paths'])}")
    for item in document["gone"]:
        note = f" ({consumption.show(item['where'])})" if "where" in item else ""
        lines.append(f"  {item['id']}  declared, not seen in the tracked files{note}")
    for name in document["skipped"]:
        lines.append(f"  skipped (too large): {consumption.show(name)}")
    for item in document["unreadable"]:
        lines.append(f"  could not be read ({item['reason']}): {consumption.show(item['path'])}")
    if document["gone"] and (document["skipped"] or document["unreadable"]):
        lines.append("gvsd: some files were not read, so what is declared and not seen may be in them")
    return document, lines


def _given(options: argparse.Namespace, *names: str) -> List[str]:
    """Las opciones `--repo` y `--data` tal como se dieron, para una orden que se sugiere: sin ellas valdría para otro Repo."""
    return [part for name in names if getattr(options, name, None) for part in (f"--{name}", getattr(options, name))]


def _shell_line(words: Sequence[str]) -> str:
    return subprocess.list2cmdline(list(words)) if os.name == "nt" else shlex.join(words)


def _text(value: Optional[str], path: Optional[str], what: str, call: _Call) -> Optional[str]:
    """Un texto dado en la línea de órdenes o en un archivo (`-`: la entrada estándar); `None` si no se dio ninguno.

    Sin espacios ni saltos de línea al borde; vacío, `usage`: los esquemas no admiten textos vacíos.
    """
    if value is not None and path is not None:
        raise GvsdError("usage", f"give the {what} as an argument or from a file, not both")
    if path is not None:
        value = _read_file(path, what, call)
    if value is None:
        return None
    value = value.strip()
    if not value:
        raise GvsdError("usage", f"the {what} is empty")
    return value


def _read_file(path: str, what: str, call: _Call) -> str:
    """El texto de un archivo (UTF-8) o, con `-`, de la entrada estándar; `usage` si no se puede leer."""
    try:
        if path == "-":
            return call.stdin.read()
        with open(os.path.join(call.cwd, path), encoding="utf-8") as stream:
            return stream.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise GvsdError("usage", f"cannot read the {what} from {path}: {exc}") from exc


def _no_duplicates(pairs: list) -> Dict[str, Any]:
    found: Dict[str, Any] = {}
    for key, value in pairs:
        if key in found:
            raise ValueError(f"the key {key!r} is repeated in an object")
        found[key] = value
    return found


def _no_constant(name: str) -> Any:
    raise ValueError(f"{name} is not valid JSON")


_MAX_INT = 9007199254740991  # el tope de los esquemas: un cliente de enteros de 64 bits no desborda
_MAX_PIECES = 1000
_PIECE_KEY = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
_PIECE_TEXTS = ("description", "format", "path")
_PIECE_NUMBERS = ("width", "height")


def _piece(index: int, item: Any) -> Dict[str, Any]:
    """Una Pieza de `--pieces-file`, validada (`usage` con su posición y su clave)."""
    where = f"piece {index}"
    if not isinstance(item, dict):
        raise GvsdError("usage", f"{where} is not an object")
    key = item.get("key")
    if not isinstance(key, str) or not _PIECE_KEY.match(key):
        raise GvsdError("usage", f"{where} has no valid key: 1 to 64 characters of a-z, 0-9, . _ - and not starting "
                                 f"with a symbol")
    where = f"piece {index} ({key})"
    unknown = sorted(set(item) - {"key", *_PIECE_TEXTS, *_PIECE_NUMBERS})
    if unknown:
        raise GvsdError("usage", f"{where} has an unknown property {unknown[0]!r}")
    if "description" not in item:
        raise GvsdError("usage", f"{where} needs a description")
    for name in _PIECE_TEXTS:
        if name in item and (not isinstance(item[name], str) or not item[name].strip()):
            raise GvsdError("usage", f"{where}: {name} must be a text that is not blank")
        try:
            item.get(name, "").encode("utf-8")
        except UnicodeEncodeError as exc:  # un sustituto suelto (`"\ud800"`): JSON válido que no se puede escribir
            raise GvsdError("usage", f"{where}: {name} cannot be written as UTF-8") from exc
    for name in _PIECE_NUMBERS:
        value = item.get(name, 1)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= _MAX_INT:
            raise GvsdError("usage", f"{where}: {name} must be a whole number from 1 to {_MAX_INT}")
    return dict(item)


def _pieces(options: argparse.Namespace, call: _Call) -> Optional[list]:
    """Las Piezas de `send --pieces-file`; `None` sin la opción. Cualquier fallo es `usage`, antes de escribir nada."""
    path = options.pieces_file
    if path is None:
        return None
    if options.type != "activo":
        raise GvsdError("usage", f"--pieces-file goes with --type activo, not {options.type}")
    if path == "-" and options.body_file == "-":
        raise GvsdError("usage", "the body and the pieces cannot both be read from stdin")
    text = _read_file(path, "pieces", call).removeprefix("\ufeff")
    try:
        items = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except (ValueError, RecursionError) as exc:
        raise GvsdError("usage", f"the pieces in {path} are not valid JSON: {exc}") from exc
    if not isinstance(items, list):
        raise GvsdError("usage", f"the pieces in {path} must be a JSON array")
    if not 1 <= len(items) <= _MAX_PIECES:
        raise GvsdError("usage", f"the pieces in {path} must be from 1 to {_MAX_PIECES}, not {len(items)}")
    pieces = [_piece(index, item) for index, item in enumerate(items)]
    seen: Dict[str, int] = {}
    for index, piece in enumerate(pieces):
        if piece["key"] in seen:
            raise GvsdError("usage", f"the key {piece['key']!r} is repeated: pieces {seen[piece['key']]} and {index}")
        seen[piece["key"]] = index
    return pieces


def _write_event(call: _Call, make: Callable[[Dict[str, Any]], ops.Op],
                 before: Optional[Callable[[Snapshot, ops.Op], None]] = None) -> Output:
    """Escribe un evento con la `op` de `make(outcome)` y devuelve su documento y su línea.

    `before(snapshot, op)` hace la red (etiquetas, git de la Entrega) sobre una lectura sin candado: la escritura
    corre con el candado tomado y solo usa lo ya leído.
    """
    outcome: Dict[str, Any] = {}
    op = make(outcome)
    if before is not None:
        before(call.repo.read(), op)
    result = call.repo.write(op)
    return views.written_document(outcome, result), [views.written_line(outcome, result)]


def _git_email(call: _Call) -> Optional[str]:
    """El `user.email` de git (en minúsculas); `None` si no hay; `usage` si no es un correo válido.

    Dentro de una carpeta de trabajo de git, el suyo (local o global), como hasta ahora. Fuera de una (la app y el
    Vigía lanzan la CLI desde cualquier sitio), el del clon del Repo de datos (Q-96), que cae al global si el clon
    no tiene uno propio. Se lee una vez por orden.
    """
    if call.email_read:
        return call.email
    try:
        result = git.run("config", "user.email", cwd=_email_folder(call), check=False)
    except git.GitError:
        result = None
    email = result.stdout.strip().lower() if result is not None and result.returncode == 0 else ""
    if email and not team.valid(email):
        raise GvsdError("usage", f"git's user.email {email!r} is not a valid email for gvsd (no spaces, and none of "
                                 f"/ \\ : * ? \" < > |): fix it with `git config --global user.email you@example.com`")
    call.email, call.email_read = email or None, True
    return call.email


def _email_folder(call: _Call) -> str | os.PathLike:
    """La carpeta cuyo `git config user.email` vale: la de trabajo si es de git; si no, el clon del Repo de datos."""
    try:
        inside = git.run("rev-parse", "--is-inside-work-tree", cwd=call.cwd, check=False)
    except git.GitError:
        inside = None
    if inside is not None and inside.returncode == 0 and inside.stdout.strip() == "true":
        return call.cwd
    clone = getattr(call.repo, "clone", None)
    return clone if clone is not None and Path(clone).is_dir() else call.cwd


def _actor(call: _Call, kind: str = "agent") -> Dict[str, str]:
    actor = context.actor(kind, context.resolve_via(call.options.via, call.env))
    email = _git_email(call)
    if email:
        actor["email"] = email
    return actor


def _run_members_change(call: _Call) -> Output:
    options = call.options
    outcome: Dict[str, Any] = {}
    by = _git_email(call)
    op = ops.members_change(options.action, by, options.email, outcome, admin=getattr(options, "admin", None),
                            receives=getattr(options, "receives", None), sends=getattr(options, "sends", None))
    if options.action == "set" and options.admin is None and options.receives is None and options.sends is None:
        raise GvsdError("usage", "set needs something to change: --admin, --no-admin, --receives or --sends")
    try:
        result = call.repo.write(op)
    except ops.Unchanged as unchanged:
        return {"email": outcome["email"], "action": "unchanged", "activated": False, **_written(None)}, \
            [f"gvsd: {unchanged.message}: nothing written"]
    document = {"email": outcome["email"], "action": outcome["action"], "activated": outcome["activated"],
                "member": outcome["member"], **_written(result)}
    lines = [f"gvsd: {outcome['action']} {outcome['email']} (commit {result.commit[:7]})"]
    if outcome["activated"]:
        lines.append(f"gvsd: permissions are now active: {by} is the first admin")
    return document, lines


def _run_members_list(call: _Call) -> Output:
    snapshot = call.repo.read(refresh=not call.options.no_refresh)
    if snapshot.stale:
        _warn_stale(call, snapshot)
    timeline = team.replay(snapshot.members.values())
    at = ids.now_instant()
    rows = []
    for email in sorted(timeline.entries):
        perms = timeline.at(email, at)
        if perms is not None:
            rows.append({"email": email, "admin": perms.admin, "receives": list(perms.receives),
                         "sends": [{"from": a, "to": b} for a, b in perms.sends]})
    closed = ops.closed_reason(snapshot, timeline)
    # `active`: los permisos cuentan; un Miembro ilegible o sin entrada válida los deja cerrados, no apagados (LEV-2).
    document = views.with_stale({"active": timeline.active or bool(closed), "members": rows}, snapshot.stale,
                                snapshot.synced)
    if closed:
        return document, [f"gvsd: no valid members: {closed} (nobody writes or sees anything)"]
    if not timeline.active:
        return document, ["gvsd: no members: permissions are off (run gvsd members add to turn them on)"]
    return document, [f"{row['email']}{' (admin)' if row['admin'] else ''}  receives: "
                      f"{', '.join(row['receives']) or '-'}  sends: "
                      f"{', '.join(p['from'] + ':' + p['to'] for p in row['sends']) or '-'}" for row in rows]


def _run_settings(call: _Call) -> Output:
    options = call.options
    days = options.idle_days
    if days is None:
        snapshot = call.repo.read(refresh=not options.no_refresh)
        if snapshot.stale:
            _warn_stale(call, snapshot)
        document = views.with_stale({"idle_days": snapshot.idle_days, "default": snapshot.idle_default},
                                    snapshot.stale, snapshot.synced)
        note = " (default)" if snapshot.idle_default else ""
        return document, [f"gvsd: idle days: {snapshot.idle_days}{note}"]
    if options.no_refresh:
        raise GvsdError("usage", "--no-refresh only reads: it cannot go with --idle-days")
    try:
        result = call.repo.write(ops.settings_change(days, lambda: _git_email(call)))
    except ops.Unchanged as unchanged:
        return {"idle_days": days, "default": False, "action": "unchanged", **_written(None)}, \
            [f"gvsd: {unchanged.message}: nothing written"]
    document = {"idle_days": days, "default": False, "action": "changed", **_written(result)}
    return document, [f"gvsd: idle days set to {days} (commit {result.commit[:7]})"]


def _versions(call: _Call, waits: Sequence[str] = (), *, refresh: bool = True) -> ops.Versions:
    """Las versiones publicadas de las etiquetas de los Repos esperados (una escritura siempre refresca)."""
    return versions.published(homes.origin_url(call.cwd), call.warn, waits=waits, refresh=refresh)


def _prefetch(found: Optional[ops.Versions], checker: Optional[delivery.Checker] = None) -> Callable[[Snapshot, ops.Op], None]:
    """Lee las etiquetas con el estado ya leído y congela la lectura; la `op` de prueba (su error lo da la escritura)."""
    def before(snapshot: Snapshot, op: ops.Op) -> None:
        if found is not None:
            found(snapshot)
            found.freeze()  # type: ignore[attr-defined]
        try:
            op(snapshot)  # el núcleo valida primero; si acepta, `confirm` hace su git aquí, fuera del candado
        except GvsdError as exc:  # lo que no sea del git de la Entrega lo da la escritura, con su código
            if checker is not None and exc is checker.failed:
                raise
    return before


_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def _check_date(value: str, name: str) -> str:
    """`value` si es una fecha real `AAAA-MM-DD`; `usage` si no (`name` es la opción o el argumento que la da)."""
    try:
        if not _DATE.match(value):
            raise ValueError
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise GvsdError("usage", f"{name} is a date like 2027-01-31, not {value!r}") from None
    return value


def _consulta_scope(options: argparse.Namespace) -> Dict[str, Any]:
    """`--path` y `--commit` de `send`, solo con `--type consulta` (`usage` si no); los que se dieron."""
    given = [name for name, value in (("--path", options.path), ("--commit", options.commit)) if value]
    if options.type != "consulta":
        if given:
            raise GvsdError("usage", f"{given[0]} goes with --type consulta, not {options.type}")
        return {}
    if options.pieces_file is not None or options.wait is not None:
        raise GvsdError("usage", f"a consulta is one question, with no {'--pieces-file' if options.pieces_file else '--wait'}")
    scope: Dict[str, Any] = {}
    if options.path:
        scope["paths"] = list(dict.fromkeys(delivery._relative(path) for path in options.path))
    if options.commit is not None:
        scope["commit"] = delivery.parse(options.commit, None, None)["commit"]
        if len(scope["commit"]) < change.MIN_COMMIT:
            raise GvsdError("usage", f"--commit needs at least {change.MIN_COMMIT} hex digits: {options.commit!r}")
    return scope


def _run_send(call: _Call) -> Output:
    options = call.options
    title = _text(options.title, None, "title", call)
    pieces = _pieces(options, call)
    body = _text(options.body, options.body_file, "body", call)
    scope = _consulta_scope(options)
    if options.deadline is not None:
        scope["deadline"] = _check_date(options.deadline, "--deadline")
    if options.wait is not None:
        ops.parse_wait(options.wait)  # un `usage` antes de tocar la red
    acting = context.acting_reference(options.repo, call.cwd)
    found = _versions(call, [options.wait] if options.wait else ())
    return _write_event(call, lambda outcome: ops.create(
        acting, "request", options.target, title, body, options.type, options.wait, _actor(call), outcome,
        versions=found, pieces=pieces, **scope), _prefetch(found))


def _run_notify(call: _Call) -> Output:
    options = call.options
    title = _text(options.title, None, "title", call)
    body = _text(options.body, options.body_file, "body", call)
    acting = context.acting_reference(options.repo, call.cwd)
    return _write_event(call, lambda outcome: ops.create(
        acting, "notice", options.target, title, body, None, None, _actor(call), outcome))


def _run_propose(call: _Call) -> Output:
    options = call.options
    title = _text(options.title, None, "title", call)
    body = _text(options.body, options.body_file, "body", call)
    if body is None:  # `gvsd.event/1` lo exige en este Canal
        raise GvsdError("usage", "a proposal needs a body: say what is proposed with --body or --body-file")
    repos = [item.strip() for item in options.repos.split(",")] if options.repos else None
    if repos is not None and not all(repos):
        raise GvsdError("usage", "--repos is a comma separated list of repos, with none empty")
    acting = context.acting_reference(options.repo, call.cwd)
    return _write_event(call, lambda outcome: ops.create(
        acting, "proposal", options.target, title, body, None, None, _actor(call), outcome, repos=repos,
        commit=options.commit))


def _run_change(call: _Call) -> Output:
    options = call.options
    contract = change.plan(options.contract, options.following, options.breaking)
    commit = change.draft_commit(options.commit)
    schema = change.schema_path(options.schema)
    title = _text(options.title, None, "title", call)
    body = _text(options.body, options.body_file, "body", call)
    if body is None:  # `gvsd.event/1` lo exige en este Canal: qué cambia y qué hay que hacer
        raise GvsdError("usage", "a contract change needs a body: say what changes with --body or --body-file")
    acting = context.acting_reference(options.repo, call.cwd)
    namespace = consumption.namespace_of(options.contract)
    if namespace not in consumption.namespaces():
        call.warn(f"the namespace {namespace!r} is not in the table of known owners: nothing proves that the acting "
                  f"repo owns {options.contract}")
    checker = change.DraftChecker(commit, schema, contract["next"], call.cwd, call.warn)
    outcome: Dict[str, Any] = {}

    def make(result: Dict[str, Any]) -> ops.Op:
        nonlocal outcome
        outcome = result
        return change.create(acting, contract, title, body, options.also, {**commit, "schema": schema}, _actor(call),
                             result, confirm=checker)

    written = _write_event(call, make, _prefetch(None, checker))
    for note in outcome["notes"]:
        call.warn(note)
    return written


def _checked(call: _Call, given: Dict[str, str], command: str) -> delivery.Checker:
    """El `Checker` de `publish` y `adapt`: un commit en el remoto del Repo que actúa; una versión, solo con aviso."""
    checker = delivery.Checker(given, call.cwd, call.warn)
    checker.what = f"the commit of {command}"
    return checker


def _not_in_repo(exc: GvsdError, command: str, who: str) -> None:
    """El `NO_ORIGIN` de la prueba del commit, dicho como en `deliver`; cualquier otro error sigue tal cual."""
    if exc.message == context.NO_ORIGIN:  # con el Repo que actúa ya dado, solo lo lanza la prueba del commit
        raise GvsdError("not_in_repo", f"the commit is checked in a checkout of the {who}, and this folder has no git "
                                       f"origin that names a repo: run `{command}` from a checkout of the {who}") from exc


def _run_publish(call: _Call) -> Output:
    options = call.options
    given = change.target(options.commit, options.version, "a publication")
    reason = _text(options.reason, None, "reason", call)
    if options.despite and (reason is None or not options.person):
        raise GvsdError("usage", "publishing despite the objections is the person's decision: ask the person and, if "
                                 "they decide, run it again with --reason \"...\" --person")
    if reason is not None and not options.despite:
        raise GvsdError("usage", "--reason says why it is published despite the objections: it needs "
                                 "--despite-objections")
    acting = context.acting_reference(options.repo, call.cwd)
    actor = _actor(call, "person" if options.person else "agent")
    checker = _checked(call, given, "publish")
    found = _versions(call)
    outcome: Dict[str, Any] = {}

    def make(result: Dict[str, Any]) -> ops.Op:
        nonlocal outcome
        outcome = result
        return change.publish(acting, options.message, given, options.without, options.despite, reason, actor, result,
                              confirm=checker, versions=found)
    try:
        written = _write_event(call, make, _prefetch(found, checker))
    except GvsdError as exc:
        _not_in_repo(exc, "publish", "owner")
        raise
    for note in outcome["notes"]:
        call.warn(note)
    return written


def _run_adapt(call: _Call) -> Output:
    options = call.options
    given = {"dropped": True} if options.dropped else change.target(options.commit, options.version, "an adaptation")
    acting = context.acting_reference(options.repo, call.cwd)
    checker = None if options.dropped else _checked(call, given, "adapt")
    found = _versions(call)
    try:
        return _write_event(call, lambda outcome: change.adapt(
            acting, options.message, given, _actor(call), outcome, confirm=checker, versions=found),
            _prefetch(found, checker))
    except GvsdError as exc:
        _not_in_repo(exc, "adapt", "consumer")
        raise


def _run_transition(call: _Call) -> Output:
    options = call.options
    kind = options.event
    if kind in ("accept", "reject", "defer", "agree", "object") and not options.person:
        raise GvsdError("usage", f"{kind} is the person's decision, not an agent's: ask the person and, if they "
                                 f"decide, run it again with --person")
    reason = _text(getattr(options, "reason", None), None, "reason", call)
    text = _text(getattr(options, "text", None), getattr(options, "text_file", None), "reply", call) \
        if kind == "reply" else None
    if kind == "reply" and text is None:
        raise GvsdError("usage", "give the reply as an argument or with --text-file")
    wait = getattr(options, "until", None)
    if wait is not None:
        ops.parse_wait(wait)  # un `usage` antes de tocar la red
    deadline = getattr(options, "date", None)
    if deadline is not None:
        _check_date(deadline, "the date")
    acting = context.acting_reference(options.repo, call.cwd)
    actor = _actor(call, "person" if getattr(options, "person", False) else "agent")
    found = _versions(call, [wait] if wait else ())
    return _write_event(call, lambda outcome: ops.transition(
        acting, options.message, kind, actor, outcome, reason=reason, text=text, wait=wait, versions=found,
        objection=getattr(options, "objection", None),
        version=getattr(options, "version", None), deadline=deadline),
        _prefetch(found))


def _run_deliver(call: _Call) -> Output:
    options = call.options
    answer = _text(options.answer, options.answer_file, "answer", call)
    if answer is not None:
        if any((options.commit, options.version, options.file, options.files, options.piece, options.candidate,
                options.without)):
            raise GvsdError("usage", "an answer is the whole delivery of a consulta: it does not go with --commit, "
                                     "--version, --file, --files, --piece, --candidate or --without")
        acting = context.acting_reference(options.repo, call.cwd)
        found = _versions(call)
        return _write_event(call, lambda outcome: ops.transition(
            acting, options.message, "deliver", _actor(call), outcome, delivery={"answer": answer}, versions=found),
            _prefetch(found))
    given = delivery.parse(options.commit, options.version, options.file)
    selection = delivery.parse_selection(options.files, options.piece, options.candidate, options.without,
                                         "commit" in given)
    acting = context.acting_reference(options.repo, call.cwd)
    checker = delivery.Checker(given, call.cwd, call.warn, selection)
    found = _versions(call)
    extra = {"piece_keys": selection.piece_keys(), "without": selection.without,
             "files": lambda: checker.files or []} if selection.given else {}
    try:
        return _write_event(call, lambda outcome: ops.transition(
            acting, options.message, "deliver", _actor(call), outcome, delivery=given, confirm=checker,
            versions=found, **extra), _prefetch(found, checker))
    except GvsdError as exc:
        if exc.message != context.NO_ORIGIN:  # con el Repo que actúa ya dado, solo lo lanza la prueba de la Entrega
            raise
        raise GvsdError("not_in_repo", f"a commit or file is checked in a checkout of the destination ({acting}), "
                                       f"and this folder has no git origin that names a repo: run `deliver` from a "
                                       f"checkout of the destination") from exc


def _run_announce(call: _Call) -> Output:
    options = call.options
    title = _text(options.title, None, "title", call)
    body = _text(options.body, options.body_file, "body", call)
    acting = context.acting_reference(options.repo, call.cwd)
    return _write_event(call, lambda outcome: ops.announce(
        acting, options.version, title, body, _actor(call), outcome))


# --- lecturas ---

def _read(call: _Call, *, filtered: bool = True) -> Tuple[Snapshot, core.Result, str]:
    """El Repo de datos y el estado que calcula el núcleo con las versiones de §Versiones publicadas.

    La red (`fetch`, `ls-remote`) va antes de calcular y fuera de todo candado; con `--no-refresh` no hay ninguna.
    Si el refresco falló (`stale`), avisa en stderr.
    """
    refresh = not call.options.no_refresh
    snapshot = call.repo.read(refresh=refresh)
    if snapshot.stale:
        _warn_stale(call, snapshot)
    at = ids.now_instant()
    if filtered:  # lo que el correo de git puede ver; sin `members/`, todo (y sin leer el correo)
        email = _git_email(call) if snapshot.members else None
        found = _versions(call, refresh=refresh)
        snapshot, result = ops.compute_visible(snapshot, email, at, found(snapshot))
        return snapshot, result, at
    found = _versions(call, refresh=refresh)
    return snapshot, core.compute(snapshot.events, found(snapshot)), at


def _warn_stale(call: _Call, snapshot: Snapshot) -> None:
    call.warn(f"could not refresh the data repo: showing the local copy synced at {snapshot.synced or 'never'}")


def _run_inbox(call: _Call) -> Output:
    options = call.options
    if options.all:
        if options.ack:
            raise GvsdError("usage", "--all only reads and --ack writes: acknowledge one repo at a time, without --all")
        if options.repo is not None:
            raise GvsdError("usage", "--all already covers every registered repo: drop --repo")
        return _run_inbox_all(call)
    if options.ack:
        if options.no_refresh:
            raise GvsdError("usage", "--ack writes, so it always reads the data repo fresh: drop --no-refresh")
        return _run_inbox_ack(call)
    snapshot, result, at = _read(call)
    repo = context.resolve_repo(context.acting_reference(options.repo, call.cwd), snapshot.repos)
    build = inbox.build_inbox(result, repo, at, idle_days=snapshot.idle_days)
    document = views.with_stale(dict(build), snapshot.stale, snapshot.synced)
    return document, views.inbox_lines(build, _news(result, snapshot, repo, at))


def _run_inbox_all(call: _Call) -> Output:
    """Los Buzones de los Repos de `repo list` con una sola lectura; no necesita el Repo que actúa."""
    snapshot, result, at = _read(call)
    listed = repos_document(snapshot.repos, False, None)["repos"]
    document = inbox.build_inboxes(result, [entry["repo"] for entry in listed], at, idle_days=snapshot.idle_days)
    lines: List[str] = []
    for build in document["inboxes"]:
        lines += views.inbox_lines(build, _news(result, snapshot, build["repo"], at))
        views.with_stale(build, snapshot.stale, snapshot.synced)
    views.with_stale(document, snapshot.stale, snapshot.synced)
    return document, lines or ["gvsd: no repos registered: run gvsd repo add"]


def _news(result: core.Result, snapshot: Snapshot, repo: str, at: str) -> List[Dict[str, Any]]:
    """Los Anuncios de las Suscripciones del Repo de los últimos 30 días (solo en el texto de `inbox`)."""
    entry = snapshot.repos.get(repo)
    watched = set(entry["subscriptions"]) if entry else set()
    return [views.message_document(m, result, ())
            for m in sorted(result.messages.values(), key=lambda m: (m.created, m.id))
            if m.channel == "announcement" and m.origin in watched and views.is_recent(m, at)]


def _run_inbox_ack(call: _Call) -> Output:
    options = call.options
    acting = context.acting_reference(options.repo, call.cwd)
    outcome: Dict[str, Any] = {}
    found = _versions(call)
    op = ops.ack_all(acting, _actor(call), outcome, versions=found)
    snapshot = call.repo.read()
    _, result = ops.compute_visible(snapshot, _git_email(call), ids.now_instant(),
                                    found(snapshot))  # solo para los Anuncios: un Acuse no los cambia
    stale = snapshot.stale
    try:
        _prefetch(found)(snapshot, op)  # la red, fuera del candado; `Unchanged` sale aquí sin escribir
        stale = False  # la escritura trae el remoto antes de aplicar la `op` (o falla): su estado no es viejo
        written = call.repo.write(op)
        build, acked = outcome["inbox"], outcome["acked"]
        head = [f"gvsd: acknowledged {len(acked)} message(s) (commit {written.commit[:7]})"]
    except ops.Unchanged as unchanged:
        build, acked, written = unchanged.document, [], None
        head = [f"gvsd: {unchanged.message}: nothing written"]
    if stale:  # sin escritura, el Buzón es el de la lectura que no pudo refrescar
        _warn_stale(call, snapshot)
    elif snapshot.stale:  # la escritura trajo el remoto y la lectura previa no: los Anuncios salen del clon al día
        try:
            snapshot = call.repo.read(refresh=False)
            _, result = ops.compute_visible(snapshot, _git_email(call), ids.now_instant(), found(snapshot))
        except GvsdError as exc:  # lo escrito, escrito está: no es un error de la orden
            call.warn(f"the announcements shown may be old: {exc.message}")
    document = views.with_stale(dict(build), stale, snapshot.synced)
    document["ack"] = {"action": "acked" if acked else "unchanged", "messages": acked, **_written(written)}
    return document, head + views.inbox_lines(build, _news(result, snapshot, build["repo"], build["at"]))


def _run_list(call: _Call) -> Output:
    options = call.options
    snapshot, result, at = _read(call)
    origin = context.resolve_repo(options.origin, snapshot.repos) if options.origin else None
    to = context.resolve_repo(options.to, snapshot.repos) if options.to else None
    chosen = views.select_messages(result, at, channel=options.channel, status=options.status, origin=origin, to=to,
                                   everything=options.all)
    document = views.list_document(result, snapshot.events, chosen, at, snapshot.stale, snapshot.synced,
                                   idle_days=snapshot.idle_days)
    return document, views.list_lines(document)


def _run_show(call: _Call) -> Output:
    snapshot, result, at = _read(call)
    message = context.resolve_message(call.options.message, result)
    events = views.events_by_message(snapshot.events).get(message.id, ())
    document = views.with_stale(views.message_document(message, result, events, at=at, idle_days=snapshot.idle_days),
                                snapshot.stale, snapshot.synced)
    return document, views.show_lines(document)


def _run_fetch(call: _Call) -> Output:
    options = call.options
    snapshot, result, _ = _read(call)
    message = context.resolve_message(options.message, result)
    if options.repo is not None:
        acting = context.resolve_repo(context.acting_reference(options.repo, call.cwd), snapshot.repos)
        if acting != message.origin:
            raise GvsdError("not_in_repo", f"the files of a delivery are for the origin of the request "
                                           f"({message.origin}), not for {acting}")
    document = fetch.fetch(message, call.cwd, options.into, pieces=options.piece, force=options.force,
                           learn=call.learn)
    return views.with_stale(document, snapshot.stale, snapshot.synced), fetch.lines(message, document)


def _run_check(call: _Call) -> Output:
    snapshot, result, _ = _read(call, filtered=False)
    document = views.check_document(snapshot, result, snapshot.stale)
    if not document["ok"]:
        call.exit_code = 1
    return document, views.check_lines(document)


def main(argv: Optional[Sequence[str]] = None, *, env: Optional[Mapping[str, str]] = None,
         cwd: str | os.PathLike | None = None, query: privacy.Query = privacy.http_get, gh: Gh = run_gh,
         stdout: Optional[TextIO] = None, stderr: Optional[TextIO] = None, stdin: Optional[TextIO] = None) -> int:
    """Ejecuta la orden y devuelve el código de salida: 0, o 1 con cualquier error."""
    args: List[str] = list(sys.argv[1:] if argv is None else argv)
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    source = sys.stdin if stdin is None else stdin
    redact = Redactor()
    for argument in args:
        redact.learn(argument)
    as_json = "--json" in args

    def warn(message: str) -> None:
        print(f"gvsd: warning: {redact(message)}", file=err)

    try:
        try:
            with contextlib.redirect_stdout(out):
                options = _parser().parse_args(args)
        except SystemExit as stop:  # `--version` imprime y sale sin repo de datos
            return int(stop.code or 0)
        repo = None if options.command == "skills" else DataRepo.open(options.data, env=env, cwd=cwd, query=query,
                                                                       warn=warn)
        if repo is not None:
            redact.learn(repo.remote)
        folder = os.getcwd() if cwd is None else cwd
        call = _Call(options, repo, env, folder, warn, gh, source)
        call.learn = redact.learn
        document, lines = options.run(call)
    except GvsdError as exc:
        return _fail(exc.code, redact(exc.message), as_json, out, err, getattr(exc, "reason", None))
    except Exception as exc:  # `--json` promete un documento también ante un fallo no previsto
        return _fail("internal", redact(f"unexpected error: {type(exc).__name__}: {exc}"), as_json, out, err)
    if options.json:
        print(json.dumps(_redacted(document, redact)), file=out)
    else:
        for line in lines:
            print("".join(_redacted([line] if isinstance(line, str) else list(line), redact)), file=out)
    return call.exit_code


def _redacted(value: Any, redact: Redactor) -> Any:
    """El documento con todas sus cadenas, también las anidadas, por el `Redactor`, salvo las `fetch.Verbatim`."""
    if isinstance(value, fetch.Verbatim):
        return value
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: _redacted(item, redact) for key, item in value.items()}
    if isinstance(value, list):
        return [_redacted(item, redact) for item in value]
    return value


def _fail(code: str, message: str, as_json: bool, out: TextIO, err: TextIO, reason: Optional[str] = None) -> int:
    if as_json:
        error = {"code": code, "message": message}
        if reason:
            error["reason"] = reason  # `not_allowed`: el motivo del núcleo (`wrong_repo`, `invalid_transition`...)
        print(json.dumps({"error": error}), file=out)
    else:
        print(f"gvsd: error [{code}]: {message}", file=err)
    return 1
