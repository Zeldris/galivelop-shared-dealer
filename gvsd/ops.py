"""Las `op(snapshot) -> Write` de escritura de la CLI (`docs/design/h3-cli.md`).

Cada fábrica devuelve una `op` para `DataRepo.write`: se vuelve a calcular sobre el estado de cada intento, y si ya no
vale lanza `Refused` sin escribir. Lo que hizo la `op` en su último intento queda en el diccionario `outcome` que se le
pasa. Si el estado ya es el pedido, lanza `Unchanged`: no es un fallo, y no hay commit.
"""

from __future__ import annotations

import calendar
import dataclasses
import re
import time
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from gvsd import consumes as consumption, context, core, datarepo, ids, inbox, members as team, schemas
from gvsd.datarepo import SETTINGS, Snapshot, Write
from gvsd.errors import GvsdError, Refused

PREFIX = "galivelop-"
_SHORT = re.compile(r"[a-z0-9][a-z0-9_-]*")  # el de `gvsd.repo/1`
_MAX_SHORT = 40

# Los Tipos de petición de `docs/design/h1-nucleo.md` (`tests/test_ops_events.py` los compara con el esquema).
REQUEST_TYPES = ("contrato", "version", "integracion", "activo", "consulta", "alta", "otro")
_VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")  # el de `gvsd.event/1`
_SUBJECT_TITLE = 60  # lo que cabe del título en la primera línea del commit del Repo de datos

Op = Callable[[Snapshot], Write]
# Las versiones publicadas que se pasan al núcleo, calculadas sobre el estado de cada intento. En B2 no hay más que lo
# que salga de los Anuncios (el núcleo ya los cuenta); B3 inyecta aquí las etiquetas de los Repos esperados.
Versions = Callable[[Snapshot], Mapping[str, Iterable[str]]]
Clock = Callable[[], str]
# La comprobación de una Entrega (`gvsd/delivery.py`): (Repo que actúa, estado) -> la Entrega que se escribe.
Confirm = Callable[[str, Snapshot], Mapping[str, str]]


# El correo de git de quien escribe, pedido solo si hace falta (con permisos activos): `None` si no hay.
EmailSource = Callable[[], Optional[str]]


def no_versions(snapshot: Snapshot) -> Mapping[str, Iterable[str]]:
    return {}


def no_email() -> Optional[str]:
    return None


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


def add_repo(reference: str, short: Optional[str], now: str, outcome: Dict[str, Any], *,
             email: EmailSource = no_email) -> Op:
    """`repo add`: da de alta `reference` (`owner/nombre` o corto ya dado de alta) con `short` (o el de por defecto).

    Ya dado de alta: sin `short`, o con el mismo, `Unchanged`; con otro, se cambia conservando `added` y
    `subscriptions`. Un corto que usa otro Repo: `Refused` con `duplicate`. Con permisos activos, solo un Miembro
    admin o con `receives` o `sends` sobre ese Repo (`authorize_repo`); `email()` da su correo.
    """
    def op(snapshot: Snapshot) -> Write:
        repo = context.resolve_repo(reference, snapshot.repos)
        outcome.update(repo=repo)
        authorize_repo(snapshot, repo, email, now, "register or rename", either_side=True)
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


def subscribe(acting: str, target: str, remove: bool, outcome: Dict[str, Any], *,
              email: EmailSource = no_email, now: Clock = ids.now_instant) -> Op:
    """`subscribe [--remove]`: el Repo que actúa (`acting`) recibe, o deja de recibir, los Anuncios de `target`.

    Los dos se dan como `owner/nombre` o corto. Al añadir, los dos tienen que estar dados de alta (`unknown_repo`,
    con la orden que falta); al quitar, solo el que actúa. Ya como se pide, `Unchanged`. Con permisos activos, solo
    un Miembro admin o con `receives` o `sends` sobre el Repo que actúa (`authorize_repo`).
    """
    def op(snapshot: Snapshot) -> Write:
        repo = context.resolve_repo(acting, snapshot.repos)
        goal = context.resolve_repo(target, snapshot.repos)
        outcome.update(repo=repo, target=goal)
        authorize_repo(snapshot, repo, email, now(), "change the subscriptions of")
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


