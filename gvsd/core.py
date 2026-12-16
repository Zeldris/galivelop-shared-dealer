"""El núcleo puro: del conjunto de eventos de los mensajes, el estado de cada uno (`docs/design/h1-nucleo.md`).

No toca git ni el disco: recibe diccionarios ya leídos y devuelve el estado y la lista de eventos ignorados.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from gvsd import schemas

# Motivos por los que un evento no se aplica.
INVALID = "invalid"
NO_CREATED = "no_created"
REPEATED_CREATED = "repeated_created"
CHANNEL_NOT_ALLOWED = "channel_not_allowed"
AFTER_FINAL = "after_final"
WRONG_REPO = "wrong_repo"
NOT_PERSON = "not_person"
WAITING = "waiting"
INVALID_TRANSITION = "invalid_transition"
DUPLICATE_ID = "duplicate_id"
BAD_CONTENT = "bad_content"  # lo que el esquema no puede decir: clave o ruta repetida, `piece` que la Petición no tiene

_VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")

PUBLISHED = "published"  # estado de un Anuncio: no tiene estados por Destino
FINAL_REQUEST = frozenset({"closed", "rejected", "withdrawn"})
FINAL_NOTICE = frozenset({"seen", "withdrawn"})

_CHANNEL_EVENTS = {
    "request": frozenset({"ack", "accept", "reject", "deliver", "return", "close", "withdraw", "reply", "wait"}),
    "notice": frozenset({"ack", "withdraw"}),
    "announcement": frozenset(),
}
# evento: (estados de origen o None si cualquiera no final, estado destino o None si no cambia, papel, solo persona)
_REQUEST_TABLE = {
    "ack": (frozenset({"open"}), "seen", "destination", False),
    "accept": (frozenset({"seen"}), "accepted", "destination", True),
    "reject": (frozenset({"seen"}), "rejected", "destination", True),
    "deliver": (frozenset({"accepted"}), "delivered", "destination", False),
    "return": (frozenset({"delivered"}), "accepted", "origin", False),
    "close": (frozenset({"delivered"}), "closed", "origin", False),
    "withdraw": (None, "withdrawn", "origin", False),
    "wait": (frozenset({"open"}), None, "origin", False),
}
_NOTICE_TABLE = {
    "ack": (frozenset({"open"}), "seen", "destination", False),
    "withdraw": (frozenset({"open"}), "withdrawn", "origin", False),
}


def parse_instant(text: Any) -> Optional[datetime]:
    """El instante `AAAA-MM-DDTHH:MM:SS.mmmZ` como fecha, o `None` si no existe (mes 13, hora 99...)."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ")
    except ValueError:
        return None


def normalize_published(version: Any) -> Optional[str]:
    """Una versión publicada (de una etiqueta del remoto): sin `v` inicial; `None` si no son números ASCII con puntos."""
    if not isinstance(version, str):
        return None
    if version.startswith("v"):
        version = version[1:]
    return version if _VERSION.fullmatch(version) else None


def _clean_versions(versions: Any) -> Dict[str, List[str]]:
    """`versions` de quien llama, sin lo que no sea `repo -> versiones`; un `str` suelto cuenta como una versión."""
    clean: Dict[str, List[str]] = {}
    if not isinstance(versions, Mapping):
        return clean
    for repo, vs in versions.items():
        if not isinstance(repo, str):
            continue
        if isinstance(vs, str):
            vs = [vs]
        elif not isinstance(vs, Iterable):
            continue
        found = [v for v in map(normalize_published, vs) if v is not None]
        clean.setdefault(repo.lower(), []).extend(found)
    return clean


