"""El Buzón (`gvsd.inbox/1`) de un Repo a partir del resultado del núcleo (`docs/design/h1-nucleo.md`, «Buzón»)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from gvsd import ids
from gvsd.core import Message, Result

# (canal, papel, estado) -> action
_ACTIONS = {
    ("request", "destination", "open"): "ack",
    ("request", "destination", "seen"): "decide",
    ("request", "destination", "accepted"): "deliver",
    ("request", "origin", "delivered"): "close",
    ("notice", "destination", "open"): "ack",
}


def _entry(message: Message, repo: str) -> Optional[Tuple[str, str]]:
    """`(papel, action)` de `repo` en el mensaje, o `None` si no le pide nada."""
    if message.channel == "request" and message.waiting:
        return None
    for role, who in (("destination", message.to), ("origin", message.origin)):
        if who == repo:
            action = _ACTIONS.get((message.channel, role, message.status))
            if action is not None:
                return role, action
    return None


def build_inbox(result: Result, repo: str, at: str) -> Dict[str, Any]:
    """El documento `gvsd.inbox/1` de `repo`: los mensajes que aún le piden algo, por `created` ascendente.

    `last_by` es el Repo del último evento del mensaje: el Vigía no notifica lo que movió el propio Repo.
    """
    items: List[Dict[str, Any]] = []
    for message in sorted(result.messages.values(), key=lambda m: (m.created, m.id)):
        entry = _entry(message, repo)
        if entry is None:
            continue
        role, action = entry
        item: Dict[str, Any] = {
            "id": message.id, "short": ids.short_id(message.channel, message.id), "channel": message.channel,
            "status": message.status, "role": role, "action": action, "from": message.origin, "to": message.to,
            "title": message.title, "created": message.created, "updated": message.updated,
            "replies": len(message.replies), "last_by": message.last_by}
        if message.request_type is not None:
            item["request_type"] = message.request_type
        items.append(item)
    return {"kind": "gvsd.inbox/1", "repo": repo, "at": at, "items": items}
