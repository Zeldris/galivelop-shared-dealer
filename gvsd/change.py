"""El Cambio de contrato: `gvsd change`, `publish` y `adapt` (`docs/design/v0.6.md`, «Órdenes»).

Lo que no depende del Repo de datos (`plan`: los identificadores y si rompe) se decide antes de la red; de quién es el
contrato y quiénes son sus Consumidores, dentro de la escritura; y el borrador, en el checkout del Dueño, una vez
(`DraftChecker`). El Acuse, la Conformidad, la Objeción y su contestación son transiciones de `gvsd/ops.py`.
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from gart.kind_id import KindId
from gvsd import consumes as consumption, context, core, datarepo, delivery, git, ids, members as team, ops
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
    return target(text, None, "a draft")


def target(commit: Optional[str], version: Optional[str], what: str) -> Dict[str, str]:
    """`{"commit"}` (7 cifras como mínimo, las del evento) o `{"version"}` de `publish` y `adapt`; `usage` si no."""
    given = delivery.parse(commit, version, None)
    if "commit" in given and len(given["commit"]) < MIN_COMMIT:
        raise GvsdError("usage", f"not a commit id for {what} (7 to 64 hexadecimal digits): {given['commit']!r}")
    return given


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


def _found(message: str, snapshot: Snapshot, versions: ops.Versions) -> Tuple[core.Message, str]:
    found = context.resolve_message(message, core.compute(snapshot.events, versions(snapshot)))
    return found, ids.short_id(found.channel, found.id)


def publish(acting: str, message: str, given: Dict[str, str], without: Sequence[str], despite: bool,
            reason: Optional[str], actor: Dict[str, str], outcome: Dict[str, Any], *, confirm: ops.Confirm,
            versions: ops.Versions = ops.no_versions, now: ops.Clock = ids.now_instant) -> ops.Op:
    """El `publish` del Dueño (`docs/design/v0.6.md`, «Órdenes»): `given` es el commit (provisional, lo da `confirm`) o
    la versión publicada.

    Entran los Repos dados de alta que declaran el contrato de ahora y aún no son Consumidores, sea cuando sea que lo
    declararon; el Dueño no. Con respuestas que faltan, `missing_response`, salvo que `without` las nombre todas; con
    una Objeción sin contestar, `objection_open`, siempre; con una contestada y mantenida, también, salvo `despite`
    (con `reason` y actor persona, que la CLI exige). Un mensaje retirado es `not_allowed` (`after_final`) antes que
    nada: el núcleo daría por buena la publicación e ignoraría la retirada, y el error sería un `clock` falso.
    `outcome["notes"]` lleva los avisos del último intento.
    """
    event_id = ids.new_ulid()

    def op(snapshot: Snapshot) -> Write:
        repo = ops._registered(acting, snapshot)
        found, short = _found(message, snapshot, versions)
        if found.status == "withdrawn":
            raise ops.NotAllowed(f"publish on {short} is not allowed ({core.AFTER_FINAL}): the message is already "
                                 f"withdrawn", core.AFTER_FINAL)
        data: Dict[str, Any] = dict(given)
        notes: List[str] = []
        if found.channel == "change" and repo == found.origin:
            joining, notes = _consumers(found.contract["current"], repo, (), snapshot)
            joining = [name for name in joining if found.consumer(name) is None]
            if len(joining) > MAX_CONSUMERS:
                raise ops.NotAllowed(f"{len(joining)} consumers join: a publication adds at most {MAX_CONSUMERS} "
                                     f"({core.BAD_CONTENT})", core.BAD_CONTENT)
            if joining:
                data["consumers"] = joining
        event = ops._event(event_id, found.id, "publish", now(), repo, actor, data)
        ops.authorize(snapshot, event, team.message_data(found), found.origin)
        check = ops._check_change if found.channel == "change" else ops._check
        check(snapshot, event, versions, found, short)
        named = [context.resolve_repo(name, snapshot.repos) for name in without]
        _answers(found, short, named, despite, data, reason)
        result = check(snapshot, event, versions, found, short)
        data.update({key: value for key, value in confirm(repo, snapshot).items() if key in ("commit", "version")})
        outcome.update(message=found.id, short=short, event="publish", event_id=event_id, channel=found.channel,
                       to=found.to, consumers=data.get("consumers", []), notes=notes,
                       status=result.messages[found.id].effective_status)
        return Write({datarepo.event_path(found.id, event_id, "publish"): event}, f"publish {short}")
    return op


def _answers(found: core.Message, short: str, named: Sequence[str], despite: bool, data: Dict[str, Any],
             reason: Optional[str]) -> None:
    """Las respuestas con que se publica: `objection_open`, `missing_response` y lo que lo deja escrito en `data`."""
    open_ = [c.repo for c in found.consumers if c.open_objection]
    if open_:
        raise Refused("objection_open", f"the objection of {', '.join(open_)} has no answer: answer it first with "
                                        f"`gvsd reply {short} --objection <repo> \"…\"`")
    missing = [c.repo for c in found.consumers if c.response in (core.PENDING, core.SEEN)] \
        if found.contract["breaking"] else []
    for name in named:
        if name not in missing:
            raise GvsdError("usage", f"--without {name}: it is not a consumer of {short} that has not answered "
                                     f"(only those are named)")
    left = [name for name in missing if name not in named]
    if left:
        raise Refused("missing_response", f"{', '.join(left)} have not answered {short}: wait for them, or publish "
                                          f"without them with --without <repo> for each one")
    if missing:
        data["without"] = missing
    maintained = [c.repo for c in found.consumers if c.response == core.OBJECTED]
    if maintained and not despite:
        raise Refused("objection_open", f"{', '.join(maintained)} maintain their objection after its answer: publish "
                                        f"despite it only if the person decides, with --despite-objections --reason "
                                        f"\"…\" --person")
    if maintained:
        data["despite"], data["reason"] = maintained, reason


def adapt(acting: str, message: str, given: Dict[str, str], actor: Dict[str, str], outcome: Dict[str, Any], *,
          confirm: Optional[ops.Confirm], versions: ops.Versions = ops.no_versions,
          now: ops.Clock = ids.now_instant) -> ops.Op:
    """El `adapt` de un Consumidor: `given` es el commit (provisional, lo da `confirm`), la versión o `dropped`.

    En la misma escritura, su declaración de `consumes/` pasa del contrato de ahora al nuevo (si no lo declaraba, se
    añade el nuevo). Con `dropped`, no puede seguir declarando ninguno de los dos (`still_declared`).
    """
    event_id = ids.new_ulid()

    def op(snapshot: Snapshot) -> Write:
        repo = ops._registered(acting, snapshot)
        found, short = _found(message, snapshot, versions)
        data: Dict[str, Any] = dict(given)
        event = ops._event(event_id, found.id, "adapt", now(), repo, actor, data)
        ops.authorize(snapshot, event, team.message_data(found), found.origin)
        check = ops._check_change if found.channel == "change" else ops._check
        result = check(snapshot, event, versions, found, short)
        contract = found.contract
        files: Dict[str, Any] = {}
        if "dropped" in data:
            kept = [name for name in dict.fromkeys((contract["current"], contract["next"]))
                    if name in consumption.declared(snapshot.consumes.get(repo))]
            if kept:
                raise Refused("still_declared", f"{repo} still declares {', '.join(kept)}: remove it first with "
                                                f"`gvsd consumes remove {' '.join(kept)}`, then adapt with --dropped")
        else:
            moved = _moved(repo, contract["current"], contract["next"], snapshot, event["at"])
            if moved is not None:
                files[consumption.path(repo)] = moved
        if confirm is not None:
            data.update({key: value for key, value in confirm(repo, snapshot).items() if key in ("commit", "version")})
        outcome.update(message=found.id, short=short, event="adapt", event_id=event_id, channel=found.channel,
                       to=found.to, status=result.messages[found.id].effective_status)
        return Write({datarepo.event_path(found.id, event_id, "adapt"): event, **files}, f"adapt {short}")
    return op


def _moved(repo: str, current: str, following: str, snapshot: Snapshot, at: str) -> Optional[Dict[str, Any]]:
    """El `gvsd.consumes/1` de `repo` con `following` en lugar de `current` (con su `where`); `None` si no cambia."""
    if current == following:
        return None
    file = consumption.path(repo)
    broken = dict(snapshot.problems).get(file)
    if broken:  # reescribirlo perdería lo declarado
        raise Refused("bad_write", f"{file} is {broken} in the data repo: fix or remove it by hand first (gvsd check "
                                   f"says why)")
    existing = snapshot.consumes.get(repo)
    entries = {entry["id"]: entry for entry in (existing["contracts"] if existing else [])}
    old = entries.pop(current, None)
    if following in entries and old is None:
        return None
    if following not in entries:
        entries[following] = {"id": following, "added": at, **({"where": old["where"]} if old and "where" in old else {})}
    return {"kind": "gvsd.consumes/1", "repo": repo, "contracts": [entries[key] for key in sorted(entries)]}