def consumes_change(acting: str, contracts: Sequence[str], remove: bool, where: Optional[str],
                    outcome: Dict[str, Any], *, email: EmailSource = no_email, now: Clock = ids.now_instant) -> Op:
    """`consumes add|remove`: el Repo que actúa declara, o deja de declarar, que consume `contracts`.

    Los identificadores ya vienen bien formados (`consumption.parse_id`). Un contrato del propio Repo (su namespace en
    `gart/namespaces.json`) es `not_allowed`. Con permisos activos, lo mismo que `subscribe` (`authorize_repo`); el
    Repo que actúa tiene que estar dado de alta (`unknown_repo`). Se rehace sobre el estado de cada intento, así que
    dos máquinas que declaran a la vez conservan las dos. Declarar lo ya declarado (con el mismo `where`, o sin él) o
    quitar lo que no está no escribe nada: `Unchanged`. Un `consumes/` del Repo que la lectura no entendió es `bad_write`. `add` con otro `where` lo cambia.
    """
    def op(snapshot: Snapshot) -> Write:
        repo = context.resolve_repo(acting, snapshot.repos)
        outcome.update(repo=repo)
        authorize_repo(snapshot, repo, email, now(), "change the consumes of")
        if repo not in snapshot.repos:
            raise Refused("unknown_repo", f"{repo} is not registered: run `gvsd repo add {repo}` first")
        file = consumption.path(repo)
        broken = dict(snapshot.problems).get(file)
        if broken:  # reescribirlo, o dar por vacío lo que no se pudo leer, perdería lo declarado
            raise Refused("bad_write", f"{file} is {broken} in the data repo: fix or remove it by hand first "
                                       f"(gvsd check says why)")
        owners = consumption.namespaces()
        if not remove:
            for contract in contracts:
                if consumption.is_own(contract, repo, owners):
                    raise Refused("not_allowed", f"{contract} belongs to {repo} itself: a repo does not consume its "
                                                 f"own contracts")
        existing = snapshot.consumes.get(repo)
        entries = {entry["id"]: entry for entry in (existing["contracts"] if existing else [])}
        stamp = now()
        changed, same = [], []
        for contract in dict.fromkeys(contracts):
            current = entries.get(contract)
            if remove:
                (changed if current else same).append(contract)
                entries.pop(contract, None)
            elif current is None:
                changed.append(contract)
                entries[contract] = {"id": contract, "added": stamp, **({"where": where} if where else {})}
            elif where and current.get("where") != where:
                changed.append(contract)
                entries[contract] = dict(current, where=where)
            else:
                same.append(contract)
        document = {"kind": "gvsd.consumes/1", "repo": repo, "contracts": [entries[key] for key in sorted(entries)]}
        outcome.update(action="removed" if remove else "added", changed=changed, unchanged=same, document=document)
        if not changed:
            state = "does not declare" if remove else "already declares"
            raise Unchanged(f"{repo} {state} {', '.join(same)}", existing or document)
        verb = "remove" if remove else "add"
        return Write({consumption.path(repo): document}, f"consumes {verb} {repo}: {', '.join(changed)}")
    return op


# --- Equipos (`docs/design/v0.4.md`) ---

# Dónde lee gvsd el correo (`cli._git_email`): el de la carpeta de trabajo de git en la que corre (local o global);
# fuera de una (la app, el Vigía), el del clon del Repo de datos, que cae al global si no tiene uno propio.
EMAIL_HELP = ("set it with `git config --global user.email you@example.com` (gvsd reads the user.email of the git "
              "checkout it runs in; outside one, as from the app or the watcher, the one of its clone of the data "
              "repo, which falls back to the global one)")
NO_EMAIL_HELP = f"this data repo has permissions (members/) and git gives no user.email: {EMAIL_HELP}"


def unreadable_members(snapshot: Snapshot) -> list:
    """Las rutas bajo `members/` que la lectura no entendió (`snapshot.problems`): cualquiera puede ser un Miembro."""
    return sorted(path for path, _ in snapshot.problems if path.startswith("members/"))


def closed_reason(snapshot: Snapshot, timeline: team.Timeline) -> Optional[str]:
    """Por qué los permisos están cerrados (LEV-2); `None` si están activos o si no hay nada bajo `members/`.

    Cerrados: sin ninguna entrada válida (`timeline` inactivo) y con algo bajo `members/`: un archivo que no se pudo
    leer, o un Miembro legible cuyas entradas descarta todas `replay` (p. ej. se borró a mano el del admin). Ese Repo
    no está «sin Miembros»: nadie escribe con permiso, nadie ve nada y nadie se hace primer admin hasta arreglarlo.
    """
    if timeline.active:
        return None
    unread = unreadable_members(snapshot)
    if unread:
        return (f"{unread[0]} cannot be read, so this data repo may have members and permissions stay closed: "
                f"fix or remove it by hand")
    if snapshot.members:
        path = team.path(min(snapshot.members))
        return (f"{path} has no valid entry (its admin is missing), so this data repo has members and permissions "
                f"stay closed: fix or remove it by hand")
    return None


def _timeline(snapshot: Snapshot, at: str) -> Tuple[Optional[team.Timeline], Optional[str]]:
    """Los permisos del Repo de datos si están activos en `at` (si no, `None`: sin `members/`, o antes de la primera),
    y el motivo por el que están cerrados (`closed_reason`).
    """
    timeline = team.replay(snapshot.members.values())
    if timeline.active:
        return (timeline if at >= timeline.since else None), None
    return None, closed_reason(snapshot, timeline)


def authorize(snapshot: Snapshot, event: Mapping[str, Any], data: Optional[Mapping[str, Any]] = None,
              origin: Optional[str] = None) -> None:
    """Con permisos activos, rechaza (`not_permitted`, `no_email`) un evento que su correo no puede escribir.

    `data` y `origin` son los del `created` del mensaje (los del propio evento si él lo es); la regla es la de
    `members.denied`, la misma con la que `check` informa de lo ya escrito.
    """
    email = event["actor"].get("email")
    perms = _member_perms(snapshot, lambda: email, event["at"])
    if perms is None:
        return
    reason = team.denied(perms, event, data, origin)
    if reason:
        raise Refused(team.NOT_PERMITTED, f"{email} is not permitted: {reason}")


