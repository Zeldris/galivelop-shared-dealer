"""El Retraso de un mensaje (`docs/design/h1-nucleo.md`, «Retraso»): el único sitio que sabe cuándo algo está parado.

Puro: sin reloj ni disco; recibe el mensaje ya calculado, el instante `at` y los días sin moverse.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from gvsd.core import Message, asks, parse_instant

OVERDUE, IDLE = "overdue", "idle"


def marks(message: Message, at: str, idle_days: int, repo: Optional[str] = None) -> List[Dict[str, str]]:
    """`[{"type", "since"}]` de `message` en `at` visto por `repo`, `overdue` antes que `idle`; vacía sin Retraso.

    Sin `repo`, la vista del Origen (el Dueño de un Cambio de contrato). Un Repo que no es parte no ve ninguno; un
    Consumidor, solo lo suyo.
    """
    repo = repo or message.origin
    if repo not in (message.origin, message.to) and message.consumer(repo) is None:
        return []
    now = parse_instant(at)
    found = ((OVERDUE, _overdue_from(message)), (IDLE, _idle_from(message, repo, idle_days)))
    return [{"type": kind, "since": since.isoformat(timespec="milliseconds") + "Z"}
            for kind, since in found if since is not None and since <= now]


def _overdue_from(message: Message) -> Optional[datetime]:
    """Las 00:00 UTC del día siguiente al Plazo; también en espera. `None` si no vence: entregada, final o sin Plazo."""
    if message.deadline is None or message.status == "delivered" or message.is_final:
        return None
    return _later(datetime.strptime(message.deadline, "%Y-%m-%d"), 1)


def _idle_from(message: Message, repo: str, days: int) -> Optional[datetime]:
    """Desde cuándo lleva `days` días sin moverse, o llegará a llevarlos; `None` si no le pide nada a nadie (la tabla
    del Buzón), en espera o final. En un Cambio de contrato, el más antiguo de lo que `repo` ve."""
    if message.is_final or message.channel == "announcement":
        return None
    stamps = []
    if message.channel != "change":
        if any(asks(message, who) for who in (message.to, message.origin)):
            stamps.append(max(message.updated, message.unblocked or ""))  # en espera no contaba
    else:
        watched = [repo] if repo != message.origin else [repo, *(c.repo for c in message.consumers)]
        for who in watched:
            entry = asks(message, who)
            if entry is not None:
                stamps.append(message.concern(who, entry[0])[0])
    if not stamps:
        return None
    return _later(parse_instant(min(stamps)), days)


def _later(moment: datetime, days: int) -> Optional[datetime]:
    """`moment` más `days` días, o `None` si pasa del año 9999."""
    try:
        return moment + timedelta(days=days)
    except OverflowError:
        return None
