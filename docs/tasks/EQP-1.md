# EQP-1 · Núcleo de Equipos

## Goal

Esquema de Miembro, correo en cada evento y cálculo de los Permisos vigentes.

## Scope

1. `gvsd/schemas/gvsd.member.1.schema.json` y `actor.email` opcional en `gvsd.event/1`. 2. Permisos vigentes en un instante (puro, sin disco). 3. `check` informa de eventos fuera de permisos y de cambios de `members/` sin admin. 4. Sin `members/`, todo igual; test que lee datos de la v0.3.

## Acceptance

- [ ] Tests nuevos fallan sin el arreglo; datos anteriores se leen igual.

## Files

`gvsd/` (núcleo y esquemas), `tests/`

## Change log

- 2026-12-13: creada con el diseño de la v0.4 ([`v0.4.md`](../design/v0.4.md)); sin empezar.
