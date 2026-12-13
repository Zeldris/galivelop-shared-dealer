# EQP-1 · Núcleo de Equipos

## Goal

Esquema de Miembro, correo en cada evento y cálculo de los Permisos vigentes.

## Scope

1. `gvsd/schemas/gvsd.member.1.schema.json` y `actor.email` opcional en `gvsd.event/1`. 2. Permisos vigentes en un instante (puro, sin disco). 3. `check` informa de eventos fuera de permisos y de cambios de `members/` sin admin. 4. Sin `members/`, todo igual; test que lee datos de la v0.3.

## Acceptance

- [x] Tests nuevos fallan sin el arreglo; datos anteriores se leen igual.

## Files

`gvsd/` (núcleo y esquemas), `tests/`, `docs/design/h1-nucleo.md`, `docs/design/v0.4.md`

## Change log

- 2026-12-13: creada con el diseño de la v0.4 ([`v0.4.md`](../design/v0.4.md)); sin empezar.
- 2026-12-13: hecha: `gvsd.member/1` con historial, `actor.email` opcional, `gvsd/members.py` (puro), lectura de `members/` en `datarepo` y `check` con `not_admin`, `not_permitted` y `no_email`; `tests/test_members.py` y casos en `test_cli_read`/`test_datarepo` (rojos sin el arreglo). Sin `members/` todo igual (`test_clean_repo_is_ok`). La CLI y el filtro de lectura son `EQP-2`.