def _member_perms(snapshot: Snapshot, email: EmailSource, at: str) -> Optional[team.Permissions]:
    """Los permisos de quien escribe en `at`; `None` si no hay permisos activos (y entonces no se pide el correo).

    Activos: sin correo, `no_email`; un correo que no es Miembro, `not_permitted`. Cerrados por un Miembro ilegible,
    `not_permitted` con su ruta, para cualquiera.
    """
    timeline, closed = _timeline(snapshot, at)
    if closed:
        raise Refused(team.NOT_PERMITTED, closed)
    if timeline is None:
        return None
    who = email()
    if not who:
        raise Refused(team.NO_EMAIL, NO_EMAIL_HELP)
    perms = timeline.at(who, at)
    if perms is None:
        raise Refused(team.NOT_PERMITTED, f"{who} is not a member of this data repo: an admin adds them with "
                                          f"`gvsd members add {who}`")
    return perms


def authorize_repo(snapshot: Snapshot, repo: str, email: EmailSource, at: str, what: str, *,
                   either_side: bool = False) -> None:
    """Con permisos activos (Q-97), `repos/<repo>` solo lo cambia un Miembro admin o con `receives` o `sends` sobre
    `repo`; si no, `not_permitted` (o `no_email`). Sin permisos, nada.

    `sends` cuenta con `repo` de origen; con `either_side`, también de destino (`repo add`: quien envía a un Repo lo
    da de alta para poder enviarle). `subscribe` cambia lo que llega al Repo que actúa: solo de origen.
    """
    perms = _member_perms(snapshot, email, at)
    if perms is None or perms.admin or perms.can_receive(repo) or perms.can_send_from(repo) \
            or (either_side and any(team.matches(b, repo) for _, b in perms.sends)):
        return
    raise Refused(team.NOT_PERMITTED, f"{email()} is not permitted to {what} {repo}: it takes an admin, or a member "
                                      f"that receives or sends on {repo}")


def _subscribers(snapshot: Snapshot) -> Dict[str, list]:
    """Origen -> los Repos dados de alta que están suscritos a sus Anuncios; se calcula una vez por lectura."""
    by_origin: Dict[str, list] = {}
    for repo, document in snapshot.repos.items():
        for origin in dict.fromkeys(document.get("subscriptions", [])):
            by_origin.setdefault(origin, []).append(repo)
    return by_origin


def restrict(snapshot: Snapshot, email: Optional[str], at: str) -> Snapshot:
    """Lo que `email` puede ver (`members.can_see`): el estado con solo los eventos de sus mensajes.

    Sin permisos activos, el mismo estado; activos y sin correo, `no_email`; un correo que no es Miembro no ve nada,
    ni nadie con los permisos cerrados por un Miembro ilegible (`_timeline`).
    """
    timeline, closed = _timeline(snapshot, at)
    if closed:  # como quien no es Miembro: nada
        return dataclasses.replace(snapshot, events=[])
    if timeline is None:
        return snapshot
    if not email:
        raise GvsdError(team.NO_EMAIL, NO_EMAIL_HELP)
    perms = timeline.at(email, at)
    visible = set()
    if perms is not None:
        subscribers = _subscribers(snapshot)
        visible = {m.id for m in core.compute(snapshot.events).messages.values()
                   if team.can_see(perms, m.channel, m.origin, m.to, subscribers.get(m.origin, ()),
                                   [c.repo for c in m.consumers])}
    return dataclasses.replace(snapshot, events=[e for e in snapshot.events if e["message"] in visible])


def compute_visible(snapshot: Snapshot, email: Optional[str], at: str,
                    published: Optional[Mapping[str, Iterable[str]]] = None) -> Tuple[Snapshot, core.Result]:
    """`restrict` y el estado de lo que se ve, con las versiones publicadas de TODOS los Anuncios, también los ocultos.

    Si no, una Espera cumplida solo por un Anuncio que `email` no ve saldría `waiting` para él y `open` para los demás.
    """
    restricted = restrict(snapshot, email, at)
    if restricted is snapshot:
        return snapshot, core.compute(snapshot.events, published)
    everything = core.compute(snapshot.events, published).published
    return restricted, core.compute(restricted.events, everything)


def parse_sends(items: Iterable[str]) -> list:
    """`DESDE:A` -> `{"from", "to"}`; si no tiene esa forma, `usage`."""
    pairs = []
    for item in items:
        origin, colon, destination = item.strip().lower().partition(":")
        if not colon or not origin or not destination:
            raise GvsdError("usage", f"not a send permission (expected FROM:TO, like acme/a:acme/*): {item!r}")
        pairs.append({"from": origin, "to": destination})
    return pairs


def _after(instant: str) -> str:
    """El instante un milisegundo después."""
    seconds = calendar.timegm(time.strptime(instant[:19], "%Y-%m-%dT%H:%M:%S"))
    return ids.format_instant(seconds * 1000 + int(instant[20:23]) + 1)


