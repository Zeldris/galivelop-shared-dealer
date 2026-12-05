"""Presentación de la CLI: los documentos `--json` y las líneas de texto de las órdenes (`docs/design/h3-cli.md`).

Son funciones puras sobre lo que ya calcularon `ops` y el Repo de datos; no tocan git ni el disco.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping

from gvsd.datarepo import WriteResult

_SHORT_COMMIT = 7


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
    if outcome["event"] == "created":
        what = "notice" if outcome["channel"] == "notice" else "request"
        return f"gvsd: {short} {what} sent to {outcome['to']} (now {status}, commit {commit})"
    return f"gvsd: {short} {outcome['event']} written (now {status}, commit {commit})"
