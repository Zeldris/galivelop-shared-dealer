"""El Buzón (`gvsd.inbox/1`) de un Repo, o los de varios (`gvsd.inboxes/1`), a partir del resultado del núcleo (`docs/design/h1-nucleo.md`, «Buzón»)."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

from gvsd import ids, late
from gvsd.core import Message, Result, asks

def build_inbox(result: Result, repo: str, at: str, *, idle_days: int) -> Dict[str, Any]:
    """El documento `gvsd.inbox/1` de `repo`: los mensajes que aún le piden algo, por `created` ascendente.

    `last_by` es el Repo del último evento del mensaje (de un Consumidor, del último que le concierne: los del Dueño y los suyos): el Vigía no notifica lo que movió el propio Repo.

    `wait_fell`: la Espera de mensaje de la Petición cayó (el otro mensaje se rechazó o se retiró) y la Petición no se
    ha movido después. Un Acuse no la mueve: lo da solo el gancho de inicio, que borraría el aviso sin enseñarlo.

    `late`, solo si hay alguno, lleva todos los mensajes en Retraso de `repo`, le pidan algo o no (`gvsd.late`).
    """
    items: List[Dict[str, Any]] = []
    stuck: List[Dict[str, Any]] = []
    for message in sorted(result.messages.values(), key=lambda m: (m.created, m.id)):
        entry = asks(message, repo)
        marks = late.marks(message, at, idle_days, repo)
        if marks:
            stuck.append(_late_item(message, repo, entry, marks))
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
        # `unblocked` solo está en una Petición `open`, `seen` o `accepted` que ya no espera; solo cae la de mensaje.
        if message.wait_fell and message.unblocked and (message.moved or "") <= message.unblocked[0]:
            target = result.messages[message.wait["message"]]
            item["wait_fell"] = {"message": target.id, "short": ids.short_id(target.channel, target.id),
                                 "status": message.wait_fell}
        items.append(item)
    document: Dict[str, Any] = {"kind": "gvsd.inbox/1", "repo": repo, "at": at, "items": items}
    if stuck:
        document["late"] = stuck
    return document


def _late_item(message: Message, repo: str, entry: Optional[Tuple[str, str]],
               marks: List[Dict[str, str]]) -> Dict[str, Any]:
    """Un mensaje en Retraso: el papel es el de lo que le pide a `repo` y, si no le pide nada, el que tiene en él."""
    change = message.channel == "change"
    if entry is not None:
        role = entry[0]
    elif change:
        role = "origin" if repo == message.origin else "destination"
    else:
        role = "destination" if repo == message.to else "origin"
    item: Dict[str, Any] = {
        "id": message.id, "short": ids.short_id(message.channel, message.id), "channel": message.channel,
        "status": message.effective_status, "role": role, "from": message.origin,
        "to": repo if change else message.to, "title": message.title, "created": message.created,
        "updated": message.concern(repo, role)[0], "late": marks}
    if message.request_type is not None:
        item["request_type"] = message.request_type
    if message.deadline is not None:
        item["deadline"] = message.deadline
    return item


def build_inboxes(result: Result, repos: Iterable[str], at: str, *, idle_days: int) -> Dict[str, Any]:
    """El documento `gvsd.inboxes/1`: el Buzón de cada Repo de `repos`, en su orden, todos con el mismo `at`."""
    return {"kind": "gvsd.inboxes/1", "at": at, "inboxes": [build_inbox(result, repo, at, idle_days=idle_days) for repo in repos]}