def _last_at(document: Optional[Mapping[str, Any]]) -> Optional[str]:
    """El `at` más tardío del historial de un Miembro; `None` si no hay."""
    instants = [e["at"] for e in (document or {}).get("history", []) if isinstance(e, dict) and isinstance(e.get("at"), str)]
    return max(instants) if instants else None


def _owners(snapshot: Snapshot) -> list:
    return sorted({repo.split("/", 1)[0] for repo in snapshot.repos})


def members_change(action: str, by: Optional[str], email: str, outcome: Dict[str, Any], *,
                   admin: Optional[bool] = None, receives: Optional[Iterable[str]] = None,
                   sends: Optional[Iterable[str]] = None, now: Clock = ids.now_instant) -> Op:
    """`members add|set|remove`: una entrada más en el historial de `email`, de `by` (el correo de git de quien escribe).

    Solo un admin cambia Miembros (`not_permitted`). El primer `add` de un Repo de datos sin `members/` da antes de
    alta a `by` como admin (`owner/*` de cada dueño de los Repos dados de alta, un milisegundo antes: así `replay` la
    acepta primero). `set` cambia solo lo que se da; `remove` deja una entrada `removed`.
    """
    target = team.normalize(email)

    def op(snapshot: Snapshot) -> Write:
        for who in (target, by and team.normalize(by)):
            if who:
                try:
                    team.path(who)
                except ValueError as exc:
                    raise GvsdError("usage", f"not a usable email for a member: {exc}") from exc
        if not by:
            raise GvsdError(team.NO_EMAIL, f"git gives no user.email and members are changed in the name of that "
                                           f"email: {EMAIL_HELP}")
        author = team.normalize(by)
        at = now()
        timeline = team.replay(snapshot.members.values())
        files: Dict[str, Any] = {}
        outcome.update(email=target, activated=False)
        if not timeline.active:
            if action != "add":
                raise Refused("unknown_member", f"{target} is not a member: this data repo has no members yet; "
                                                f"run `gvsd members add` first")
            closed = closed_reason(snapshot, timeline)
            if closed:
                # Un Miembro ilegible o sin entrada válida puede ser (o venir de) el admin: si no, cualquiera se haría
                # admin. Así, el primer admin solo lo da un Repo de datos sin nada bajo `members/`.
                raise Refused(team.NOT_PERMITTED, closed)
            owners = _owners(snapshot)
            first = {"at": at, "by": author, "admin": True, "receives": [f"{o}/*" for o in owners],
                     "sends": [{"from": f"{a}/*", "to": f"{b}/*"} for a in owners for b in owners]}
            files[team.path(author)] = {"kind": "gvsd.member/1", "email": author, "history": [first]}
            at = _after(at)
            outcome["activated"] = True
        else:
            # `replay` ordena por `at`: con el reloj de otro admin adelantado, el cambio no puede quedar antes de lo suyo
            for who in (target, author):
                last = _last_at(snapshot.members.get(who))
                if last is not None and at <= last:
                    at = _after(last)
            now_perms = timeline.at(author, at)
            if now_perms is None or not now_perms.admin:
                raise Refused(team.NOT_PERMITTED, f"{author} is not an admin: only an admin changes the members")
        for other in snapshot.members:
            if other != target and team.path(other) == team.path(target):
                raise Refused("duplicate", f"{team.path(target)} already belongs to {other}: {target} would "
                                           f"overwrite their file")
        current = snapshot.members.get(target)
        # `activated`: el documento del autor recién creado es el vigente si el objetivo es él mismo.
        history = list(files[team.path(target)]["history"]) if team.path(target) in files else             list(current["history"]) if current else []
        existing = timeline.at(target, at) if timeline.active else (
            team.Permissions(True, tuple(first["receives"]), tuple((x["from"], x["to"]) for x in first["sends"]))
            if target == author else None)
        if action == "add" and existing is not None:
            if outcome["activated"]:
                if admin is None and receives is None and sends is None:
                    outcome.update(action="activated", member=_member(existing))
                    return Write(files, f"members activate {author}")
            else:
                raise Refused("duplicate", f"{target} is already a member: change them with `gvsd members set`")
        if action in ("set", "remove") and existing is None:
            raise Refused("unknown_member", f"{target} is not a member")
        if action == "remove":
            entry = {"at": at, "by": author, "admin": False, "receives": [], "sends": [], "removed": True}
        else:
            base = existing or team.Permissions()
            entry = {"at": at, "by": author,
                     "admin": base.admin if admin is None else admin,
                     "receives": sorted(set(x.strip().lower() for x in receives)) if receives is not None
                     else list(base.receives),
                     "sends": parse_sends(sends) if sends is not None else [{"from": a, "to": b} for a, b in base.sends]}
            if action == "set" and existing is not None and _member_of(entry) == _member(existing):
                raise Unchanged(f"{target} already has those permissions", current)
        if (action == "remove" or not entry["admin"]) and existing is not None and existing.admin \
                and not _other_admin(timeline, target, at, outcome["activated"], author):
            raise Refused("not_allowed", f"{target} is the last admin: make another member admin first")
        history.append(entry)
        document = {"kind": "gvsd.member/1", "email": target, "history": history}
        problems = schemas.validate(document)
        if problems:
            raise GvsdError("usage", f"not valid permissions: {'; '.join(problems)}")
        files[team.path(target)] = document
        outcome.update(action={"add": "added", "set": "changed", "remove": "removed"}[action], member=_member_of(entry))
        return Write(files, f"members {action} {target}")
    return op


