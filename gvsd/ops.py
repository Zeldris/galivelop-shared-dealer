"""Las `op(snapshot) -> Write` de escritura de la CLI (`docs/design/h3-cli.md`).

Cada fábrica devuelve una `op` para `DataRepo.write`: se vuelve a calcular sobre el estado de cada intento, y si ya no
vale lanza `Refused` sin escribir. Lo que hizo la `op` en su último intento queda en el diccionario `outcome` que se le
pasa. Si el estado ya es el pedido, lanza `Unchanged`: no es un fallo, y no hay commit.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Tuple

from gvsd import context, core, datarepo, ids, inbox
from gvsd.datarepo import Snapshot, Write
from gvsd.errors import GvsdError, Refused

PREFIX = "galivelop-"
_SHORT = re.compile(r"[a-z0-9][a-z0-9_-]*")  # el de `gvsd.repo/1`
_MAX_SHORT = 40

# Los Tipos de petición de `docs/design/h1-nucleo.md` (`tests/test_ops_events.py` los compara con el esquema).
REQUEST_TYPES = ("contrato", "version", "integracion", "activo", "alta", "otro")
_VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")  # el de `gvsd.event/1`
_SUBJECT_TITLE = 60  # lo que cabe del título en la primera línea del commit del Repo de datos

Op = Callable[[Snapshot], Write]
# Las versiones publicadas que se pasan al núcleo, calculadas sobre el estado de cada intento. En B2 no hay más que lo
# que salga de los Anuncios (el núcleo ya los cuenta); B3 inyecta aquí las etiquetas de los Repos esperados.
Versions = Callable[[Snapshot], Mapping[str, Iterable[str]]]
Clock = Callable[[], str]
# La comprobación de una Entrega (`gvsd/delivery.py`): (Repo que actúa, estado) -> la Entrega que se escribe.
Confirm = Callable[[str, Snapshot], Mapping[str, str]]


def no_versions(snapshot: Snapshot) -> Mapping[str, Iterable[str]]:
    return {}


class Unchanged(Exception):
    """La operación no tiene nada que escribir: el estado ya es el pedido. `document` es el que hay."""

    def __init__(self, message: str, document: Dict[str, Any]) -> None:
        super().__init__(message)
        self.message = message
        self.document = document


def default_short(repo: str) -> str:
    """El nombre corto por defecto: el nombre sin el prefijo `galivelop-`, en minúsculas, ajustado al esquema.

    Lo que el esquema no admite (el `.` de `foo.js`) pasa a `-`, se quita lo que no sea letra o cifra al principio y
    se recorta a 40 sin dejar un `-` al final del corte. Si no queda un corto válido, `usage`: hay que pasar `--short`.
    """
    name = repo.split("/", 1)[1].lower()
    if name.startswith(PREFIX) and len(name) > len(PREFIX):
        name = name[len(PREFIX):]
    short = re.sub(r"[^a-z0-9_-]", "-", name).lstrip("-_")
    if len(short) > _MAX_SHORT:
        short = short[:_MAX_SHORT].rstrip("-")
    if not _SHORT.fullmatch(short):
        raise GvsdError("usage", f"{repo} gives no usable short name: pass one with --short")
    return short


def check_short(short: str) -> str:
    """El nombre corto en minúsculas, o `usage` si no cumple el esquema de `gvsd.repo/1`."""
    given = short.strip().lower()
    if not _SHORT.fullmatch(given) or len(given) > _MAX_SHORT:
        raise GvsdError("usage", f"not a usable short name (lowercase letters, digits, - and _, up to {_MAX_SHORT}): "
                                 f"{short!r}")
    return given


def _repo_file(repo: str) -> str:
    try:
        return datarepo.repo_path(repo)
    except ValueError as exc:
        raise GvsdError("usage", str(exc)) from exc


def add_repo(reference: str, short: Optional[str], now: str, outcome: Dict[str, Any]) -> Op:
    """`repo add`: da de alta `reference` (`owner/nombre` o corto ya dado de alta) con `short` (o el de por defecto).

    Ya dado de alta: sin `short`, o con el mismo, `Unchanged`; con otro, se cambia conservando `added` y
    `subscriptions`. Un corto que usa otro Repo: `Refused` con `duplicate`.
    """
    def op(snapshot: Snapshot) -> Write:
        repo = context.resolve_repo(reference, snapshot.repos)
        outcome.update(repo=repo)
        existing = snapshot.repos.get(repo)
        wanted = check_short(short) if short is not None else \
            existing["short"] if existing else check_short(default_short(repo))
        for other, document in snapshot.repos.items():
            if other != repo and document["short"] == wanted:
                raise Refused("duplicate", f"the short name {wanted!r} already belongs to {other}: "
                                           f"pass another one with --short")
        if existing and existing["short"] == wanted:
            raise Unchanged(f"{repo} is already registered as {wanted}", existing)
        if existing:
            document = dict(existing, short=wanted)
            action = "changed"
        else:
            document = {"kind": "gvsd.repo/1", "repo": repo, "short": wanted, "added": now, "subscriptions": []}
            action = "added"
        outcome.update(action=action, document=document)
        return Write({_repo_file(repo): document}, f"repo add {repo} as {wanted}")
    return op


def subscribe(acting: str, target: str, remove: bool, outcome: Dict[str, Any]) -> Op:
    """`subscribe [--remove]`: el Repo que actúa (`acting`) recibe, o deja de recibir, los Anuncios de `target`.

    Los dos se dan como `owner/nombre` o corto. Al añadir, los dos tienen que estar dados de alta (`unknown_repo`,
    con la orden que falta); al quitar, solo el que actúa. Ya como se pide, `Unchanged`.
    """
    def op(snapshot: Snapshot) -> Write:
        repo = context.resolve_repo(acting, snapshot.repos)
        goal = context.resolve_repo(target, snapshot.repos)
        outcome.update(repo=repo, target=goal)
        document = snapshot.repos.get(repo)
        if document is None:
            raise Refused("unknown_repo", f"{repo} is not registered: run `gvsd repo add {repo}` first")
        if goal == repo:
            raise Refused("not_allowed", f"{repo} cannot subscribe to its own announcements")
        if not remove and goal not in snapshot.repos:
            raise Refused("unknown_repo", f"{goal} is not registered: run `gvsd repo add {goal}` first")
        subscriptions = list(document["subscriptions"])
        if (goal in subscriptions) == (not remove):
            state = "is not subscribed to" if remove else "is already subscribed to"
            raise Unchanged(f"{repo} {state} {goal}", document)
        if remove:
            subscriptions.remove(goal)
        else:
            subscriptions.append(goal)
        changed = dict(document, subscriptions=subscriptions)
        outcome.update(action="removed" if remove else "added", document=changed)
        verb = "unsubscribe" if remove else "subscribe"
        return Write({_repo_file(repo): changed}, f"{verb} {repo} {'from' if remove else 'to'} {goal}")
    return op


# --- eventos de los mensajes ---

class NotAllowed(Refused):
    """El núcleo ignoraría el evento: `reason` es su motivo (`wrong_repo`, `invalid_transition`, `waiting`...)."""

    def __init__(self, message: str, reason: Optional[str] = None) -> None:
        super().__init__("not_allowed", message)
        self.reason = reason


def parse_wait(text: str) -> Tuple[str, str]:
    """`grun@0.4` -> (`grun`, `0.4`): el Repo (corto o `owner/nombre`) y la versión, sin `v`; si no, `usage`."""
    reference, at, version = text.strip().rpartition("@")
    if not at or not reference.strip() or not _VERSION.fullmatch(version):
        raise GvsdError("usage", f"not a version wait (expected <repo>@<version>, like grun@0.4, with no v): {text!r}")
    return reference.strip(), version


def _registered(reference: str, snapshot: Snapshot) -> str:
    """El `owner/nombre` de un Repo que tiene que estar dado de alta (Q-34); si no, `unknown_repo` con la orden."""
    repo = context.resolve_repo(reference, snapshot.repos)
    if repo not in snapshot.repos:
        raise Refused("unknown_repo", f"{repo} is not registered: run `gvsd repo add {repo}` first")
    return repo


def _wait(text: str, snapshot: Snapshot) -> Dict[str, str]:
    reference, version = parse_wait(text)
    return {"repo": _registered(reference, snapshot), "version": version}


def _event(event_id: str, message: str, kind: str, at: str, repo: str, actor: Dict[str, str],
           data: Dict[str, Any]) -> Dict[str, Any]:
    return {"kind": "gvsd.event/1", "id": event_id, "message": message, "event": kind, "at": at, "repo": repo,
            "actor": actor, "data": data}


def _subject(text: str) -> str:
    """Un texto libre en una sola línea y corto, para el mensaje del commit."""
    line = " ".join(text.split())
    return line if len(line) <= _SUBJECT_TITLE else line[:_SUBJECT_TITLE - 3].rstrip() + "..."


def _explain(code: str, kind: str, message: core.Message, repo: str) -> str:
    """El motivo del núcleo, en inglés y con los datos del mensaje (el texto del núcleo no sale tal cual)."""
    if code == core.AFTER_FINAL:
        return f"the message is already {message.status}"
    if code == core.WRONG_REPO:
        to = f" to {message.to}" if message.to else ""
        return f"{repo} cannot {kind} it: the message is from {message.origin}{to}"
    if code == core.NOT_PERSON:
        return f"{kind} is the person's decision, not an agent's"
    if code == core.WAITING:
        wait = message.wait or {}
        return (f"the request waits for {wait.get('repo')}@{wait.get('version')}, which is not published yet, so the "
                f"destination cannot ack it")
    if code == core.INVALID_TRANSITION:
        return f"{kind} is not valid from {message.effective_status}"
    if code == core.CHANNEL_NOT_ALLOWED:
        return f"{kind} does not exist in the {message.channel} channel"
    return code


def _check(snapshot: Snapshot, event: Dict[str, Any], versions: Versions, before: Optional[core.Message],
           short: str) -> core.Result:
    """Aplica `event` con el núcleo sobre el estado del intento; si lo ignoraría, `not_allowed` con su motivo.

    Un evento anterior que dejara de aplicarse por culpa del nuevo (el reloj de otra máquina iba adelantado: el núcleo
    ordena por `at`) también se rechaza: la CLI no invalida lo ya escrito.
    """
    published = versions(snapshot)
    after = core.compute([*snapshot.events, event], published)
    known = {ignored.event for ignored in core.compute(snapshot.events, published).ignored}
    for ignored in after.ignored:
        if ignored.event == event["id"]:
            reason = _explain(ignored.code, event["event"], before, event["repo"]) if before else ignored.text
            raise NotAllowed(f"{event['event']} on {short} is not allowed ({ignored.code}): {reason}", ignored.code)
        if ignored.event not in known:
            raise NotAllowed(f"{event['event']} on {short} is not allowed (clock): it would make the event "
                             f"{ignored.event} stop applying, because that one is dated later than now (clocks out of "
                             f"step?)", "clock")
    return after


def create(acting: str, channel: str, to: str, title: str, body: Optional[str], request_type: Optional[str],
           wait: Optional[str], actor: Dict[str, str], outcome: Dict[str, Any], *,
           versions: Versions = no_versions, now: Clock = ids.now_instant) -> Op:
    """`send` (`channel` `request`) y `notify` (`notice`): el `created` de un mensaje nuevo.

    El Origen (`acting`) y el Destino (`to`) tienen que estar dados de alta, y ser distintos; `wait` es `repo@versión`.
    El id del mensaje y el del evento se eligen una vez: un reintento escribe el mismo mensaje.
    """
    message_id, event_id = ids.new_ulid(), ids.new_ulid()
    short = ids.short_id(channel, message_id)

    def op(snapshot: Snapshot) -> Write:
        origin = _registered(acting, snapshot)
        destination = _registered(to, snapshot)
        if destination == origin:
            raise NotAllowed(f"{origin} cannot send a message to itself", "same_repo")
        data: Dict[str, Any] = {"channel": channel, "to": destination, "title": title}
        if request_type is not None:
            data["request_type"] = request_type
        if body is not None:
            data["body"] = body
        if wait is not None:
            data["wait"] = _wait(wait, snapshot)
        event = _event(event_id, message_id, "created", now(), origin, actor, data)
        result = _check(snapshot, event, versions, None, short)
        outcome.update(message=message_id, short=short, event="created", event_id=event_id, channel=channel,
                       to=destination, status=result.messages[message_id].effective_status)
        what = "request" if channel == "request" else "notice"
        return Write({datarepo.event_path(message_id, event_id, "created"): event},
                     f"{what} {short} to {destination}: {_subject(title)}")
    return op


def transition(acting: str, message: str, kind: str, actor: Dict[str, str], outcome: Dict[str, Any], *,
               reason: Optional[str] = None, text: Optional[str] = None, wait: Optional[str] = None,
               delivery: Optional[Mapping[str, str]] = None, confirm: Optional[Confirm] = None,
               versions: Versions = no_versions, now: Clock = ids.now_instant) -> Op:
    """`ack`, `accept`, `reject`, `close`, `withdraw`, `reply` o `wait` sobre un mensaje (id entero, corto o sufijo).

    El Repo que actúa tiene que estar dado de alta. No hay tabla de transiciones aquí: el evento se aplica con el
    núcleo sobre el estado del intento y, si lo ignora, `NotAllowed` con su motivo y nada escrito.

    `deliver` lleva `delivery` (`{"commit"|"version"|"file": ...}`). Si hay `confirm(repo, snapshot)`, se llama solo
    cuando el núcleo ya aceptó la transición (así una Entrega que no vale no toca git) y devuelve la Entrega que se
    escribe, ya comprobada; con `commit`, el valor de `delivery` es solo provisional.
    """
    event_id = ids.new_ulid()

    def op(snapshot: Snapshot) -> Write:
        repo = _registered(acting, snapshot)
        found = context.resolve_message(message, core.compute(snapshot.events, versions(snapshot)))
        short = ids.short_id(found.channel, found.id)
        data: Dict[str, Any] = {}
        if kind == "reply":
            data["text"] = text
        elif kind == "wait":
            data["wait"] = _wait(wait or "", snapshot)
        elif kind == "deliver":
            data["delivery"] = dict(delivery or {})
        elif reason is not None:
            data["reason"] = reason
        event = _event(event_id, found.id, kind, now(), repo, actor, data)
        result = _check(snapshot, event, versions, found, short)
        if kind == "deliver" and confirm is not None:
            data["delivery"] = dict(confirm(repo, snapshot))
        outcome.update(message=found.id, short=short, event=kind, event_id=event_id, channel=found.channel,
                       to=found.to, status=result.messages[found.id].effective_status)
        detail = f" for {data['wait']['repo']}@{data['wait']['version']}" if kind == "wait" else ""
        return Write({datarepo.event_path(found.id, event_id, kind): event}, f"{kind} {short}{detail}")
    return op


def announce(acting: str, version: str, title: Optional[str], body: Optional[str], actor: Dict[str, str],
             outcome: Dict[str, Any], *, now: Clock = ids.now_instant) -> Op:
    """`announce`: el `created` de un Anuncio de `version` del Repo que actúa (tiene que estar dado de alta).

    La versión cumple el patrón de h1 (`usage` si no). Una versión que el Repo ya anunció, `duplicate`: se compara
    como el núcleo (`0.4` y `0.4.0` son la misma). Título por defecto: `<corto> <versión>`.
    """
    if not _VERSION.fullmatch(version):
        raise GvsdError("usage", f"not a version (digits and dots, with no v): {version!r}")
    message_id, event_id = ids.new_ulid(), ids.new_ulid()
    short = ids.short_id("announcement", message_id)

    def op(snapshot: Snapshot) -> Write:
        origin = _registered(acting, snapshot)
        for other in core.compute(snapshot.events).messages.values():
            if other.channel == "announcement" and other.origin == origin and other.version is not None \
                    and core.version_key(other.version) == core.version_key(version):
                raise Refused("duplicate", f"{origin} already announced {other.version} "
                                           f"({ids.short_id(other.channel, other.id)})")
        default = f"{snapshot.repos[origin]['short']} {version}"
        data: Dict[str, Any] = {"channel": "announcement", "title": title or default, "version": version}
        if body is not None:
            data["body"] = body
        event = _event(event_id, message_id, "created", now(), origin, actor, data)
        result = _check(snapshot, event, no_versions, None, short)
        outcome.update(message=message_id, short=short, event="created", event_id=event_id, channel="announcement",
                       to=None, version=version, status=result.messages[message_id].effective_status)
        return Write({datarepo.event_path(message_id, event_id, "created"): event},
                     f"announcement {short} {origin} {version}")
    return op


def ack_all(acting: str, actor: Dict[str, str], outcome: Dict[str, Any], *, versions: Versions = no_versions,
            now: Clock = ids.now_instant) -> Op:
    """`inbox --ack`: el Acuse a cada item del Buzón con `action: ack`, en una sola escritura (un commit).

    Sin nada pendiente, `Unchanged` con el Buzón que hay. `outcome` queda con `acked` (`message` y `short` de cada uno)
    y `inbox`, el Buzón ya con los estados nuevos. Los ids de los eventos se eligen una vez por mensaje.
    """
    chosen: Dict[str, str] = {}

    def op(snapshot: Snapshot) -> Write:
        repo = context.resolve_repo(acting, snapshot.repos)  # el alta solo se exige si hay algo que escribir
        published = versions(snapshot)
        before = core.compute(snapshot.events, published)
        at = now()
        document = inbox.build_inbox(before, repo, at)
        pending = [item for item in document["items"] if item["action"] == "ack"]
        if not pending:
            raise Unchanged(f"nothing to acknowledge in the inbox of {repo}", document)
        _registered(repo, snapshot)
        events = [_event(chosen.setdefault(item["id"], ids.new_ulid()), item["id"], "ack", at, repo, actor, {})
                  for item in pending]
        after = core.compute([*snapshot.events, *events], published)
        known = {ignored.event for ignored in before.ignored}
        new = {event["id"] for event in events}
        for ignored in after.ignored:
            if ignored.event in new or ignored.event not in known:
                shown = ignored.event if ignored.event not in new else "the ack"
                raise NotAllowed(f"ack is not allowed ({ignored.code}): it would not apply or would invalidate "
                                 f"{shown}: {ignored.text}", ignored.code)
        shorts = [item["short"] for item in pending]
        outcome.update(acked=[{"message": item["id"], "short": item["short"]} for item in pending],
                       inbox=inbox.build_inbox(after, repo, at))
        subject = ", ".join(shorts) if len(shorts) <= 4 else f"{len(shorts)} messages"
        return Write({datarepo.event_path(event["message"], event["id"], "ack"): event for event in events},
                     f"ack {subject}")
    return op
