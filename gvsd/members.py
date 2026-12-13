"""Los Miembros y sus Permisos vigentes en un instante (`docs/design/v0.4.md`, ADR 0006). Puro: sin git ni disco.

Cada archivo `members/<correo>.json` (`gvsd.member/1`) lleva su historial: una entrada por cambio, con el instante
y quien lo hizo. Se reproducen todas por orden de `(at, correo, posición)`: la primera la da quien se hace admin a
sí mismo (el de `gvsd init`) y las demás solo valen si `by` era admin justo antes; las que no, se ignoran y `check`
las informa (`not_admin`). Los permisos de un correo en un instante son los de su última entrada válida con
`at` menor o igual.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

NOT_ADMIN = "not_admin"
NOT_PERMITTED = "not_permitted"
NO_EMAIL = "no_email"

_AT = "__at__"

# El único patrón de correo: lo usan `valid`, `cli._git_email` y los esquemas gvsd.event/1 y gvsd.member/1 (un test
# comprueba que coinciden). Sin espacios, sin `/ \\ : * ? " < > |` (el correo da nombre a un archivo de Windows) y en
# minúsculas (el correo se normaliza).
EMAIL_PATTERN = r'^[^@\s/\\:*?"<>|A-Z]+@[^@\s/\\:*?"<>|A-Z]+$'
EMAIL_MAX = 200
_EMAIL = re.compile(EMAIL_PATTERN)
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", re.IGNORECASE)
_MAX_NAME = 255


def normalize(email: str) -> str:
    return email.strip().lower()


def valid(email: str) -> bool:
    return isinstance(email, str) and len(email) <= EMAIL_MAX and _EMAIL.fullmatch(email) is not None


def _raw_path(email: str) -> str:
    return f"members/{normalize(email).replace('@', _AT)}.json"


def path(email: str) -> str:
    """`members/<correo con @ como __at__>.json`, en minúsculas; `ValueError` si no es un correo o si su nombre de
    archivo no vale en Windows (como `datarepo.repo_path`)."""
    email = normalize(email)
    if not valid(email):
        raise ValueError(f"not a valid email: {email!r}")
    file_name = _raw_path(email)[len("members/"):]
    if _DEVICE.fullmatch(file_name) or len(file_name) > _MAX_NAME:
        raise ValueError(f"the email {email!r} gives a file name that Windows cannot use: {file_name!r}")
    return f"members/{file_name}"


def matches(pattern: str, repo: str) -> bool:
    """`owner/nombre` es ese Repo; `owner/*` vale para todos los de ese dueño."""
    if pattern.endswith("/*"):
        return repo.split("/", 1)[0] == pattern[:-2]
    return pattern == repo


@dataclass(frozen=True)
class Permissions:
    admin: bool = False
    receives: Tuple[str, ...] = ()
    sends: Tuple[Tuple[str, str], ...] = ()

    def can_receive(self, repo: str) -> bool:
        return any(matches(p, repo) for p in self.receives)

    def can_send(self, origin: str, destination: str) -> bool:
        return any(matches(a, origin) and matches(b, destination) for a, b in self.sends)

    def can_send_from(self, origin: str) -> bool:
        return any(matches(a, origin) for a, _ in self.sends)


def _permissions(entry: Mapping[str, Any]) -> Optional[Permissions]:
    """Lo que da una entrada; `None` si es una baja."""
    if entry.get("removed"):
        return None
    return Permissions(bool(entry["admin"]), tuple(entry["receives"]),
                       tuple((s["from"], s["to"]) for s in entry["sends"]))


@dataclass(frozen=True)
class Problem:
    code: str
    message: str
    event: Optional[str] = None
    path: Optional[str] = None


@dataclass
class Timeline:
    """Las entradas válidas de cada correo, por instante, y las que se ignoraron."""

    entries: Dict[str, List[Tuple[str, Optional[Permissions]]]] = field(default_factory=dict)
    ignored: List[Problem] = field(default_factory=list)
    since: Optional[str] = None  # el instante de la primera entrada válida: antes, no hay permisos

    @property
    def active(self) -> bool:
        return self.since is not None

    def at(self, email: str, instant: str) -> Optional[Permissions]:
        """Los permisos de `email` en `instant`; `None` si no era Miembro (o estaba dado de baja)."""
        found = None
        for at, perms in self.entries.get(normalize(email), ()):
            if at > instant:
                break
            found = perms
        return found


def replay(documents: Iterable[Any]) -> Timeline:
    """Reproduce los historiales de los Miembros (documentos `gvsd.member/1` ya validados)."""
    flat = []
    for doc in documents:
        for position, entry in enumerate(doc["history"]):
            flat.append((entry["at"], doc["email"], position, entry))
    flat.sort(key=lambda item: item[:3])
    timeline = Timeline()
    for at, email, _, entry in flat:
        who = normalize(email)
        by = normalize(entry["by"])
        perms = _permissions(entry)
        if timeline.active:
            author = timeline.at(by, at)
            valid = author is not None and author.admin
            why = f"{entry['by']} no era admin el {at}"
        else:
            valid = by == who and perms is not None and perms.admin
            why = "el primer Miembro tiene que ser admin y darse de alta a sí mismo"
        if not valid:
            timeline.ignored.append(Problem(NOT_ADMIN, f"cambio de {email} ignorado: {why}", path=_raw_path(email)))
            continue
        timeline.entries.setdefault(who, []).append((at, perms))
        timeline.since = timeline.since or at
    return timeline


def audit(documents: Iterable[Any], events: Iterable[Any]) -> List[Problem]:
    """Lo que no cumple los permisos: cambios sin admin y eventos fuera de lo que su correo podía en su instante.

    Sin Miembros (los Repos de datos de la v0.1 a la v0.3) no hay nada que comprobar; tampoco los eventos
    anteriores a la primera entrada válida.
    """
    timeline = replay(documents)
    problems = list(timeline.ignored)
    if not timeline.active:
        return problems
    ordered = sorted((e for e in events if _usable(e)), key=lambda e: (e["at"], e["id"]))
    created = {e["message"]: e["data"] for e in ordered if e["event"] == "created"}
    origins = {e["message"]: e["repo"] for e in ordered if e["event"] == "created"}
    for event in ordered:
        if event["at"] < timeline.since:
            continue
        email = event["actor"].get("email")
        if not email:
            problems.append(Problem(NO_EMAIL, "el evento no dice qué correo lo escribió y los permisos están activos",
                                    event=event["id"]))
            continue
        perms = timeline.at(email, event["at"])
        if perms is None:
            problems.append(Problem(NOT_PERMITTED, f"{email} no era Miembro el {event['at']}", event=event["id"]))
            continue
        reason = denied(perms, event, created.get(event["message"]), origins.get(event["message"]))
        if reason:
            problems.append(Problem(NOT_PERMITTED, f"{email}: {reason}", event=event["id"]))
    return problems


def can_see(perms: Permissions, channel: str, origin: str, to: Optional[str],
            subscribers: Iterable[str] = ()) -> bool:
    """Si `perms` deja ver un mensaje (lectura filtrada de la CLI, `docs/design/h3-cli.md`, «Permisos»).

    Peticiones y Avisos: el que recibe en su Destino, o el que puede enviar del Origen a ese Destino. Anuncios: el
    que puede enviar desde el Repo origen o recibir en alguno de los Repos suscritos a él (`subscribers`).
    """
    if channel == "announcement":
        return perms.can_send_from(origin) or any(perms.can_receive(repo) for repo in subscribers)
    return bool(to) and (perms.can_receive(to) or perms.can_send(origin, to))


def _usable(event: Any) -> bool:
    return isinstance(event, dict) and all(isinstance(event.get(k), str) for k in ("id", "at", "message", "event", "repo")) \
        and isinstance(event.get("actor"), dict) and isinstance(event.get("data"), dict)


def denied(perms: Permissions, event: Mapping[str, Any], data: Optional[Mapping[str, Any]],
            origin: Optional[str]) -> Optional[str]:
    """Por qué `perms` no permite el evento; `None` si lo permite o no se puede saber (no hay `created`)."""
    repo = event["repo"]
    if event["event"] == "created":
        data, origin = event["data"], repo
    if data is None or origin is None:
        return None
    if data.get("channel") == "announcement":
        return None if perms.can_send_from(repo) else f"no puede enviar desde {repo}"
    destination = data.get("to")
    if not isinstance(destination, str):
        return None
    if repo == origin:
        return None if perms.can_send(repo, destination) else f"no puede enviar de {repo} a {destination}"
    return None if perms.can_receive(repo) else f"no puede recibir en {repo}"
