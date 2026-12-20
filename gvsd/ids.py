"""Identificadores e instantes: ULID (Crockford base32), id corto y instante UTC con milisegundos."""

from __future__ import annotations

import re
import secrets
import time
from datetime import datetime, timezone

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
# El de `ulid` en los esquemas gvsd.*; tests/test_schemas.py exige que sean iguales.
ULID_PATTERN = "^[0-7][0-9A-HJKMNP-TV-Z]{25}$"
MAX_INSTANT_MS = 253402300800000  # 10000-01-01T00:00:00Z: el año de 4 cifras acaba antes
_LETTERS = {"request": "P", "notice": "A", "announcement": "N", "change": "C", "proposal": "R"}


def new_ulid(now_ms: int | None = None) -> str:
    """ULID de 26 caracteres: 48 bits de milisegundos y 80 aleatorios (`secrets`)."""
    if now_ms is None:
        now_ms = time.time_ns() // 1_000_000
    if not 0 <= now_ms < 1 << 48:
        raise ValueError(f"milliseconds out of 48 bits: {now_ms}")
    value = (now_ms << 80) | secrets.randbits(80)
    return "".join(ALPHABET[(value >> shift) & 31] for shift in range(125, -1, -5))


def ulid_time_ms(ulid: str) -> int:
    """Los milisegundos de un ULID."""
    if not isinstance(ulid, str) or not re.fullmatch(ULID_PATTERN, ulid, flags=re.ASCII):
        raise ValueError(f"not a ULID: {ulid!r}")
    value = 0
    for c in ulid[:10]:
        value = value * 32 + ALPHABET.index(c)
    return value


def short_id(channel: str, ulid: str) -> str:
    """`P-7f3a2c`: letra del Canal y los 6 últimos caracteres del ULID en minúsculas."""
    if channel not in _LETTERS:
        raise ValueError(f"unknown channel: {channel!r}")
    ulid_time_ms(ulid)
    return f"{_LETTERS[channel]}-{ulid[-6:].lower()}"


def format_instant(ms: int) -> str:
    """`2026-12-05T15:32:07.123Z`."""
    if not 0 <= ms < MAX_INSTANT_MS:
        raise ValueError(f"instant out of range (0 to {MAX_INSTANT_MS - 1} ms): {ms}")
    moment = datetime.fromtimestamp(ms // 1000, tz=timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + f".{ms % 1000:03d}Z"


def now_instant() -> str:
    return format_instant(time.time_ns() // 1_000_000)
