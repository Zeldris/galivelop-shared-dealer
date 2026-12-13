# EQP-2 · CLI de Equipos

## Goal

Comandos y aplicación de los permisos en la CLI.

## Scope

`gvsd members add|remove|list|set` con `--json`; `not_permitted` al escribir; lectura filtrada (`inbox`, `list`, `show`); `no_email`; el primer `members add` activa permisos.

## Acceptance

- [x] Dos correos de prueba ven y hacen solo lo suyo; el motivo del rechazo se comprueba en los tests.

## Files

`gvsd/cli.py`, `gvsd/ops.py`, `gvsd/members.py`, `gvsd/errors.py`, `gvsd/datarepo.py`, `docs/design/h3-cli.md`, `tests/`

## Change log

- 2026-12-13: creada con el diseño de la v0.4 ([`v0.4.md`](../design/v0.4.md)); sin empezar.
- 2026-12-13: hecha (`gvsd/ops.py` lleva `authorize`, `restrict` y `members_change`): `members add|set|remove|list`, `not_permitted`/`no_email` al escribir, lectura filtrada (`ops.restrict`, `members.can_see`), `actor.email` en los eventos; `tests/test_cli_members.py`; regla en [`h3-cli.md`](../design/h3-cli.md) «Equipos». Archivos reales: `gvsd/ops.py`, `gvsd/members.py`, `gvsd/errors.py`.
