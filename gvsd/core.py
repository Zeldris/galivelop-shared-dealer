"""El núcleo puro: del conjunto de eventos de los mensajes, el estado de cada uno (`docs/design/h1-nucleo.md`).

No toca git ni el disco: recibe diccionarios ya leídos y devuelve el estado y la lista de eventos ignorados.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from gart.kind_id import KindId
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
BAD_CONTENT = "bad_content"  # lo que el esquema no puede decir: clave, ruta o Consumidor repetido, `next` que no vale...

_VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")

PUBLISHED = "published"  # estado de un Anuncio (no tiene estados por Destino) y de un Cambio de contrato publicado
FINAL_REQUEST = frozenset({"closed", "rejected", "withdrawn"})
FINAL_NOTICE = frozenset({"seen", "withdrawn"})
FINAL_CHANGE = frozenset({"closed", "withdrawn"})
FINAL_PROPOSAL = frozenset({"rejected", "applied", "withdrawn"})

# Espera: los estados de la Petición que pueden esperar, los que cumplen la de mensaje (por Canal del esperado) y los que
# la hacen caer.
_WAITABLE = frozenset({"open", "seen", "accepted"})
_BLOCKED_KINDS = frozenset({"ack", "accept", "deliver"})
_MET = {"request": frozenset({"delivered", "closed"}), "notice": frozenset({"seen"}),
        "change": frozenset({PUBLISHED, "closed"}), "proposal": frozenset({"applied"})}
_FALLEN = frozenset({"rejected", "withdrawn"})

# Respuesta de un Consumidor a un Cambio de contrato.
PENDING, SEEN, AGREED, OBJECTED = "pending", "seen", "agreed", "objected"

_CHANNEL_EVENTS = {
    "request": frozenset({"ack", "accept", "reject", "deliver", "return", "close", "withdraw", "reply", "wait",
                          "deadline"}),
    "notice": frozenset({"ack", "withdraw"}),
    "announcement": frozenset(),
    "change": frozenset({"ack", "agree", "object", "reply", "publish", "adapt", "close", "withdraw"}),
    "proposal": frozenset({"ack", "accept", "reject", "defer", "apply", "withdraw", "reply"}),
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
    "wait": (_WAITABLE, None, "party", False),
    "deadline": (None, None, "origin", False),
}
_DECIDABLE = frozenset({"seen", "deferred"})
_PROPOSAL_TABLE = {
    "ack": (frozenset({"open"}), "seen", "destination", False),
    "accept": (_DECIDABLE, "accepted", "destination", True),
    "reject": (_DECIDABLE, "rejected", "destination", True),
    "defer": (frozenset({"seen"}), "deferred", "destination", True),
    "apply": (frozenset({"accepted"}), "applied", "destination", False),
    "withdraw": (None, "withdrawn", "origin", False),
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
    objection: Optional[str] = None  # solo en un Cambio de contrato: el Consumidor cuya Objeción contesta el Dueño


@dataclass(frozen=True)
class Return:
    """Una Devolución: el Origen devolvió la Entrega con un motivo."""
    repo: str
    actor: str
    at: str
    reason: str


@dataclass
class Consumer:
    """Un Consumidor de un Cambio de contrato: su respuesta y, aparte, su adaptación."""
    repo: str
    response: str = PENDING
    reason: Optional[str] = None  # el de su Conformidad u Objeción
    answered: bool = False  # el Dueño contestó la Objeción vigente
    adapted: Optional[Dict[str, Any]] = None  # `commit`, `version` o `dropped: True`, y `at`
    updated: Optional[str] = None  # `at` del último evento aplicado que lo tocó: suyo, o la respuesta a su Objeción
    stamp: Optional[Tuple[str, str]] = None  # `(at, Repo)` del último evento que le concierne: del Dueño o suyo

    @property
    def open_objection(self) -> bool:
        return self.response == OBJECTED and not self.answered


@dataclass(frozen=True)
class Publication:
    """La publicación de un Cambio de contrato, con las respuestas con que se hizo."""
    target: Dict[str, str]  # {"commit"|"version": ...}
    at: str
    without: Tuple[str, ...] = ()  # los que no habían contestado
    despite: Tuple[str, ...] = ()  # los que mantenían su Objeción
    reason: Optional[str] = None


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
    # Calculados al final, de `wait`: si la Petición está en espera, si la Espera se cumple y, si cayó, el estado en que
    # quedó el mensaje esperado (`rejected` o `withdrawn`).
    waiting: bool = False
    wait_met: bool = False
    wait_fell: Optional[str] = None
    # Calculado al final, en una Petición `open`, `seen` o `accepted`: `(at, Repo)` del evento que cumplió la Espera o la
    # hizo caer (en la de versión, el primer Anuncio que la cumple; `None` si solo la cumplen etiquetas).
    unblocked: Optional[Tuple[str, str]] = None
    # Todas las Esperas de versión que ha tenido, también las cambiadas o quitadas: un Acuse dado cuando una de ellas se
    # cumplía solo por etiquetas se vuelve a calcular cada vez, y sin esas etiquetas dejaría de valer.
    version_waits: List[Dict[str, str]] = field(default_factory=list)
    # El `at` del último Acuse, aceptación o Entrega con la Espera vigente: entonces ya no frenaba.
    passed: Optional[str] = None
    # El `at` del último evento aplicado que no es un Acuse (de una Petición, Propuesta, Aviso o Anuncio).
    moved: Optional[str] = None
    # `(at, Repo)` del evento que llevó este mensaje a cumplir o hacer caer las Esperas que apuntan a él.
    settled: Optional[Tuple[str, str]] = None
    replies: List[Reply] = field(default_factory=list)
    last_by: Optional[str] = None  # el Repo del último evento aplicado (`created`, respuesta o transición)
    pieces: List[Dict[str, Any]] = field(default_factory=list)  # las Piezas de la Petición `activo`
    files: List[Dict[str, Any]] = field(default_factory=list)  # los archivos de la Entrega vigente
    returns: List[Return] = field(default_factory=list)
    # Solo Cambio de contrato: `origin` es el Dueño y `to` es None.
    contract: Optional[Dict[str, Any]] = None
    draft: Optional[Dict[str, str]] = None
    publication: Optional[Publication] = None
    consumers: List[Consumer] = field(default_factory=list)
    # Solo Propuesta al flujo: los Repos afectados, el commit, el motivo de la última decisión (`reject` o `defer`) y la
    # versión del flujo en que se aplicó.
    repos: List[str] = field(default_factory=list)
    commit: Optional[str] = None
    reason: Optional[str] = None
    applied_version: Optional[str] = None
    # Solo Consulta (Petición de tipo `consulta`): las rutas del Destino que la acotan (y `commit`).
    paths: List[str] = field(default_factory=list)
    # Solo Petición: el Plazo (`AAAA-MM-DD`), del `created` o del último `deadline`.
    deadline: Optional[str] = None

    def concern(self, repo: str, role: str) -> Tuple[str, Optional[str]]:
        """`(updated, last_by)` del item de `repo`: con rol `origin` (o fuera de un Cambio de contrato), todo el mensaje;
        con rol `destination` en un Cambio de contrato, el último evento que le concierne (el del Dueño o el suyo). En una
        Petición, lo más tarde entre su último evento y el que cumplió la Espera o la hizo caer."""
        if self.unblocked is not None and self.unblocked[0] > self.updated:
            return self.unblocked
        consumer = self.consumer(repo)
        if self.channel != "change" or role != "destination" or consumer is None or consumer.stamp is None:
            return self.updated, self.last_by
        return consumer.stamp

    def consumer(self, repo: str) -> Optional[Consumer]:
        return next((c for c in self.consumers if c.repo == repo), None)

    @property
    def effective_status(self) -> Optional[str]:
        """El estado que se muestra: `waiting` en lugar de `open`, `seen` o `accepted` mientras dura la Espera."""
        return "waiting" if self.waiting else self.status

    @property
    def is_final(self) -> bool:
        final = {"request": FINAL_REQUEST, "change": FINAL_CHANGE, "proposal": FINAL_PROPOSAL}.get(self.channel, FINAL_NOTICE)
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


# (canal, papel, estado) -> action
_ACTIONS = {
    ("request", "destination", "open"): "ack",
    ("request", "destination", "seen"): "decide",
    ("request", "destination", "accepted"): "deliver",
    ("request", "origin", "delivered"): "close",
    ("notice", "destination", "open"): "ack",
    ("proposal", "destination", "open"): "ack",
    ("proposal", "destination", "seen"): "decide",
    ("proposal", "destination", "deferred"): "decide",
    ("proposal", "destination", "accepted"): "apply",
}


def asks(message: Message, repo: str) -> Optional[Tuple[str, str]]:
    """`(papel, action)` de `repo` en el mensaje, o `None` si no le pide nada: la tabla del Buzón y del Retraso."""
    if message.channel == "change":
        return _change_entry(message, repo)
    if message.channel == "request" and message.waiting:
        return None
    for role, who in (("destination", message.to), ("origin", message.origin)):
        if who == repo:
            action = _ACTIONS.get((message.channel, role, message.status))
            if action is not None:
                return role, action
    return None


def _change_entry(message: Message, repo: str) -> Optional[Tuple[str, str]]:
    """Lo mismo en un Cambio de contrato: el Consumidor es `destination` y el Dueño, `origin`."""
    if message.is_final:
        return None
    is_open, breaking = message.status == "open", message.contract["breaking"]
    consumer = message.consumer(repo)
    if consumer is not None:
        if not is_open and consumer.adapted is None:
            return "destination", "adapt"
        if is_open and breaking and consumer.response in (PENDING, SEEN):
            return "destination", "ack" if consumer.response == PENDING else "decide"
    if repo == message.origin:
        if any(c.open_objection for c in message.consumers):
            return "origin", "answer"
        if is_open and not (breaking and any(c.response in (PENDING, SEEN) for c in message.consumers)):
            return "origin", "publish"
    return None


def _is_met(wait: Optional[Mapping[str, str]], published: Mapping[str, Iterable[str]]) -> bool:
    if not wait:
        return True
    return any(version_at_least(v, wait["version"]) for v in published.get(wait["repo"], ()))


def _outcome(message: Optional[Message]) -> Optional[str]:
    """Lo que `message` hace con las Esperas que apuntan a él: `met`, `fell` o nada (`None`)."""
    if message is None:
        return None
    if message.status in _FALLEN:
        return "fell"
    return "met" if message.status in _MET.get(message.channel, ()) else None


def _wait_state(wait: Optional[Mapping[str, str]], messages: Mapping[str, Message],
                published: Mapping[str, Iterable[str]]) -> Tuple[bool, Optional[str]]:
    """`(cumplida, estado con que cayó)` de una Espera; sin Espera, `(False, None)`."""
    if not wait:
        return False, None
    if "message" not in wait:
        return _is_met(wait, published), None
    target = messages[wait["message"]]  # `wait` solo se aplica si existe
    outcome = _outcome(target)
    return outcome == "met", target.status if outcome == "fell" else None


def _closes_cycle(message: Message, target: Message, messages: Mapping[str, Message]) -> bool:
    """Si esperar a `target` haría que `message` se esperase a sí mismo. Sigue las Esperas de mensaje, cumplidas o no, y
    se para en un mensaje final (ya no cambiará): así nunca hay un ciclo entre los demás y el recorrido acaba."""
    current: Optional[Message] = target
    while current is not None:
        if current is message:
            return True
        if current.is_final or not current.wait or "message" not in current.wait:
            break
        current = messages.get(current.wait["message"])
    return False


def _wait_problem(message: Message, wait: Optional[Mapping[str, str]],
                  messages: Mapping[str, Message]) -> Optional[str]:
    """Por qué no vale la Espera de un evento `wait` (`None` la quita), o `None` si vale."""
    if wait is None:
        return None if message.wait else "no hay ninguna Espera que quitar"
    if "message" not in wait:
        return None
    target = messages.get(wait["message"])
    if target is None:
        return f"el mensaje que se espera ({wait['message']}) no existe"
    if target.channel == "announcement":
        return "un Anuncio no se puede esperar: no tiene un estado que cumpla la Espera"
    if target.status in _FALLEN:
        return f"el mensaje que se espera ya está en {target.status}"
    if _closes_cycle(message, target, messages):
        return "la Espera cierra un ciclo: la Petición acabaría esperándose a sí misma"
    return None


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
    publications: Dict[str, List[Dict[str, Any]]] = {}
    for ev in valid:
        if ev["event"] == "publish":
            publications.setdefault(ev["message"], []).append(ev)
    for ev in valid:
        before = _outcome(result.messages.get(ev["message"]))
        reason = _apply(ev, result, published, publications.get(ev["message"], ()))
        if reason:
            result.ignored.append(Ignored(ev["id"], ev["message"], reason[0], reason[1]))
            continue
        message = result.messages[ev["message"]]
        after = _outcome(message)
        if after != before:  # `delivered` → `closed` sigue cumplida: se queda el instante de la Entrega
            message.settled = (ev["at"], ev["repo"]) if after else None
    result.published = published
    announced = [a for a in result.messages.values() if a.channel == "announcement"]  # por `(at, id)`
    for m in result.messages.values():
        if m.channel != "request" or not m.wait:
            continue
        m.wait_met, m.wait_fell = _wait_state(m.wait, result.messages, published)
        if m.status not in _WAITABLE:
            continue
        m.waiting = not (m.wait_met or m.wait_fell)
        if m.waiting:
            continue
        if "message" in m.wait:
            m.unblocked = result.messages[m.wait["message"]].settled
        else:
            m.unblocked = next(((a.created, a.origin) for a in announced
                                if _is_met(m.wait, {a.origin: filter(None, [normalize_published(a.version)])})),
                               None)
            if m.unblocked and m.passed and m.unblocked[0] > m.passed:
                m.unblocked = None  # ya la cumplía una etiqueta: el Anuncio posterior no la sacó de la espera
    return result


def _apply(ev: Dict[str, Any], result: Result, published: Dict[str, List[str]],
           publications: Iterable[Dict[str, Any]] = ()) -> Optional[Tuple[str, str]]:
    """Aplica un evento válido; devuelve `(motivo, texto)` si se ignora, `None` si se aplicó.

    `publications` son los `publish` del mismo mensaje, también los de después.
    """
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
        if channel == "proposal":
            repeated = _first_repeated(data.get("repos", ()))
            if repeated is not None:
                return BAD_CONTENT, f"el Repo {repeated!r} está repetido en `repos`"
        if channel == "request" and data.get("request_type") == "consulta":
            problem = _consulta_problem(data)
            if problem is not None:
                return BAD_CONTENT, problem
        if channel == "change":
            problem = _change_problem(data)
            if problem is not None:
                return BAD_CONTENT, problem
        msg = Message(
            id=ev["message"], channel=channel, request_type=data.get("request_type"), origin=repo,
            to=data.get("to"), title=data["title"], status=PUBLISHED if channel == "announcement" else "open",
            created=ev["at"], updated=ev["at"], wait=data.get("wait"), version=data.get("version"), last_by=repo,
            pieces=pieces, contract=dict(data["contract"]) if "contract" in data else None,
            draft=dict(data["draft"]) if "draft" in data else None,
            repos=list(data.get("repos", ())), commit=data.get("commit") if channel == "proposal" or data.get("request_type") == "consulta" else None,
            paths=list(data.get("paths", ())), deadline=data.get("deadline"),
            consumers=[Consumer(name, stamp=(ev["at"], repo)) for name in data.get("consumers", ())],
            version_waits=[data["wait"]] if data.get("wait") else [])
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
    if "objection" in data and msg.channel != "change":  # el esquema de `reply` no sabe el Canal
        return CHANNEL_NOT_ALLOWED, f"`objection` no existe en el canal {msg.channel}"
    if msg.is_final:
        return AFTER_FINAL, f"el mensaje ya está en un estado final ({msg.status})"
    if msg.channel == "change":
        ignored = _apply_change(ev, msg, publications)
        if ignored is None:
            msg.updated, msg.last_by = ev["at"], repo
            _stamp_consumers(ev, msg)
        return ignored
    if kind == "reply":
        if repo not in (msg.origin, msg.to):
            return WRONG_REPO, "solo el Origen o el Destino responden en el Hilo"
        msg.replies.append(Reply(repo, ev["actor"]["kind"], ev["at"], data["text"]))
        msg.updated, msg.last_by, msg.moved = ev["at"], repo, ev["at"]
        return None
    table = {"request": _REQUEST_TABLE, "proposal": _PROPOSAL_TABLE}.get(msg.channel, _NOTICE_TABLE)
    sources, target, role, person_only = table[kind]
    if role == "party":
        if repo not in (msg.origin, msg.to):
            return WRONG_REPO, f"`{kind}` es del Origen ({msg.origin}) o del Destino ({msg.to}), no de {repo}"
    else:
        expected = msg.origin if role == "origin" else msg.to
        if repo != expected:
            return WRONG_REPO, f"`{kind}` es del {'Origen' if role == 'origin' else 'Destino'} ({expected}), no de {repo}"
    if person_only and ev["actor"]["kind"] != "person":
        return NOT_PERSON, f"`{kind}` solo lo da una persona, no un agente"
    # Solo si el evento valdría desde el estado guardado: un `accept` desde `open` en espera sigue siendo de transición.
    if msg.channel == "request" and kind in _BLOCKED_KINDS and msg.status in sources and msg.wait \
            and not any(_wait_state(msg.wait, result.messages, published)):
        return WAITING, "la Petición está en espera: el Destino aún no puede dar Acuse, aceptarla ni entregarla"
    if sources is not None and msg.status not in sources:
        return INVALID_TRANSITION, f"`{kind}` no es válido desde {msg.status}"
    if msg.channel == "proposal" and kind in ("reject", "defer") and not str(data.get("reason", "")).strip():
        return BAD_CONTENT, f"`{kind}` de una Propuesta pide un motivo"
    if kind == "deadline" and not _is_date(data["deadline"]):
        return BAD_CONTENT, f"el plazo {data['deadline']!r} no es una fecha"
    if kind == "wait":
        problem = _wait_problem(msg, data["wait"], result.messages)
        if problem is not None:
            return BAD_CONTENT, problem
    files = [dict(f) for f in data.get("files", ())] if kind == "deliver" else []
    if kind == "deliver":
        answered = "answer" in data["delivery"]
        if msg.request_type == "consulta" and not answered:
            return BAD_CONTENT, "una Consulta se entrega con una respuesta (`answer`), no con commit, versión ni archivo"
        if answered and msg.request_type != "consulta":
            return BAD_CONTENT, "`answer` solo es la Entrega de una Consulta"
        if answered and files:
            return BAD_CONTENT, "la respuesta de una Consulta no lleva archivos"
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
    if kind == "deadline":
        msg.deadline = data["deadline"]
    elif kind == "wait":
        msg.wait = None if data["wait"] is None else dict(data["wait"])
        msg.passed = None
        if msg.wait and "message" not in msg.wait:
            msg.version_waits.append(msg.wait)
    elif kind == "deliver":
        msg.delivery = dict(data["delivery"])
        msg.files = files
    elif kind == "return":
        msg.returns.append(Return(repo, ev["actor"]["kind"], ev["at"], data["reason"]))
        msg.delivery, msg.files = None, []
    elif msg.channel == "proposal" and kind in ("accept", "reject", "defer"):
        msg.reason = data["reason"] if kind != "accept" else None  # el de la última decisión; aceptar borra el del aplazamiento
    elif kind == "apply":
        msg.applied_version = data["version"]
    if target is not None:
        msg.status = target
    if kind in _BLOCKED_KINDS:
        msg.passed = ev["at"]
    if kind != "ack":
        msg.moved = ev["at"]
    msg.updated, msg.last_by = ev["at"], repo
    return None


def _consulta_problem(data: Mapping[str, Any]) -> Optional[str]:
    """Lo que el esquema no puede decir del `created` de una Consulta, o `None` si vale."""
    if data.get("pieces"):
        return "una Consulta no lleva Piezas"
    if "deadline" in data and not _is_date(data["deadline"]):
        return f"el plazo {data['deadline']!r} no es una fecha"
    paths = data.get("paths", ())
    for path in paths:
        if not _is_relative_path(path):
            return f"la ruta {path!r} no es relativa a la raíz del Destino"
    repeated = _first_repeated(paths)
    if repeated is not None:
        return f"la ruta {repeated!r} está repetida"
    return None


def _is_date(text: str) -> bool:
    """Si `AAAA-MM-DD` (la forma la mira el esquema) es un día que existe."""
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def _change_problem(data: Mapping[str, Any]) -> Optional[str]:
    """Lo que el esquema no puede decir del `created` de un Cambio de contrato, o `None` si vale."""
    contract = data["contract"]
    current, following = KindId.parse(contract["current"]), KindId.parse(contract["next"])
    if (following.namespace, following.name) != (current.namespace, current.name):
        return f"{following} no es el mismo contrato que {current}"
    if not contract["breaking"]:
        if following.version != current.version:
            return f"un cambio compatible no cambia de versión: {current} no puede pasar a {following}"
    elif following.version < current.version:
        return f"{following} es una versión menor que {current}"
    elif following.version == current.version and not current.provisional:
        return f"un cambio que rompe {current} necesita una versión mayor"
    if not _is_relative_path(data["draft"]["schema"]):
        return f"la ruta del borrador {data['draft']['schema']!r} no es relativa a la raíz del Dueño"
    repeated = _first_repeated(data["consumers"])
    return None if repeated is None else f"el Consumidor {repeated!r} está repetido"


def _publish_problem(ev: Mapping[str, Any], msg: Message) -> Optional[Tuple[str, str]]:
    """Por qué un `publish` no vale por sí mismo. No mira el estado: lo que digan los demás eventos no lo anula."""
    data = ev["data"]
    if ev["repo"] != msg.origin:
        return WRONG_REPO, f"`publish` es del Dueño ({msg.origin}), no de {ev['repo']}"
    if "despite" in data and ev["actor"]["kind"] != "person":
        return NOT_PERSON, "publicar con una Objeción mantenida solo lo decide una persona, no un agente"
    for name in ("consumers", "without", "despite"):
        repeated = _first_repeated(data.get(name, ()))
        if repeated is not None:
            return BAD_CONTENT, f"{repeated!r} está repetido en `{name}`"
    return None


def _apply_change(ev: Dict[str, Any], msg: Message,
                  publications: Iterable[Dict[str, Any]]) -> Optional[Tuple[str, str]]:
    """Aplica un evento a un Cambio de contrato que no está en un estado final (`docs/design/v0.6.md`, «Ciclo»)."""
    kind, data, repo = ev["event"], ev["data"], ev["repo"]
    person, owner, consumer = ev["actor"]["kind"] == "person", repo == msg.origin, msg.consumer(repo)
    if kind == "reply":
        return _reply_to_change(ev, msg)
    if kind in ("close", "withdraw"):
        if not owner:
            return WRONG_REPO, f"`{kind}` es del Dueño ({msg.origin}), no de {repo}"
        if kind == "close" and not person:
            return NOT_PERSON, "`close` solo lo da una persona, no un agente"
        if msg.status != (PUBLISHED if kind == "close" else "open"):
            return INVALID_TRANSITION, f"`{kind}` no es válido desde {msg.status}"
        if kind == "withdraw" and any((p["at"], p["id"]) > (ev["at"], ev["id"]) and _publish_problem(p, msg) is None
                                      for p in publications):
            # El reloj de quien retira puede ir atrasado, y lo publicado ya está fuera: gana la publicación.
            return INVALID_TRANSITION, "`withdraw` no es válido: el cambio se publicó"
        if kind == "close" and "reason" not in data:
            return BAD_CONTENT, "cerrar un Cambio de contrato pide un motivo"
        msg.status = "closed" if kind == "close" else "withdrawn"
        return None
    if kind == "publish":
        problem = _publish_problem(ev, msg)
        if msg.status != "open" and (problem is None or problem[0] == BAD_CONTENT):
            return INVALID_TRANSITION, f"`publish` no es válido desde {msg.status}"
        if problem is not None:
            return problem
        msg.publication = Publication({k: data[k] for k in ("commit", "version") if k in data}, ev["at"],
                                      tuple(data.get("without", ())), tuple(data.get("despite", ())), data.get("reason"))
        msg.consumers += [Consumer(name) for name in data.get("consumers", ()) if msg.consumer(name) is None]
        msg.status = PUBLISHED
        return None
    if consumer is None:
        return WRONG_REPO, f"`{kind}` es de un Consumidor del mensaje, y {repo} no lo es"
    if kind == "adapt":
        if msg.status != PUBLISHED:
            return INVALID_TRANSITION, f"`adapt` no es válido desde {msg.status}"
        if consumer.adapted is not None:
            return INVALID_TRANSITION, f"{repo} ya se había adaptado"
        consumer.adapted, consumer.updated = dict(data, at=ev["at"]), ev["at"]
        if all(c.adapted is not None for c in msg.consumers):
            msg.status = "closed"
        return None
    if kind in ("agree", "object") and not person:
        return NOT_PERSON, f"`{kind}` solo lo da una persona, no un agente"
    if not msg.contract["breaking"]:
        return INVALID_TRANSITION, f"`{kind}` no es válido: un cambio compatible no pide respuesta"
    if msg.status != "open":
        return INVALID_TRANSITION, f"`{kind}` no es válido desde {msg.status}"
    if (kind == "ack") != (consumer.response == PENDING):
        return INVALID_TRANSITION, f"`{kind}` no es válido: la respuesta de {repo} es {consumer.response}"
    consumer.response = {"ack": SEEN, "agree": AGREED, "object": OBJECTED}[kind]
    consumer.reason, consumer.answered, consumer.updated = data.get("reason"), False, ev["at"]
    return None


def _stamp_consumers(ev: Dict[str, Any], msg: Message) -> None:
    """Marca el evento aplicado en los Consumidores a quienes concierne: uno propio, a él; uno del Dueño, a todos, salvo
    la respuesta a la Objeción de uno, que solo concierne a ese."""
    kind, repo = ev["event"], ev["repo"]
    stamp = (ev["at"], repo)
    if repo != msg.origin or kind in ("ack", "agree", "object", "adapt"):
        targets = [msg.consumer(repo)]
    elif kind == "reply" and ev["data"].get("objection") is not None:
        targets = [msg.consumer(ev["data"]["objection"])]
    else:
        targets = msg.consumers
    for consumer in targets:
        if consumer is not None:
            consumer.stamp = stamp


def _reply_to_change(ev: Dict[str, Any], msg: Message) -> Optional[Tuple[str, str]]:
    repo, objection = ev["repo"], ev["data"].get("objection")
    if repo != msg.origin and msg.consumer(repo) is None:
        return WRONG_REPO, "solo el Dueño o un Consumidor responden en el Hilo"
    if objection is not None:
        if repo != msg.origin:
            return WRONG_REPO, f"contestar una Objeción es del Dueño ({msg.origin}), no de {repo}"
        objector = msg.consumer(objection)
        if objector is None:
            return BAD_CONTENT, f"{objection} no es un Consumidor del mensaje"
        if objector.response != OBJECTED:
            return INVALID_TRANSITION, f"{objection} no tiene una Objeción: su respuesta es {objector.response}"
        objector.answered, objector.updated = True, ev["at"]
    msg.replies.append(Reply(repo, ev["actor"]["kind"], ev["at"], ev["data"]["text"], objection))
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
