"""Quién actúa y de qué se habla: el Repo que actúa, nombrar Repos y mensajes, `actor` (`docs/design/h3-cli.md`).

Casi todo son funciones puras sobre texto o sobre lo que ya leyó el núcleo; solo `acting_reference` mira el `origin`
de la carpeta actual.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, Mapping, Optional
from urllib.parse import urlsplit

from gvsd import core, home as homes, ids
from gvsd.errors import GvsdError

DEFAULT_VIA = "gvsd-cli"
VIA_VARIABLE = "GVSD_VIA"
REPO = re.compile(r"[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*")
_URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
# `[usuario@]host:ruta`, como lo distingue `home`: con una `/` antes de `:` (o un host de una letra, una unidad de
# Windows) es una ruta local.
_SCP = re.compile(r"(?:[^/\\:]+@)?(?:\[[^\]]*\]|[^/\\:]{2,}):(?P<path>.*)", re.DOTALL)
_LETTERS = {"P": "request", "A": "notice", "N": "announcement", "C": "change", "R": "proposal"}
_SUFFIX = re.compile(r"[0-9A-Za-z]{6}")
_SHORT_ID = re.compile(r"(?P<letter>[PANCR])-(?P<suffix>[0-9A-Za-z]{6})", re.IGNORECASE)
_ULID = re.compile(ids.ULID_PATTERN, re.ASCII)
NO_ORIGIN = ("cannot tell which repo is acting: the current folder has no git origin that names an owner/name repo; "
             "pass --repo owner/name (or its short name)")


# --- el Repo que actúa ---

def repo_of_origin(origin: Optional[str]) -> str:
    """El `owner/nombre` en minúsculas de un `origin`: los dos últimos componentes de su ruta, sin `.git`.

    Sin `origin`, o con uno local o `file://`, o sin dos componentes: `not_in_repo`.
    """
    path = _path_of(origin) if origin else None
    parts = [part for part in path.split("/") if part] if path else []
    if len(parts) >= 2:
        owner, name = parts[-2].lower(), parts[-1].lower()
        name = name[:-4] if name.endswith(".git") else name
        if REPO.fullmatch(f"{owner}/{name}"):
            return f"{owner}/{name}"
    raise GvsdError("not_in_repo", NO_ORIGIN)


def _path_of(origin: str) -> Optional[str]:
    if _URL.match(origin):
        try:
            parts = urlsplit(origin)
        except ValueError:
            return None
        return parts.path if parts.netloc and parts.scheme.lower() != "file" else None
    found = _SCP.fullmatch(origin)
    return found["path"] if found else None


def acting_reference(option: Optional[str], cwd: str | os.PathLike) -> str:
    """El Repo que actúa tal como se dio: `--repo`, o el `owner/nombre` del `origin` de `cwd`.

    Un nombre corto solo se resuelve con las altas en la mano (`resolve_repo`).
    """
    if option is not None:
        if not option.strip():
            raise GvsdError("usage", "--repo is empty")
        return option.strip()
    return repo_of_origin(homes.origin_url(cwd))


def parse_repo(text: str) -> str:
    """`owner/nombre` en minúsculas (Q-28), sin `.git` (como el del `origin`); otra cosa, `usage`."""
    name = text.strip().lower()
    name = name[:-4] if name.endswith(".git") else name
    if not REPO.fullmatch(name):
        raise GvsdError("usage", f"not a repo name (expected owner/name): {text!r}")
    return name


def resolve_repo(reference: str, repos: Mapping[str, Mapping[str, Any]]) -> str:
    """`owner/nombre` (a minúsculas) o el nombre corto de un Repo dado de alta -> su `owner/nombre`.

    Un `owner/nombre` no tiene que estar dado de alta: eso lo comprueba quien escribe. Un corto desconocido, `unknown_repo`.
    """
    text = reference.strip()
    if "/" in text:
        return parse_repo(text)
    for repo, document in repos.items():
        if document["short"] == text.lower():
            return repo
    known = ", ".join(sorted(document["short"] for document in repos.values())) or "none"
    raise GvsdError("unknown_repo", f"no repo has the short name {text!r} (registered: {known}); use owner/name "
                                    f"or register it with `gvsd repo add owner/name`")


# --- mensajes ---

def resolve_message(text: str, result: core.Result) -> core.Message:
    """El mensaje que nombra `text`: el ULID entero, el id corto (`P-7f3a2c`, con la letra del Canal) o sus 6 caracteres.

    No distingue mayúsculas. Sin mensaje, `unknown_message`; con varios, `ambiguous_id` con sus ids enteros.
    """
    given = text.strip()
    if _ULID.fullmatch(given.upper()):
        message = result.messages.get(given.upper())
        if message is None:
            raise GvsdError("unknown_message", f"no message has the id {given.upper()}")
        return message
    short = _SHORT_ID.fullmatch(given)
    if short:
        channel, suffix = _LETTERS[short["letter"].upper()], short["suffix"].lower()
    elif _SUFFIX.fullmatch(given):
        channel, suffix = None, given.lower()
    else:
        raise GvsdError("usage", f"not a message id (expected the full id, P-xxxxxx or its 6 characters): {text!r}")
    found = [m for m in result.messages.values() if m.id[-6:].lower() == suffix]
    matching = [m for m in found if channel is None or m.channel == channel]
    if len(matching) == 1:
        return matching[0]
    if matching:
        listing = ", ".join(f"{m.id} ({ids.short_id(m.channel, m.id)})" for m in sorted(matching, key=lambda m: m.id))
        raise GvsdError("ambiguous_id", f"{text!r} names {len(matching)} messages: {listing}; use the full id")
    if found:
        hint = ", ".join(ids.short_id(m.channel, m.id) for m in found)
        raise GvsdError("unknown_message", f"no message has the id {text!r}: the channel letter does not match "
                                           f"(did you mean {hint}?)")
    raise GvsdError("unknown_message", f"no message has the id {text!r}")


# --- actor ---

def resolve_via(option: Optional[str], env: Optional[Mapping[str, str]] = None) -> str:
    """`--via`, o `GVSD_VIA`, o `gvsd-cli`."""
    if option is not None:
        if not option.strip():
            raise GvsdError("usage", "--via is empty")
        return option.strip()
    env = os.environ if env is None else env
    return env.get(VIA_VARIABLE, "").strip() or DEFAULT_VIA


def actor(kind: str, via: str) -> Dict[str, str]:
    """El `actor` de un evento."""
    if kind not in ("agent", "person"):
        raise ValueError(f"unknown actor kind: {kind!r}")
    return {"kind": kind, "via": via}
