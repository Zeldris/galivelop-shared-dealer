"""Catalog of the stable codes in Spanish and English, and `format_error` (gart-H6, DDD invariant 5).

`gart/locales/<lang>.json` are flat `{key: text}` objects with `str.format` markers. Keys: `schema.<code>` for every
`schema.CODES` entry, the `.code` itself for `canon.*`, `kind_id.*` and `migrate.*`, and `cli.*` for the CLI.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from gart.canon import CanonError
from gart.kind_id import KindIdError
from gart.migrate import MigrationError

LANGS = ("es", "en")
_DIR = Path(__file__).parent / "locales"


class _Missing(dict):
    """`format_map` source: a marker with no param stays as `{name}`."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


@lru_cache(maxsize=None)
def _catalog(lang: str) -> dict[str, str]:
    return json.loads((_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def default_lang() -> str:
    """`GART_LANG`, else the first of `LC_ALL`, `LC_MESSAGES`, `LANG` that is set (`es...` is `es`); `en` otherwise."""
    forced = os.environ.get("GART_LANG", "").lower()
    if forced in LANGS:
        return forced
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "")
        if value:
            return "es" if value.lower().startswith("es") else "en"
    return "en"


def t(key: str, /, lang: str | None = None, **params: Any) -> str:
    """The text of `key` in `lang` (default `default_lang()`), formatted with `params`.

    A key missing in `lang` falls back to `en`; missing there too, the key itself is the text. Params that do not
    fit the markers never raise: markers without a param stay as `{name}`.
    """
    lang = lang if lang in LANGS else default_lang()
    template = _catalog(lang).get(key)
    if template is None:
        template = _catalog("en").get(key)
    if template is None:
        return key
    try:
        return template.format_map(_Missing(params))
    except (IndexError, ValueError, AttributeError, TypeError):
        return template


def format_error(err: Any, lang: str | None = None) -> str:
    """The text of a `ValidationError`, `CanonError`, `KindIdError` or `MigrationError` in `lang`."""
    params = dict(getattr(err, "params", None) or {})
    if isinstance(err, MigrationError):
        params.setdefault("step", err.step or "")
        return t(err.code, lang, **params)
    if isinstance(err, KindIdError):
        params.setdefault("text", repr(err.text))
        return t(err.code, lang, **params)
    if isinstance(err, CanonError):
        # Parse errors have no location (`path` ""): "/" would name the root key "", so no prefix then.
        text = t(err.code, lang, **params)
        return f"{err.path}: {text}" if err.path else text
    params["path"] = err.path or "/"
    return t("schema." + err.code, lang, **params)