def _member_of(entry: Mapping[str, Any]) -> Dict[str, Any]:
    return {"admin": entry["admin"], "receives": list(entry["receives"]), "sends": list(entry["sends"])}


def _member(perms: team.Permissions) -> Dict[str, Any]:
    return {"admin": perms.admin, "receives": list(perms.receives),
            "sends": [{"from": a, "to": b} for a, b in perms.sends]}


def _other_admin(timeline: team.Timeline, target: str, at: str, activated: bool, author: str) -> bool:
    """Si queda algún admin vigente distinto de `target`."""
    if activated:
        return author != target
    return any(perms is not None and perms.admin
               for who in timeline.entries if who != target for perms in [timeline.at(who, at)])


# --- ajustes del Repo de datos ---

def settings_change(days: int, email: EmailSource, now: Clock = ids.now_instant) -> Op:
    """`settings --idle-days`: reescribe `gvsd-settings.json`, también si estaba ilegible.

    Con permisos activos, solo un admin (`not_permitted`, `no_email`). Ya escrito ese valor, `Unchanged`.
    """
    document = {"kind": "gvsd.settings/1", "idle_days": days}
    problems = schemas.validate(document)
    if problems:
        raise GvsdError("usage", f"not valid settings: {'; '.join(problems)}")

    def op(snapshot: Snapshot) -> Write:
        perms = _member_perms(snapshot, email, now())
        if perms is not None and not perms.admin:
            raise Refused(team.NOT_PERMITTED, f"{email()} is not an admin: only an admin changes the settings")
        if not snapshot.idle_default and snapshot.idle_days == days:
            raise Unchanged(f"idle days are already {days}", document)
        return Write({SETTINGS: document}, f"settings idle-days {days}")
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


# La orden que hace en un Canal lo que se pidió con la del otro.
_OTHER_CHANNEL = {("change", "accept"): "agree", ("change", "reject"): "object", ("request", "agree"): "accept",
                  ("request", "object"): "reject"}


def _explain(code: str, kind: str, message: core.Message, repo: str, objection: Optional[str] = None) -> str:
    """El motivo del núcleo, en inglés y con los datos del mensaje (el texto del núcleo no sale tal cual)."""
    if code == core.AFTER_FINAL:
        return f"the message is already {message.status}"
    if message.channel == "change" and code in (core.WRONG_REPO, core.INVALID_TRANSITION):
        return _explain_change(code, kind, message, repo, objection)
    if code == core.WRONG_REPO:
        to = f" to {message.to}" if message.to else ""
        return f"{repo} cannot {kind} it: the message is from {message.origin}{to}"
    if code == core.NOT_PERSON:
        return (f"{kind} is the person's decision, not an agent's: ask the person and, if they decide, run it again "
                f"with --person")
    if code == core.WAITING:
        wait = message.wait or {}
        return (f"the request waits for {wait.get('repo')}@{wait.get('version')}, which is not published yet, so the "
                f"destination cannot ack it")
    if code == core.INVALID_TRANSITION:
        return f"{kind} is not valid from {message.effective_status}"
    if code == core.CHANNEL_NOT_ALLOWED:
        other = _OTHER_CHANNEL.get((message.channel, kind))
        hint = f": use `gvsd {other}`" if other else ""
        return f"{kind} does not exist in the {message.channel} channel{hint}"
    if code == core.NO_CREATED:
        return f"the message was created at {message.created}, which is later than now (clocks out of step?)"
    return code


def _explain_change(code: str, kind: str, message: core.Message, repo: str, objection: Optional[str]) -> str:
    """`_explain` de lo que depende del Consumidor en un Cambio de contrato, en el orden en que lo mira el núcleo."""
    consumer = message.consumer(repo)
    if code == core.WRONG_REPO:
        if kind in ("publish", "close", "withdraw"):
            return f"only the owner of the contract, {message.origin}, can {kind} it"
        if consumer is not None:
            return f"only the owner of the contract, {message.origin}, answers an objection"
        if kind == "reply":
            return f"{repo} is neither the owner ({message.origin}) nor a consumer of this contract change"
        return f"{repo} cannot {kind} it: it is not a consumer of this contract change"
    if kind == "reply" and objection is not None:
        objector = message.consumer(objection)
        return f"{objection} has no objection to answer: its answer is {objector.response if objector else 'unknown'}"
    if kind == "adapt" and consumer is not None and consumer.adapted is not None:
        return f"{repo} has already adapted"
    if kind in ("ack", "agree", "object") and consumer is not None:
        if not message.contract["breaking"]:
            return f"{kind} is not valid: a compatible change asks for no answer, only to adapt once it is published"
        if message.status == "open" and kind != "ack":  # solo falta el Acuse: de conforme a objeción se puede pasar
            return f"{kind} is not valid: {repo} has not acknowledged it yet (run `gvsd ack` first)"
        if message.status == "open":
            return f"{kind} is not valid: the answer of {repo} is {consumer.response}"
    return f"{kind} is not valid from {message.status}"


