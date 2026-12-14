"""Los esquemas de GVSDealer (`gvsd/schemas/`, namespace `gvsd` de gart) y su validación con el gart vendorizado."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from gart import Registry, format_error

FOLDER = Path(__file__).parent / "schemas"
_registry: Registry | None = None


def registry() -> Registry:
    global _registry
    if _registry is None:
        _registry = Registry(FOLDER, owner="gvsd")
    return _registry


def validate(document: Any) -> list[str]:
    """Los motivos (texto en inglés de gart) por los que `document` no cumple el esquema de su `kind`; `[]` si cumple."""
    if not isinstance(document, dict):
        return ["/: the document must be an object"]
    kind = document.get("kind")
    if kind is None:
        return ['/: missing "kind"']
    if not isinstance(kind, str) or kind not in registry().kinds():
        return [f"/kind: unknown kind {kind!r}"]
    try:
        return [format_error(e, "en") for e in registry().validate(document, kind)]
    except (TypeError, RecursionError) as exc:
        return [f"/: the document cannot be validated ({type(exc).__name__}: {exc})"]
