"""Presentación de la CLI: los documentos `--json` y las líneas de texto de las órdenes (`docs/design/h3-cli.md`).

Son funciones puras sobre lo que ya calcularon `ops` y el Repo de datos; no tocan git ni el disco.
"""

from __future__ import annotations

import json
import unicodedata
from datetime import timedelta
from typing import Any, Dict, Iterable, List, Mapping, Optional

from gvsd import consumes as consumption, core, datarepo, ids, late, members
from gvsd.datarepo import Snapshot, WriteResult

_SHORT_COMMIT = 7


def _plain(text: str) -> str:
    """Un texto libre de un Cambio de contrato en una línea: con saltos de línea o caracteres de control, entre
    comillas y escapado, como `consumes.show`; también los de control C1 y los separadores de línea de Unicode."""
    if not any(_is_control(char) for char in text):
        return text
    return _quoted(text)


def _quoted(text: str) -> str:
    return "".join(f"\\u{ord(char):04x}" if _is_control(char) else char for char in json.dumps(text, ensure_ascii=False))


_BIDI = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def _is_control(char: str) -> bool:
    return unicodedata.category(char) in ("Cc", "Zl", "Zp", "Cs") or char in _BIDI


def _via(text: str) -> str:
    """El `via` de un evento en `show`: tal cual si solo lleva letras, cifras, `-`, `_`, `.` y espacios; si no, entre
    comillas y escapado, para que no pueda imitar la nota `[ignored: ...]` de su línea."""
    if all(char.isalnum() or char in "-_. " for char in text):
        return text
    return _quoted(text)


def _plain_lines(text: str, indent: str) -> List[str]:
    """Un texto de varias líneas, cada una por `_plain` y con sangría: no puede imitar una cabecera de `show`."""
    return [(indent + _plain(line)).rstrip() for line in text.replace("\r\n", "\n").split("\n")]


def written_document(outcome: Mapping[str, Any], result: WriteResult) -> Dict[str, Any]:
    """Lo que devuelven las órdenes que escriben un evento (§Salida y errores del diseño de H3)."""
    return {"message": outcome["message"], "short": outcome["short"], "event": outcome["event"],
            "event_id": outcome["event_id"], "status": outcome["status"], "commit": result.commit,
            "attempts": result.attempts}


def written_line(outcome: Mapping[str, Any], result: WriteResult) -> str:
    """La línea para personas de una escritura de evento."""
    commit = (result.commit or "")[:_SHORT_COMMIT]
    short, status = outcome["short"], outcome["status"]
    if outcome["event"] == "created" and outcome["channel"] == "announcement":
        return f"gvsd: {short} announced version {outcome['version']} (commit {commit})"
    if outcome["event"] == "created" and outcome["channel"] == "change":
        names = f": {', '.join(outcome['consumers'])}" if outcome.get("consumers") else ""
        return f"gvsd: {short} contract change sent to its consumers{names} (now {status}, commit {commit})"
    if outcome["event"] == "created":
        what = {"notice": "notice", "proposal": "proposal"}.get(outcome["channel"], "request")
        return f"gvsd: {short} {what} sent to {outcome['to']} (now {status}, commit {commit})"
    return f"gvsd: {short} {outcome['event']} written (now {status}, commit {commit})"


# --- lecturas: `inbox`, `list`, `show`, `check` (`docs/design/h3-cli.md`, «Leer» y «`gvsd check`») ---

RECENT_DAYS = 30  # los Anuncios que se ven sin `--all`
ALL_STATUSES = ("open", "waiting", "seen", "accepted", "deferred", "delivered", "closed", "rejected", "applied", "withdrawn",
                "published")
_PROBLEM_TEXT = {
    datarepo.BAD_JSON: "the file is not readable JSON",
    datarepo.MISPLACED: "the file is not where its content says it belongs (or its name clashes with another by case)",
    datarepo.INVALID: "the file does not conform to its schema",
    datarepo.UNKNOWN_FILE: "the data repo does not expect this file",
}