def _explain_bad_content(event: Mapping[str, Any], message: Optional[core.Message]) -> str:
    """Qué pieza o archivo hace que el núcleo ignore un `created` o un `deliver` con `bad_content`, o qué le
    falta a un `close`."""
    data = event["data"]
    if event["event"] == "close" and "reason" not in data:
        return "closing a contract change needs a reason (--reason)"
    if event["event"] in ("reject", "defer") and not str(data.get("reason", "")).strip():
        return f"{event['event']} of a proposal needs a reason (--reason)"
    if event["event"] == "reply" and "objection" in data:
        return f"{data['objection']} is not a consumer of this contract change"
    if event["event"] == "created" and data.get("request_type") == "consulta":
        problem = core._consulta_problem(data)
        if problem is not None:
            return f"a consulta cannot be created: {problem}"
    if event["event"] == "deliver" and "answer" in (data.get("delivery") or {}):
        return ("an answer is only the delivery of a consulta, and it has no files"
                if message is not None and message.request_type == "consulta" else
                "an answer is only the delivery of a consulta")
    if event["event"] == "deliver" and message is not None and message.request_type == "consulta":
        return "a consulta is delivered with an answer (--answer or --answer-file), not with a commit, version or file"
    pieces = data.get("pieces") or ()
    repeated = core._first_repeated(p["key"] for p in pieces)
    if repeated is not None:
        return f"the piece key {repeated!r} is repeated"
    files = data.get("files") or ()
    for item in files:
        if not core._is_relative_path(item["path"]):
            return (f"the file path {item['path']!r} must be relative to the root of the destination, with / and no "
                    f"empty, . or .. segments")
    repeated = core._first_repeated(item["path"] for item in files)
    if repeated is not None:
        return f"the file path {repeated!r} is repeated"
    repeated = core._first_repeated(data.get("repos") or ())
    if repeated is not None:
        return f"the repo {repeated} is repeated in --repos"
    keys = {p["key"] for p in message.pieces} if message is not None else set()
    for item in files:
        if "piece" in item and item["piece"] not in keys:
            return f"the file {item['path']!r} is for the piece {item['piece']!r}, which the request does not have"
    return "the content of the event is not valid"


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
            if ignored.code == core.BAD_CONTENT:
                reason = _explain_bad_content(event, before)
            else:
                reason = _explain(ignored.code, event["event"], before, event["repo"],
                                  event["data"].get("objection")) if before else ignored.text
            raise NotAllowed(f"{event['event']} on {short} is not allowed ({ignored.code}): {reason}", ignored.code)
        if ignored.event not in known:
            raise NotAllowed(f"{event['event']} on {short} is not allowed (clock): it would make the event "
                             f"{ignored.event} stop applying, because that one is dated later than now (clocks out of "
                             f"step?)", "clock")
    return after


def _check_change(snapshot: Snapshot, event: Dict[str, Any], versions: Versions, before: core.Message,
                  short: str) -> core.Result:
    """`_check` de una transición en un Cambio de contrato, que además no puede ir por detrás de lo ya escrito.

    El núcleo ordena por `(at, id)`: una respuesta con un instante no posterior al `updated` del Consumidor que toca (el
    que objetó, si es el Dueño quien contesta) se perdería, o daría por contestado lo que nadie leyó, sin que el núcleo
    ignore nada. También con el mismo instante, que lo decide el ULID. Es `not_allowed` con motivo `clock`
    (`docs/design/h1-nucleo.md`). Con el reloj atrasado se prueba antes el evento como el último del mensaje: si
    tampoco valdría, el motivo es ese y no el reloj. Un `publish` que añade Consumidores tampoco puede ir por detrás
    del `updated` del mensaje.
    """
    if event["at"] > before.updated:
        return _check(snapshot, event, versions, before, short)
    _check(snapshot, dict(event, at=_after(before.updated)), versions, before, short)
    kind, touched = event["event"], None
    if kind in ("ack", "agree", "object"):
        touched = before.consumer(event["repo"])
    elif kind == "reply" and "objection" in event["data"]:
        touched = before.consumer(event["data"]["objection"])
    if kind == "publish" and event["data"].get("consumers"):
        # Los que entran contarían desde un instante anterior a lo ya escrito: `check` daría `not_permitted` a una
        # respuesta legítima del Dueño escrita entre los dos.
        raise NotAllowed(f"publish on {short} is not allowed (clock): the last event of the message is dated "
                         f"{before.updated}, not earlier than now, and the consumers that join now would count from "
                         f"before it (clocks out of step?)", "clock")
    if touched is not None and touched.updated is not None and event["at"] <= touched.updated:
        raise NotAllowed(f"{kind} on {short} is not allowed (clock): the last event on {touched.repo} is dated "
                         f"{touched.updated}, not earlier than now, so this one could be lost (clocks out of step?)",
                         "clock")
    try:
        return _check(snapshot, event, versions, before, short)
    except NotAllowed as exc:
        if exc.reason == "clock":
            raise
        raise NotAllowed(f"{kind} on {short} is not allowed (clock): the last event of the message is dated "
                         f"{before.updated}, not earlier than now, and this one only applies after it (clocks out of "
                         f"step?)", "clock") from exc