def version_key(version: str) -> Tuple[int, ...]:
    """Las partes numéricas de una versión sin los ceros finales: `0.4` == `0.4.0` < `0.4.1` < `0.10`."""
    parts = [int(p) for p in version.split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def version_at_least(version: str, wanted: str) -> bool:
    return version_key(version) >= version_key(wanted)


@dataclass(frozen=True)
class Reply:
    repo: str
    actor: str
    at: str
    text: str


@dataclass(frozen=True)
class Return:
    """Una Devolución: el Origen devolvió la Entrega con un motivo."""
    repo: str
    actor: str
    at: str
    reason: str


@dataclass
class Message:
    id: str
    channel: str
    request_type: Optional[str]
    origin: str
    to: Optional[str]
    title: str
    status: Optional[str]  # Anuncio: `published`
    created: str
    updated: str
    wait: Optional[Dict[str, str]] = None
    delivery: Optional[Dict[str, str]] = None
    version: Optional[str] = None  # solo Anuncio
    waiting: bool = False  # calculado al final: hay una Espera sin cumplir
    replies: List[Reply] = field(default_factory=list)
    last_by: Optional[str] = None  # el Repo del último evento aplicado (`created`, respuesta o transición)
    pieces: List[Dict[str, Any]] = field(default_factory=list)  # las Piezas de la Petición `activo`
    files: List[Dict[str, Any]] = field(default_factory=list)  # los archivos de la Entrega vigente
    returns: List[Return] = field(default_factory=list)

    @property
    def effective_status(self) -> Optional[str]:
        """El estado que se muestra: `waiting` en lugar de `open` mientras la Espera no se cumple."""
        return "waiting" if self.waiting and self.status == "open" else self.status

    @property
    def is_final(self) -> bool:
        final = FINAL_REQUEST if self.channel == "request" else FINAL_NOTICE
        return self.status in final


@dataclass(frozen=True)
class Ignored:
    event: Optional[str]
    message: Optional[str]
    code: str
    text: str


@dataclass
class Result:
    messages: Dict[str, Message] = field(default_factory=dict)
    ignored: List[Ignored] = field(default_factory=list)
    published: Dict[str, List[str]] = field(default_factory=dict)


def _is_met(wait: Optional[Mapping[str, str]], published: Mapping[str, Iterable[str]]) -> bool:
    if not wait:
        return True
    return any(version_at_least(v, wait["version"]) for v in published.get(wait["repo"], ()))


def compute(events: Iterable[Any], versions: Optional[Mapping[str, Iterable[str]]] = None) -> Result:
    """El estado de cada mensaje a partir de sus eventos, aplicados por `(at, id)` sea cual sea el orden de entrada."""
    result = Result()
    published = _clean_versions(versions)
    seen_ids = set()
    valid: List[Dict[str, Any]] = []
    for ev in events:
        ident = ev.get("id") if isinstance(ev, dict) else None
        msg = ev.get("message") if isinstance(ev, dict) else None
        problems = schemas.validate(ev)
        if not problems and ev.get("kind") != "gvsd.event/1":
            problems = ["/kind: not a gvsd.event/1 document"]
        if not problems and parse_instant(ev["at"]) is None:
            problems = [f"/at: {ev['at']!r} is not a real date"]
        if problems:
            result.ignored.append(Ignored(ident if isinstance(ident, str) else None,
                                          msg if isinstance(msg, str) else None, INVALID,
                                          "evento inválido: " + "; ".join(problems)))
        elif ev["id"] in seen_ids:
            result.ignored.append(Ignored(ev["id"], ev["message"], DUPLICATE_ID, "ya se leyó otro evento con el mismo id"))
        else:
            seen_ids.add(ev["id"])
            valid.append(ev)
    valid.sort(key=lambda e: (e["at"], e["id"]))
    for ev in valid:
        reason = _apply(ev, result, published)
        if reason:
            result.ignored.append(Ignored(ev["id"], ev["message"], reason[0], reason[1]))
    result.published = published
    for m in result.messages.values():
        m.waiting = m.channel == "request" and m.status == "open" and not _is_met(m.wait, published)
    return result


def _apply(ev: Dict[str, Any], result: Result, published: Dict[str, List[str]]) -> Optional[Tuple[str, str]]:
    """Aplica un evento válido; devuelve `(motivo, texto)` si se ignora, `None` si se aplicó."""
    kind, data, repo = ev["event"], ev["data"], ev["repo"]
    msg = result.messages.get(ev["message"])
    if kind == "created":
        if msg is not None:
            return REPEATED_CREATED, "el mensaje ya tiene un `created`"
        channel = data["channel"]
        pieces = [dict(p) for p in data.get("pieces", ())]
        repeated = _first_repeated(p["key"] for p in pieces)
        if repeated is not None:
            return BAD_CONTENT, f"la clave de Pieza {repeated!r} está repetida"
        msg = Message(
            id=ev["message"], channel=channel, request_type=data.get("request_type"), origin=repo,
            to=data.get("to"), title=data["title"], status=PUBLISHED if channel == "announcement" else "open",
            created=ev["at"], updated=ev["at"], wait=data.get("wait"), version=data.get("version"), last_by=repo,
            pieces=pieces)
        result.messages[msg.id] = msg
        if channel == "announcement":
            announced = normalize_published(data["version"])
            if announced is not None:
                published.setdefault(repo, []).append(announced)
        return None
    if msg is None:
        return NO_CREATED, "el mensaje no tiene un `created` previo"
    if kind not in _CHANNEL_EVENTS[msg.channel]:
        return CHANNEL_NOT_ALLOWED, f"`{kind}` no existe en el canal {msg.channel}"
    if msg.is_final:
        return AFTER_FINAL, f"el mensaje ya está en un estado final ({msg.status})"
    if kind == "reply":
        if repo not in (msg.origin, msg.to):
            return WRONG_REPO, "solo el Origen o el Destino responden en el Hilo"
        msg.replies.append(Reply(repo, ev["actor"]["kind"], ev["at"], data["text"]))
        msg.updated, msg.last_by = ev["at"], repo
        return None
    table = _REQUEST_TABLE if msg.channel == "request" else _NOTICE_TABLE
    sources, target, role, person_only = table[kind]
    expected = msg.origin if role == "origin" else msg.to
    if repo != expected:
        return WRONG_REPO, f"`{kind}` es del {'Origen' if role == 'origin' else 'Destino'} ({expected}), no de {repo}"
    if person_only and ev["actor"]["kind"] != "person":
        return NOT_PERSON, f"`{kind}` solo lo da una persona, no un agente"
    if kind == "ack" and msg.channel == "request" and msg.status == "open" and not _is_met(msg.wait, published):
        return WAITING, "la Petición espera una versión: el Destino aún no puede dar Acuse"
    if sources is not None and msg.status not in sources:
        return INVALID_TRANSITION, f"`{kind}` no es válido desde {msg.status}"
    files = [dict(f) for f in data.get("files", ())] if kind == "deliver" else []
    if kind == "deliver":
        for f in files:
            if not _is_relative_path(f["path"]):
                return BAD_CONTENT, f"la ruta {f['path']!r} no es relativa a la raíz del Destino"
        repeated = _first_repeated(f["path"] for f in files)
        if repeated is not None:
            return BAD_CONTENT, f"la ruta {repeated!r} está repetida entre los archivos"
        keys = {p["key"] for p in msg.pieces}
        for f in files:
            if "piece" in f and f["piece"] not in keys:
                return BAD_CONTENT, f"el archivo {f['path']!r} es de la Pieza {f['piece']!r}, que la Petición no tiene"
    if kind == "wait":
        msg.wait = dict(data["wait"])
    elif kind == "deliver":
        msg.delivery = dict(data["delivery"])
        msg.files = files
    elif kind == "return":
        msg.returns.append(Return(repo, ev["actor"]["kind"], ev["at"], data["reason"]))
        msg.delivery, msg.files = None, []
    if target is not None:
        msg.status = target
    msg.updated, msg.last_by = ev["at"], repo
    return None


def _is_relative_path(path: str) -> bool:
    """Ruta de archivo de una Entrega: relativa, con `/`, sin segmentos vacíos, `.` ni `..`, sin unidad de Windows."""
    if not path or path.startswith("/") or "\\" in path:
        return False
    if len(path) >= 2 and path[1] == ":" and path[0].isalpha():
        return False
    return all(seg not in ("", ".", "..") for seg in path.split("/"))


def _first_repeated(values: Iterable[str]) -> Optional[str]:
    seen = set()
    for value in values:
        if value in seen:
            return value
        seen.add(value)
    return None
