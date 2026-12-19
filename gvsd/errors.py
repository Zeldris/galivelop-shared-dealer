"""Errores de gvsd: un `code` estable (para `--json`) y un mensaje para la persona."""

from __future__ import annotations

CODES = frozenset({
    "no_data_repo", "no_remote", "not_a_data_repo", "public_repo", "privacy_unknown",
    "network", "push_rejected", "locked", "bad_write", "git",
    "usage", "internal",  # solo la CLI: argumentos mal dados y fallo no previsto
    # H3 (`docs/design/h3-cli.md`): nombrar Repos y mensajes, y lo que la CLI rechaza antes de escribir.
    "unknown_repo", "unknown_message", "ambiguous_id", "not_allowed", "not_pushed", "not_in_repo", "duplicate",
    # H4 (`docs/design/h4-skills.md`): `skills install` no pisa una skill que no escribió gvsd.
    "conflict",
    # H3 / v0.4 (`docs/design/v0.4.md`): Equipos. `not_admin` es solo un código de `check`.
    "not_permitted", "no_email", "unknown_member",
    # v0.5 (`docs/design/v0.5.md`): una Entrega sin archivo para alguna Pieza de la Petición.
    "missing_piece",
    # v0.5, `fetch`: archivos que no se pueden traer, que no son los entregados, que pisarían otros o con una ruta peligrosa.
    "not_available", "checksum", "exists", "unsafe_path",
    # v0.6, `change` (`docs/design/v0.6.md`): contrato de otro Repo, nadie a quien avisar, `$id` del borrador equivocado.
    "not_owner", "no_consumers", "wrong_schema",
    # v0.6, `publish` y `adapt`: respuestas que faltan, Objeción sin contestar o mantenida, aún declarado al dejarlo.
    "missing_response", "objection_open", "still_declared",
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