def create(acting: str, channel: str, to: str, title: str, body: Optional[str], request_type: Optional[str],
           wait: Optional[str], actor: Dict[str, str], outcome: Dict[str, Any], *,
           versions: Versions = no_versions, now: Clock = ids.now_instant,
           pieces: Optional[Sequence[Mapping[str, Any]]] = None, repos: Optional[Sequence[str]] = None,
           commit: Optional[str] = None, paths: Optional[Sequence[str]] = None,
           deadline: Optional[str] = None) -> Op:
    """`send` (`channel` `request`), `notify` (`notice`) y `propose` (`proposal`, con `repos` y `commit`): el
    `created` de un mensaje nuevo.

    El Origen (`acting`) y el Destino (`to`) tienen que estar dados de alta, y ser distintos; `wait` es `repo@versión`.
    El id del mensaje y el del evento se eligen una vez: un reintento escribe el mismo mensaje.

    El `deadline` de una Consulta va en el `created`; el de otra Petición, en un evento `deadline` aparte del mismo
    commit, para que un `gvsd` anterior, que no admite ahí la fecha, siga viendo la Petición.
    """
    message_id = ids.new_ulid()
    # Mismo instante y, en orden, los dos ids: el núcleo ordena por `(at, id)` y el `deadline` va tras el `created`.
    event_id, deadline_id = sorted((ids.new_ulid(), ids.new_ulid()))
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
        if pieces is not None:
            data["pieces"] = [dict(piece) for piece in pieces]
        if repos is not None:
            data["repos"] = [_registered(repo, snapshot) for repo in repos]
        if commit is not None:
            data["commit"] = commit
        if paths is not None:
            data["paths"] = list(paths)
        if deadline is not None and request_type == "consulta":
            data["deadline"] = deadline
        event = _event(event_id, message_id, "created", now(), origin, actor, data)
        authorize(snapshot, event)
        result = _check(snapshot, event, versions, None, short)
        files = {datarepo.event_path(message_id, event_id, "created"): event}
        if deadline is not None and request_type != "consulta":
            extra = _event(deadline_id, message_id, "deadline", event["at"], origin, actor, {"deadline": deadline})
            authorize(snapshot, extra, data, origin)
            created = dataclasses.replace(snapshot, events=[*snapshot.events, event])
            result = _check(created, extra, versions, result.messages[message_id], short)
            files[datarepo.event_path(message_id, deadline_id, "deadline")] = extra
        outcome.update(message=message_id, short=short, event="created", event_id=event_id, channel=channel,
                       to=destination, status=result.messages[message_id].effective_status)
        what = {"request": "request", "proposal": "proposal"}.get(channel, "notice")
        return Write(files,
                     f"{what} {short} to {destination}: {_subject(title)}")
    return op


def _check_pieces(found: core.Message, short: str, piece_keys: Mapping[str, str], without: Sequence[str]) -> None:
    """Las Piezas de una Entrega con archivos, sin git: claves que la Petición no tiene y Piezas sin archivo."""
    keys = [piece["key"] for piece in found.pieces]
    for key, path in piece_keys.items():
        if key not in keys:
            raise NotAllowed(f"deliver on {short} is not allowed ({core.BAD_CONTENT}): the file {path!r} is for the "
                             f"piece {key!r}, which the request does not have", core.BAD_CONTENT)
    for key in without:
        if key not in keys:
            raise GvsdError("usage", f"--without {key}: the request {short} has no piece with that key")
        if key in piece_keys:
            raise GvsdError("usage", f"--without {key}: the piece {key} also has a file in this delivery")
    missing = [key for key in keys if key not in piece_keys and key not in without]
    if missing:
        raise GvsdError("missing_piece", f"the delivery has no file for the pieces {', '.join(missing)}: give them "
                                         f"with --piece or --candidate, or deliver without them with --without <key>")


