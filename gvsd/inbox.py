"""El Buzón (`gvsd.inbox/1`) de un Repo, o los de varios (`gvsd.inboxes/1`), a partir del resultado del núcleo (`docs/design/h1-nucleo.md`, «Buzón»)."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

from gvsd import ids
from gvsd.core import PENDING, SEEN, Message, Result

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


def _entry(message: Message, repo: str) -> Optional[Tuple[str, str]]:
    """`(papel, action)` de `repo` en el mensaje, o `None` si no le pide nada."""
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


def build_inbox(result: Result, repo: str, at: str) -> Dict[str, Any]:
    """El documento `gvsd.inbox/1` de `repo`: los mensajes que aún le piden algo, por `created` ascendente.

    `last_by` es el Repo del último evento del mensaje (de un Consumidor, del último que le concierne: los del Dueño y los suyos): el Vigía no notifica lo que movió el propio Repo.
    """
    items: List[Dict[str, Any]] = []
    for message in sorted(result.messages.values(), key=lambda m: (m.created, m.id)):
        entry = _entry(message, repo)
        if entry is None:
            continue
        role, action = entry
        updated, last_by = message.concern(repo, role)
        item: Dict[str, Any] = {
            "id": message.id, "short": ids.short_id(message.channel, message.id), "channel": message.channel,
            "status": message.status, "role": role, "action": action, "from": message.origin,
            "to": repo if message.channel == "change" else message.to,
            "title": message.title, "created": message.created, "updated": updated,
            "replies": len(message.replies), "last_by": last_by}
        if message.request_type is not None:
            item["request_type"] = message.request_type
        if message.deadline is not None:
            item["deadline"] = message.deadline
        items.append(item)
    return {"kind": "gvsd.inbox/1", "repo": repo, "at": at, "items": items}


def build_inboxes(result: Result, repos: Iterable[str], at: str) -> Dict[str, Any]:
    """El documento `gvsd.inboxes/1`: el Buzón de cada Repo de `repos`, en su orden, todos con el mismo `at`."""
    return {"kind": "gvsd.inboxes/1", "at": at, "inboxes": [build_inbox(result, repo, at) for repo in repos]}
