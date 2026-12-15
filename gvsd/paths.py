"""Qué rutas puede llevar una Entrega: las que se pueden escribir en cualquier plataforma (`docs/design/h3-cli.md`).

`deliver` las comprueba antes de escribir el evento y `fetch` otra vez al recibirlas: un evento puede venir de otro
cliente.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, Optional, Sequence

from gvsd.errors import GvsdError

_BAD_CHARACTERS = set('<>:"|?*\\')
_RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])", re.IGNORECASE)


def check_paths(paths: Sequence[str], code: str = "unsafe_path") -> None:
    """Falla con `code` si alguna ruta entregada no puede escribirse en cualquier plataforma, o si dos chocan."""
    for path in paths:
        reason = _unsafe(path)
        if reason:
            raise GvsdError(code, f"the delivered path {path!r} is not safe to write: {reason}")
    files: Dict[str, str] = {}
    for path in paths:
        other = files.setdefault(folded(path), path)
        if other is not path:
            raise GvsdError(code, f"the delivered paths {other!r} and {path!r} are the same file where case "
                                  f"or Unicode form do not count")
    for path in paths:
        parts = path.split("/")
        for depth in range(1, len(parts)):
            other = files.get(folded("/".join(parts[:depth])))
            if other is not None:
                raise GvsdError(code, f"the delivered path {other!r} is a file and {path!r} needs a folder "
                                  f"with that name")


def folded(text: str) -> str:
    """El texto de modo que dos rutas que son la misma sin contar mayúsculas ni forma Unicode salgan iguales."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text).casefold())


def _unsafe(path: str) -> Optional[str]:
    """Por qué no se puede escribir una ruta entregada, o `None`."""
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return "it is not valid Unicode"
    for segment in path.split("/"):
        if segment in ("", ".", ".."):
            return "it must be relative, with no empty, . or .. segments"
        bad = [c for c in segment if c in _BAD_CHARACTERS or unicodedata.category(c) == "Cc"]
        if bad:
            return f"it has the character {bad[0]!r}"
        if segment[-1] in ". ":
            return f"{segment!r} ends in a dot or a space"
        if _RESERVED.fullmatch(segment.split(".")[0].rstrip(" ")):
            return f"{segment!r} is a reserved name in Windows"
        # Lo que macOS ignora en un nombre (caracteres de formato) y el nombre corto que Windows da a `.git`.
        plain = "".join(c for c in segment if unicodedata.category(c) != "Cf").casefold()
        if plain in (".git", "git~1"):
            return f"{segment!r} is the folder of git"
    return None