def transition(acting: str, message: str, kind: str, actor: Dict[str, str], outcome: Dict[str, Any], *,
               reason: Optional[str] = None, text: Optional[str] = None, wait: Optional[str] = None,
               delivery: Optional[Mapping[str, str]] = None, confirm: Optional[Confirm] = None,
               versions: Versions = no_versions, now: Clock = ids.now_instant,
               piece_keys: Optional[Mapping[str, str]] = None, without: Sequence[str] = (),
               files: Optional[Callable[[], Sequence[Mapping[str, Any]]]] = None,
               objection: Optional[str] = None, version: Optional[str] = None,
               deadline: Optional[str] = None) -> Op:
    """`ack`, `accept`, `reject`, `defer`, `apply`, `agree`, `object`, `close`, `withdraw`, `reply`, `wait` o `deadline`
    sobre un mensaje (id entero, corto o sufijo).

    `apply` (Propuesta al flujo) lleva `version`, la del flujo en que se aplicó; `reject` y `defer`, `reason`.

    El Repo que actúa tiene que estar dado de alta. No hay tabla de transiciones aquí: el evento se aplica con el
    núcleo sobre el estado del intento y, si lo ignora, `NotAllowed` con su motivo y nada escrito.

    Con `objection` (un Repo), el `reply` contesta su Objeción en un Cambio de contrato; en otro Canal, `usage`.

    `deliver` lleva `delivery` (`{"commit"|"version"|"file": ...}`). Si hay `confirm(repo, snapshot)`, se llama solo
    cuando el núcleo ya aceptó la transición (así una Entrega que no vale no toca git) y devuelve la Entrega que se
    escribe, ya comprobada; con `commit`, el valor de `delivery` es solo provisional.

    Con `files` (los archivos de la Entrega, ya leídos del commit que `confirm` comprueba), `piece_keys` (clave de
    cada Pieza con archivos, con la ruta con que se dio) y `without` (Piezas que se entregan sin archivo): tras el
    núcleo, y antes de git, se comprueban las Piezas (`not_allowed`, `usage`, `missing_piece`); al final, el núcleo
    valida el evento con sus archivos antes de escribir.
    """
    event_id = ids.new_ulid()
    objected: List[Optional[str]] = []  # el `updated` del que objetó en la primera lectura (un intento no lo cambia)

    def op(snapshot: Snapshot) -> Write:
        repo = _registered(acting, snapshot)
        found = context.resolve_message(message, core.compute(snapshot.events, versions(snapshot)))
        short = ids.short_id(found.channel, found.id)
        data: Dict[str, Any] = {}
        if kind == "reply":
            data["text"] = text
            if objection is not None:
                if found.channel != "change":
                    raise GvsdError("usage", f"--objection answers a consumer of a contract change, and {short} is a "
                                             f"{found.channel}")
                data["objection"] = context.resolve_repo(objection, snapshot.repos)
                touched = found.consumer(data["objection"])
                seen = touched.updated if touched is not None else None
                if not objected:
                    objected.append(seen)
                elif objected[0] != seen:
                    raise NotAllowed(f"reply on {short} is not allowed (clock): {data['objection']} objected again "
                                     f"after the objection this reply was read against: read it with `gvsd show "
                                     f"{short}` and answer again", "clock")
        elif kind == "wait":
            data["wait"] = _wait(wait or "", snapshot)
        elif kind == "deadline":
            data["deadline"] = deadline
        elif kind == "deliver":
            data["delivery"] = dict(delivery or {})
        elif kind == "apply":
            data["version"] = version
        elif reason is not None:
            data["reason"] = reason
        event = _event(event_id, found.id, kind, now(), repo, actor, data)
        authorize(snapshot, event, team.message_data(found), found.origin)
        check = _check_change if found.channel == "change" else _check
        result = check(snapshot, event, versions, found, short)
        if kind in ("deadline", "wait") and getattr(result.messages[found.id], kind) != data[kind]:
            raise NotAllowed(f"{kind} on {short} is not allowed (clock): another {kind} is already written, dated later "
                             f"than now, and it would override this one (clocks out of step?)", "clock")
        if kind == "deliver" and files is not None:
            _check_pieces(found, short, piece_keys or {}, without)
        if kind == "deliver" and confirm is not None:
            data["delivery"] = dict(confirm(repo, snapshot))
        if kind == "deliver" and files is not None:
            data["files"] = [dict(item) for item in files()]
            result = _check(snapshot, event, versions, found, short)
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
        authorize(snapshot, event)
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
        at = now()
        snapshot, before = compute_visible(snapshot, actor.get("email"), at, published)  # solo se acusa lo que se ve
        document = inbox.build_inbox(before, repo, at, idle_days=snapshot.idle_days)
        events = []
        pending = []
        if any(item["action"] == "ack" for item in document["items"]):
            _registered(repo, snapshot)  # antes de autorizar: el orden de errores no cambia
        for item in document["items"]:
            if item["action"] != "ack":
                continue
            event = _event(chosen.get(item["id"]) or ids.new_ulid(), item["id"], "ack", at, repo, actor, {})
            found = before.messages[item["id"]]
            try:
                authorize(snapshot, event, team.message_data(found), found.origin)
            except Refused as refused:
                if refused.code != team.NOT_PERMITTED:
                    raise
                continue  # lo ve (p. ej. por `sends`) pero no puede acusarlo: se salta
            chosen[item["id"]] = event["id"]
            pending.append(item)
            events.append(event)
        if not pending:
            raise Unchanged(f"nothing to acknowledge in the inbox of {repo}", document)
        after = core.compute([*snapshot.events, *events], before.published)
        known = {ignored.event for ignored in before.ignored}
        new = {event["id"] for event in events}
        for ignored in after.ignored:
            if ignored.event in new or ignored.event not in known:
                shown = ignored.event if ignored.event not in new else "the ack"
                raise NotAllowed(f"ack is not allowed ({ignored.code}): it would not apply or would invalidate "
                                 f"{shown}: {ignored.text}", ignored.code)
        shorts = [item["short"] for item in pending]
        outcome.update(acked=[{"message": item["id"], "short": item["short"]} for item in pending],
                       inbox=inbox.build_inbox(after, repo, at, idle_days=snapshot.idle_days))
        subject = ", ".join(shorts) if len(shorts) <= 4 else f"{len(shorts)} messages"
        return Write({datarepo.event_path(event["message"], event["id"], "ack"): event for event in events},
                     f"ack {subject}")
    return op
