"""Errores de gvsd: un `code` estable (para `--json`) y un mensaje para la persona."""

from __future__ import annotations

CODES = frozenset({
    "no_data_repo", "no_remote", "not_a_data_repo", "public_repo", "privacy_unknown",
    "network", "push_rejected", "locked", "bad_write", "git",
    "usage", "internal",  # solo la CLI: argumentos mal dados y fallo no previsto
})


class GvsdError(Exception):
    """Un fallo de gvsd, con un `code` de `CODES`."""

    def __init__(self, code: str, message: str) -> None:
        if code not in CODES and not isinstance(self, Refused):
            raise ValueError(f"unknown error code: {code!r}")
        super().__init__(message)
        self.code = code
        self.message = message


class Refused(GvsdError):
    """La operación de una escritura no vale sobre el estado leído; `code` es el de quien la lanza."""