def with_stale(document: Dict[str, Any], stale: bool, synced: Optional[str]) -> Dict[str, Any]:
    """Añade `stale` y `synced` (solo si el refresco falló) a un documento de lectura."""
    if stale:
        document["stale"] = True
        if synced:
            document["synced"] = synced
    return document


def is_recent(message: core.Message, now: str) -> bool:
    """Si el Anuncio se creó en los últimos `RECENT_DAYS` días respecto a `now`."""
    created, current = core.parse_instant(message.created), core.parse_instant(now)
    return created is not None and current is not None and current - created <= timedelta(days=RECENT_DAYS)


def events_by_message(events: Iterable[Any]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for event in events:
        if isinstance(event, dict) and isinstance(event.get("message"), str):
            grouped.setdefault(event["message"], []).append(event)
    return grouped


def ignored_codes(events: Iterable[Any], result: core.Result) -> Dict[int, str]:
    """El motivo de cada evento ignorado, por objeto de evento (`id()`), no por id: un id repetido o un inválido
    con el id de otro evento válido no pueden confundirse."""
    by_id = {i.event: i.code for i in result.ignored if i.code not in (core.INVALID, core.DUPLICATE_ID)}
    codes: Dict[int, str] = {}
    seen = set()
    for event in events:
        if any(i.code == core.INVALID for i in core.compute([event]).ignored):
            codes[id(event)] = core.INVALID
        elif event["id"] in seen:
            codes[id(event)] = core.DUPLICATE_ID
        else:
            seen.add(event["id"])
            if event["id"] in by_id:
                codes[id(event)] = by_id[event["id"]]
    return codes


def _event_entry(event: Mapping[str, Any], codes: Mapping[int, str]) -> Dict[str, Any]:
    code = codes.get(id(event))
    entry: Dict[str, Any] = {"id": event.get("id"), "applied": code is None}
    if code != core.INVALID:
        for key in ("event", "at", "repo", "actor"):
            entry[key] = event[key]
        if event["event"] == "reply":
            entry["text"] = event["data"]["text"]
    if code is not None:
        entry["reason"] = code
    return entry


def message_document(message: core.Message, result: core.Result, events: Iterable[Dict[str, Any]], *,
                     at: Optional[str] = None, idle_days: int = 0) -> Dict[str, Any]:
    """El documento `gvsd.message/1`: el mensaje con su Hilo, su Entrega, su Espera y sus eventos.

    Con `at` e `idle_days`, `late` si el mensaje está en Retraso, visto por su Origen o Dueño (`gvsd.late`).
    """
    events = list(events)
    codes = ignored_codes(events, result)
    ordered = sorted(events, key=lambda e: (str(e.get("at")), str(e.get("id"))))
    document: Dict[str, Any] = {
        "kind": "gvsd.message/1", "id": message.id, "short": ids.short_id(message.channel, message.id),
        "channel": message.channel, "status": message.effective_status, "from": message.origin,
        "title": message.title, "created": message.created, "updated": message.updated,
        "replies": [_reply(r, message.channel) for r in message.replies]}
    if message.request_type is not None:
        document["request_type"] = message.request_type
    if message.to is not None:
        document["to"] = message.to
    if message.version is not None:
        document["version"] = message.version
    if message.request_type == "consulta":
        if message.paths:
            document["paths"] = list(message.paths)
        if message.commit is not None:
            document["commit"] = message.commit
    if message.deadline is not None:
        document["deadline"] = message.deadline
    if message.channel == "proposal":
        if message.repos:
            document["repos"] = list(message.repos)
        for key, value in (("commit", message.commit), ("reason", message.reason),
                           ("applied_version", message.applied_version)):
            if value is not None:
                document[key] = value
    for event in ordered:
        if event.get("event") == "created" and id(event) not in codes and "body" in event["data"]:
            document["body"] = event["data"]["body"]
            break
    if message.wait:
        document["wait"] = _wait_entry(message, result)
    if message.waiting:
        document["back_to"] = message.status
    if message.delivery:
        document["delivery"] = dict(message.delivery)
    if message.pieces:
        document["pieces"] = [dict(p) for p in message.pieces]
    if message.files:
        document["files"] = [dict(f) for f in message.files]
    if message.returns:
        document["returns"] = [{"repo": r.repo, "actor": r.actor, "at": r.at, "reason": r.reason}
                               for r in message.returns]
    if message.channel == "change":
        document.update(_change_fields(message))
        for event in ordered:
            if event.get("event") == "close" and id(event) not in codes:
                document["closed"] = {"at": event["at"], "reason": event["data"]["reason"]}
                break
    document["events"] = [_event_entry(e, codes) for e in ordered]
    marks = late.marks(message, at, idle_days) if at is not None else []
    if marks:
        document["late"] = marks
    return document


def _wait_entry(message: core.Message, result: core.Result) -> Dict[str, Any]:
    """La Espera en `gvsd.message/1`. De la de mensaje, `short` y `status` (el que se muestra) del otro mensaje solo
    si está entre los que ha recibido quien lee."""
    entry: Dict[str, Any] = dict(message.wait, met=message.wait_met)
    if "message" in entry:
        target = result.messages.get(entry["message"])
        if target is not None:
            entry["short"] = ids.short_id(target.channel, target.id)
            entry["status"] = target.effective_status
    if message.wait_fell:
        entry["fell"] = True
    return entry


def _wait_text(wait: Mapping[str, Any]) -> str:
    """La línea de la Espera en `show`."""
    if "message" not in wait:
        return f"waits for {wait['repo']}@{wait['version']} ({'published' if wait['met'] else 'not published yet'})"
    state = "met" if wait["met"] else "fell" if wait.get("fell") else "pending"
    if "status" in wait:
        state = f"{wait['status']}, {state}"
    return f"waits for {wait.get('short', wait['message'])} ({state})"


def _reply(reply: core.Reply, channel: str) -> Dict[str, Any]:
    item: Dict[str, Any] = {"repo": reply.repo, "actor": reply.actor, "at": reply.at, "text": reply.text}
    if channel == "change" and reply.objection is not None:
        item["objection"] = reply.objection
    return item


def _change_fields(message: core.Message) -> Dict[str, Any]:
    """Lo propio de un Cambio de contrato en `gvsd.message/1`: `answered` solo va con una Objeción."""
    fields: Dict[str, Any] = {"contract": dict(message.contract), "draft": dict(message.draft)}
    if message.publication is not None:
        publication = message.publication
        fields["published"] = dict(publication.target, at=publication.at)
        if publication.without:
            fields["published"]["without"] = list(publication.without)
        if publication.despite:
            fields["published"]["despite"] = list(publication.despite)
        if publication.reason is not None:
            fields["published"]["reason"] = publication.reason
    fields["consumers"] = []
    for consumer in message.consumers:
        entry: Dict[str, Any] = {"repo": consumer.repo, "response": consumer.response}
        if consumer.reason is not None:
            entry["reason"] = consumer.reason
        if consumer.response == core.OBJECTED:
            entry["answered"] = consumer.answered
        if consumer.adapted is not None:
            entry["adapted"] = dict(consumer.adapted)
        fields["consumers"].append(entry)
    return fields


def list_document(result: core.Result, events: Iterable[Any], messages: Iterable[core.Message], at: str,
                  stale: bool, synced: Optional[str], *, idle_days: int) -> Dict[str, Any]:
    """El documento `gvsd.list/1`; `stale` siempre, `synced` solo si el refresco falló."""
    grouped = events_by_message(events)
    document: Dict[str, Any] = {"kind": "gvsd.list/1", "at": at, "stale": stale,
                                "items": [message_document(m, result, grouped.get(m.id, ()), at=at, idle_days=idle_days)
                                          for m in messages]}
    if stale and synced:
        document["synced"] = synced
    return document


def select_messages(result: core.Result, at: str, *, channel: Optional[str] = None, status: Optional[str] = None,
                    origin: Optional[str] = None, to: Optional[str] = None, everything: bool = False) -> List[core.Message]:
    """Los mensajes de `list` por `created`: sin `everything` ni `status`, los no finales y los Anuncios recientes."""
    chosen = []
    for message in sorted(result.messages.values(), key=lambda m: (m.created, m.id)):
        if channel and message.channel != channel or status and message.effective_status != status \
                or origin and message.origin != origin \
                or to and message.to != to and message.consumer(to) is None:
            continue
        if not everything and status is None:
            if message.channel == "announcement":
                if not is_recent(message, at):
                    continue
            elif message.is_final:
                continue
        chosen.append(message)
    return chosen


def _kind(item: Mapping[str, Any]) -> str:
    return f"{item['channel']}/{item['request_type']}" if item.get("request_type") else item["channel"]


def _late_text(marks: Iterable[Mapping[str, str]]) -> str:
    return ", ".join(f"{mark['type']} since {mark['since']}" for mark in marks)


def message_line(item: Mapping[str, Any]) -> str:
    """Una línea por mensaje (`list`): id corto, estado, quién a quién y título; al final, su Retraso si lo tiene."""
    return _message_line(item) + (f"  (late: {_late_text(item['late'])})" if "late" in item else "")


def _message_line(item: Mapping[str, Any]) -> str:
    if item["channel"] == "announcement":
        who = f"{item['from']} {item['version']}"
    elif item["channel"] == "change":
        contract = item["contract"]
        return (f"{item['short']}  {item['status']:<9}  {_kind(item):<20}  {item['from']} {contract['current']} -> "
                f"{contract['next']}  {_plain(item['title'])}")
    else:
        who = f"{item['from']} -> {item['to']}"
    return f"{item['short']}  {item['status']:<9}  {_kind(item):<20}  {who}  {item['title']}"


def list_lines(document: Mapping[str, Any]) -> List[str]:
    return [message_line(item) for item in document["items"]] or ["gvsd: no messages"]


def _consumer_line(consumer: Mapping[str, Any], breaking: bool, published: bool) -> str:
    """Un Consumidor en `show`: su respuesta, su adaptación y, al final, su motivo (texto libre)."""
    state = consumer["response"] if breaking else "no answer needed"
    if "answered" in consumer:
        state += " (answered)" if consumer["answered"] else " (not answered)"
    if "adapted" in consumer:
        adapted = consumer["adapted"]
        how = next((f"adapted in {key} {adapted[key]}" for key in ("commit", "version") if key in adapted),
                   "no longer uses it")
        state += f", {how} at {adapted['at']}"
    elif published:
        state += ", not adapted yet"
    return f"  {consumer['repo']}: {state}" + (f": {_plain(consumer['reason'])}" if "reason" in consumer else "")


def _change_lines(document: Mapping[str, Any]) -> List[str]:
    """El texto de `show` de un Cambio de contrato, salvo sus eventos."""
    contract, draft, consumers = document["contract"], document["draft"], document["consumers"]
    lines = [f"{document['short']}  {document['status']}  {_kind(document)}",
             f"from {document['from']} to {len(consumers)} consumer(s)",
             f"contract {contract['current']} -> {contract['next']} "
             f"({'breaking' if contract['breaking'] else 'compatible'})",
             f"draft: commit {draft['commit']}, schema {_plain(draft['schema'])}"]
    published = document.get("published")
    if published:
        key = "commit" if "commit" in published else "version"
        lines.append(f"published: {key} {published[key]} at {published['at']}")
        if published.get("without"):
            lines.append(f"  without an answer from: {', '.join(published['without'])}")
        if published.get("despite"):
            lines.append(f"  despite the objection of: {', '.join(published['despite'])}")
        if "reason" in published:
            lines.append(f"  reason: {_plain(published['reason'])}")
    if "closed" in document:
        lines.append(f"closed at {document['closed']['at']}: {_plain(document['closed']['reason'])}")
    lines += [f"title: {_plain(document['title'])}", f"created {document['created']}, updated {document['updated']}"]
    if "late" in document:
        lines.append(f"late: {_late_text(document['late'])}")
    if "body" in document:
        lines += ["", "body:", *_plain_lines(document["body"], "  ")]
    lines += ["", "consumers:"]
    lines += [_consumer_line(c, contract["breaking"], published is not None) for c in consumers]
    if document["replies"]:
        lines += ["", "thread:"]
        for reply in document["replies"]:
            first, *rest = _plain_lines(reply["text"], "      ")
            answers = f" answering {reply['objection']}" if "objection" in reply else ""
            lines += [f"  {reply['at']}  {reply['repo']} ({reply['actor']}){answers}: {first.strip()}", *rest]
    return lines


def show_lines(document: Mapping[str, Any]) -> List[str]:
    """El texto de `show`: cabecera, cuerpo, Espera, Entrega, Hilo y eventos (con los ignorados y su motivo)."""
    if document["channel"] == "change":
        return _change_lines(document) + _event_lines(document)
    lines = [f"{document['short']}  {document['status']}  {_kind(document)}"]
    if document["channel"] == "announcement":
        lines.append(f"from {document['from']}, version {document['version']}")
    else:
        lines.append(f"from {document['from']} to {document['to']}")
    lines += [document["title"], f"created {document['created']}, updated {document['updated']}"]
    if "late" in document:
        lines.append(f"late: {_late_text(document['late'])}")
    if "body" in document:
        lines += ["", document["body"]]
    if "paths" in document:
        lines.append(f"about: {', '.join(document['paths'])}")
    if "deadline" in document:
        wanted = "answer" if document.get("request_type") == "consulta" else "delivery"
        lines.append(f"{wanted} wanted by: {document['deadline']}")
    for key, label in (("repos", "repos"), ("commit", "commit"), ("reason", "reason"),
                       ("applied_version", "applied in version")):
        if key in document:
            value = ", ".join(document[key]) if key == "repos" else document[key]
            lines.append(f"{label}: {value}")
    if "wait" in document:
        back = f"; back to {document['back_to']}" if "back_to" in document else ""
        lines.append(_wait_text(document["wait"]) + back)
    if "delivery" in document:
        (kind, value), = document["delivery"].items()
        if kind == "answer":
            lines += ["", "answer:", *(f"  {line}" for line in value.splitlines())]
        else:
            lines.append(f"delivery: {kind} {value}")
    if "pieces" in document:
        lines += ["", "pieces:"]
        for piece in document["pieces"]:
            if "width" in piece and "height" in piece:
                size = f" {piece['width']}x{piece['height']}"
            else:
                size = "".join(f", {k} {piece[k]}" for k in ("width", "height") if k in piece)
            extra = "".join(f", {k} {piece[k]}" for k in ("format", "path") if k in piece)
            lines.append(f"  {piece['key']}: {piece['description']}{size}{extra}")
    if "files" in document:
        lines += ["", "files:"]
        for item in document["files"]:
            tag = ""
            if "piece" in item:
                tag = f"  [{'candidate of' if item.get('candidate') else 'piece'} {item['piece']}]"
            lines.append(f"  {item['path']}  {item['size']} bytes{tag}")
    if "returns" in document:
        lines += ["", "returns:"]
        lines += [f"  {r['at']}  {r['repo']} ({r['actor']}): {r['reason']}" for r in document["returns"]]
    if document["replies"]:
        lines += ["", "thread:"]
        lines += [f"  {r['at']}  {r['repo']} ({r['actor']}): {r['text']}" for r in document["replies"]]
    return lines + _event_lines(document)


def _event_lines(document: Mapping[str, Any]) -> List[str]:
    lines = ["", "events:"]
    for entry in document["events"]:
        who = f"{entry['repo']} ({entry['actor']['kind']}, {_via(entry['actor']['via'])})" if "repo" in entry else "?"
        note = "" if entry["applied"] else f"  [ignored: {entry['reason']}]"
        lines.append(f"  {entry.get('at', '?')}  {entry.get('event', '?'):<8}  {who}{note}")
    return lines


def inbox_lines(document: Mapping[str, Any], announcements: Iterable[Mapping[str, Any]]) -> List[str]:
    """El texto de `inbox`: lo que pide cada mensaje y, aparte, los Anuncios recientes de las Suscripciones."""
    items, stuck = document["items"], document.get("late", [])
    lines = [f"gvsd: inbox of {document['repo']}: " + (f"{len(items)} pending" if items else "nothing pending")
             + (f", {len(stuck)} late" if stuck else "")]
    lines += [f"{i['short']}  {i['action']:<7}  {_kind(i)}  from {i['from']}  "
              f"{_plain(i['title']) if i['channel'] == 'change' else i['title']}"
              + (f"  (by {i['deadline']})" if "deadline" in i else "")
              + (f"  (wait fell: {i['wait_fell']['short']} {i['wait_fell']['status']})" if "wait_fell" in i else "")
              for i in items]
    if stuck:
        lines.append("late:")
        lines += [f"{i['short']}  {_plain(i['title'])}  ({_late_text(i['late'])})" for i in stuck]
    announced = list(announcements)
    if announced:
        lines.append(f"announcements of the last {RECENT_DAYS} days:")
        lines += [f"{a['short']}  {a['from']} {a['version']}  {a['title']}" for a in announced]
    return lines


def check_document(snapshot: Snapshot, result: core.Result, stale: bool) -> Dict[str, Any]:
    """`{"ok", "problems", "stale"}`: lo que no entra en el estado (`docs/design/h3-cli.md`, «`gvsd check`»)."""
    problems: List[Dict[str, Any]] = [
        {"path": path, "code": reason, "message": _PROBLEM_TEXT.get(reason, reason)}
        for path, reason in snapshot.problems]
    problems += [{"event": item.event, "code": item.code, "message": item.text} for item in result.ignored]
    codes = ignored_codes([e for e in snapshot.events if isinstance(e, dict)], result)
    for event in snapshot.events:
        if not isinstance(event, dict) or id(event) in codes:
            continue
        data = event["data"]
        named = []
        if event["event"] == "created" and data.get("to"):
            named.append(("destination", data["to"]))
        if event["event"] in ("created", "publish"):
            named += [("consumer", repo) for repo in data.get("consumers", ())]
        if event["event"] in ("created", "wait") and "repo" in (data.get("wait") or ()):
            named.append(("awaited repo", data["wait"]["repo"]))
        for role, repo in named:
            if repo not in snapshot.repos:
                problems.append({"event": event["id"], "code": UNREGISTERED,
                                 "message": f"the {role} {repo} is not registered: run `gvsd repo add {repo}`"})
    problems += [{key: value for key, value in (("event", item.event), ("path", item.path), ("code", item.code),
                                                ("message", item.message)) if value is not None}
                 for item in members.audit(snapshot.members.values(), snapshot.events)]
    for repo, entry in sorted(snapshot.repos.items()):
        for target in entry["subscriptions"]:
            if target not in snapshot.repos:
                problems.append({"path": datarepo.repo_path(repo), "code": UNREGISTERED,
                                 "message": f"{repo} is subscribed to {target}, which is not registered: "
                                            f"run `gvsd repo add {target}`"})
    for repo, entry in sorted(snapshot.consumes.items()):
        if repo not in snapshot.repos:
            problems.append({"path": consumption.path(repo), "code": UNREGISTERED,
                             "message": f"{repo} declares consumes but is not registered: run `gvsd repo add {repo}`"})
    document: Dict[str, Any] = {"ok": not problems, "problems": problems, "stale": stale}
    if stale and snapshot.synced:
        document["synced"] = snapshot.synced
    return document


def check_lines(document: Mapping[str, Any]) -> List[str]:
    if document["ok"]:
        return ["gvsd: check ok: no problems"]
    lines = [f"gvsd: check found {len(document['problems'])} problem(s)"]
    for problem in document["problems"]:
        where = problem["path"] if "path" in problem else f"event {problem['event']}"
        lines.append(f"  {where}: {problem['code']}: {problem['message']}")
    return lines


UNREGISTERED = "unregistered_repo"
