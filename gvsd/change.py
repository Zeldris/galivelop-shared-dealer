"""Crear un Cambio de contrato: `gvsd change` (`docs/design/v0.6.md`, «Órdenes»).

Lo que no depende del Repo de datos (`plan`: los identificadores y si rompe) se decide antes de la red; de quién es el
contrato y quiénes son sus Consumidores, dentro de la escritura; y el borrador, en el checkout del Dueño, una vez
(`DraftChecker`). El Acuse, la Conformidad, la Objeción y su contestación son transiciones de `gvsd/ops.py`.
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from gart.kind_id import KindId
from gvsd import consumes as consumption, context, core, datarepo, delivery, git, ids, ops
from gvsd.datarepo import Snapshot, Write
from gvsd.errors import GvsdError, Refused

MAX_CONSUMERS = 200  # el de `gvsd.event/1`
MAX_CONTRACT = 200  # los caracteres de un identificador de contrato en `gvsd.event/1`
MIN_COMMIT = 7  # las cifras de un commit en `gvsd.event/1` (`delivery.parse` deja 4)


def plan(current: str, to: Optional[str], breaking: bool) -> Dict[str, Any]:
    """El `contract` del evento; `usage` si `--to` o `--breaking` no valen para `current`. Sin red ni Repo de datos."""
    for text in (current, to):
        if text is not None and len(text) > MAX_CONTRACT:
            raise GvsdError("usage", f"not a contract id (more than {MAX_CONTRACT} characters): {text[:40]!r}...")
    now = KindId.parse(consumption.parse_id(current))
    if to is None:
        if breaking and not now.provisional:
            raise GvsdError("usage", f"a breaking change of {current} needs a higher version: give it with --to (only "
                                     f"a /0 version, which is provisional, breaks without one)")
        return {"current": current, "next": current, "breaking": breaking}
    following = KindId.parse(consumption.parse_id(to))
    if (following.namespace, following.name) != (now.namespace, now.name):
        raise GvsdError("usage", f"--to {to} is not another version of {current}")
    if following.version <= now.version:
        raise GvsdError("usage", f"--to {to} is not a higher version than {current}: leave --to out for a compatible "
                                 f"change (or use --breaking, in a /0 version)")
    return {"current": current, "next": to, "breaking": True}


def draft_commit(text: Optional[str]) -> Dict[str, str]:
    """El commit del borrador, de 7 cifras como mínimo (el evento lo exige); `usage` si no, antes de la red."""
    commit = delivery.parse(text, None, None)
    if len(commit["commit"]) < MIN_COMMIT:
        raise GvsdError("usage", f"not a commit id for a draft (7 to 64 hexadecimal digits): {commit['commit']!r}")
    return commit


def schema_path(text: str) -> str:
    """La ruta de `--schema`, relativa a la raíz del repo del Dueño; `usage` si no lo es."""
    path = delivery._relative(text)
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        raise GvsdError("usage", f"the schema path is not UTF-8: {text!r}") from None
    return path


class DraftChecker(delivery.Checker):
    """El borrador, comprobado como el commit de una Entrega: en el remoto del Dueño y con su esquema dentro."""

    what = "the draft"

    def __init__(self, commit: Dict[str, str], schema: str, following: str, cwd: str | os.PathLike,
                 warn: Callable[[str], None]) -> None:
        super().__init__(commit, cwd, warn)
        self.schema, self.following = schema, following

    def _check(self, repo: str, snapshot: Snapshot) -> Dict[str, str]:
        try:
            sha = super()._check(repo, snapshot)["commit"]
        except GvsdError as exc:
            if exc.message != context.NO_ORIGIN:
                raise
            raise GvsdError("not_in_repo", f"the draft is checked in a checkout of the owner ({repo}), and this folder "
                                           f"has no git origin that names a repo: run `change` from a checkout of the "
                                           f"owner") from exc
        check_schema(self.schema, self._content(sha), self.following)
        return {"commit": sha, "schema": self.schema}

    def _content(self, sha: str) -> bytes:
        """Los bytes de `--schema` en el commit (nunca los del disco); `usage` si no es un archivo suyo."""
        listed = git.run("--literal-pathspecs", "ls-tree", "-z", "--full-tree", sha, "--", self.schema, cwd=self.cwd,
                         timeout=delivery.READ_TIMEOUT, text=False).stdout
        entry = listed.split(b"\0", 1)[0].partition(b"\t")[0].decode("ascii")
        if not entry:
            raise GvsdError("usage", f"{self.schema} is not in the commit {sha[:7]}: --schema is a path from the root "
                                     f"of the repo")
        mode, kind, oid = entry.split()
        if mode not in ("100644", "100755"):
            what = {"tree": "a folder", "commit": "a submodule"}.get(kind, "a symbolic link")
            raise GvsdError("usage", f"{self.schema} is {what} in the commit {sha[:7]}: --schema is a file")
        return git.run("cat-file", "blob", oid, cwd=self.cwd, timeout=delivery.READ_TIMEOUT, text=False).stdout


def check_schema(path: str, content: bytes, following: str) -> None:
    """Si el archivo es JSON, su `$id` tiene que ser `following` (`wrong_schema`).

    Es JSON el que se llama `.json` (y entonces uno que no se entiende es `usage`) y cualquier otro que contenga un
    objeto JSON; lo demás (Markdown, YAML…) no se mira.
    """
    named = path.lower().endswith(".json")
    try:
        document = json.loads(content.decode("utf-8").removeprefix("\ufeff"))
    except (ValueError, RecursionError) as exc:  # `UnicodeDecodeError` y `JSONDecodeError` son `ValueError`
        if named:
            raise GvsdError("usage", f"{path} is not valid JSON in UTF-8: {exc}") from exc
        return
    if not isinstance(document, dict):
        if named:
            raise Refused("wrong_schema", f"{path} is not a schema: it has no $id, and it must be {following}")
        return
    found = document.get("$id")
    if found != following:
        has = f"its $id is {json.dumps(found)}" if "$id" in document else "it has no $id"
        raise Refused("wrong_schema", f"{path} is not the schema of {following}: {has}")


def _check_owner(contract: str, repo: str, snapshot: Snapshot, owners: Dict[str, str]) -> None:
    name = owners.get(consumption.namespace_of(contract))
    if name is None or consumption.is_own(contract, repo, owners):
        return
    known = [other for other in sorted(snapshot.repos) if other.split("/", 1)[1] == name]
    raise Refused("not_owner", f"{contract} belongs to {' or '.join(known) or name}, not to {repo}: only its owner "
                               f"changes it")


def _consumers(contract: str, origin: str, also: Sequence[str], snapshot: Snapshot) -> Tuple[List[str], List[str]]:
    """Los Consumidores (los que declaran `contract`, más `also`), sin repetir y por nombre, y los avisos de los que
    faltan: un declarado sin alta no podría contestar ni adaptarse, y el cambio no se cerraría nunca."""
    chosen = set()
    notes = []
    for repo, document in sorted(snapshot.consumes.items()):
        if contract not in consumption.declared(document) or repo == origin:
            continue
        if repo in snapshot.repos:
            chosen.add(repo)
        else:
            notes.append(f"{repo} declares {contract} but is not registered, so it is left out (gvsd repo add {repo})")
    for file, reason in snapshot.problems:
        if file.startswith(f"{consumption.FOLDER}/"):
            notes.append(f"{file} is {reason} in the data repo, so what it declares is not counted (see gvsd check)")
    for reference in also:
        repo = ops._registered(reference, snapshot)
        if repo == origin:
            raise ops.NotAllowed(f"--also {reference}: {origin} owns the contract and cannot be its consumer "
                                 f"(same_repo)", "same_repo")
        chosen.add(repo)
    return sorted(chosen), notes


def create(acting: str, contract: Dict[str, Any], title: str, body: str, also: Sequence[str],
           draft: Dict[str, str], actor: Dict[str, str], outcome: Dict[str, Any], *, confirm: ops.Confirm,
           now: ops.Clock = ids.now_instant) -> ops.Op:
    """El `created` de un Cambio de contrato (`contract`, de `plan`) del Repo que actúa, que tiene que ser su Dueño.

    `draft` es provisional, como la Entrega de `ops.transition`: `confirm` da el comprobado, y solo se llama si todo lo
    demás vale. `outcome["notes"]` lleva los avisos del último intento.
    """
    message_id, event_id = ids.new_ulid(), ids.new_ulid()
    short = ids.short_id("change", message_id)
    current, following = contract["current"], contract["next"]
    owners = consumption.namespaces()

    def op(snapshot: Snapshot) -> Write:
        origin = ops._registered(acting, snapshot)
        _check_owner(current, origin, snapshot, owners)
        consumers, notes = _consumers(current, origin, also, snapshot)
        if not consumers:
            raise Refused("no_consumers", "; ".join([
                f"no registered repo declares {current}, so there is nobody to tell and nothing is written: name who "
                f"uses it with --also <repo>, or have them run `gvsd consumes add {current}`", *notes]))
        if len(consumers) > MAX_CONSUMERS:
            raise ops.NotAllowed(f"{len(consumers)} consumers: a contract change goes to at most {MAX_CONSUMERS} "
                                 f"({core.BAD_CONTENT})", core.BAD_CONTENT)
        data: Dict[str, Any] = {"channel": "change", "title": title, "body": body, "contract": dict(contract),
                                "draft": dict(draft), "consumers": consumers}
        event = ops._event(event_id, message_id, "created", now(), origin, actor, data)
        ops.authorize(snapshot, event)
        result = ops._check(snapshot, event, ops.no_versions, None, short)
        data["draft"] = dict(confirm(origin, snapshot))
        outcome.update(message=message_id, short=short, event="created", event_id=event_id, channel="change", to=None,
                       consumers=consumers, notes=notes, status=result.messages[message_id].effective_status)
        step = current if following == current else f"{current} to {following}"
        return Write({datarepo.event_path(message_id, event_id, "created"): event},
                     f"change {short} {step}: {ops._subject(title)}")
    return op
