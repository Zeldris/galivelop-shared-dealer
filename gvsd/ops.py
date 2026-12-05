"""Las `op(snapshot) -> Write` de escritura de la CLI (`docs/design/h3-cli.md`).

Cada fábrica devuelve una `op` para `DataRepo.write`: se vuelve a calcular sobre el estado de cada intento, y si ya no
vale lanza `Refused` sin escribir. Lo que hizo la `op` en su último intento queda en el diccionario `outcome` que se le
pasa. Si el estado ya es el pedido, lanza `Unchanged`: no es un fallo, y no hay commit.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, Optional

from gvsd import context, datarepo
from gvsd.datarepo import Snapshot, Write
from gvsd.errors import GvsdError, Refused

PREFIX = "galivelop-"
_SHORT = re.compile(r"[a-z0-9][a-z0-9_-]*")  # el de `gvsd.repo/1`
_MAX_SHORT = 40

Op = Callable[[Snapshot], Write]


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
