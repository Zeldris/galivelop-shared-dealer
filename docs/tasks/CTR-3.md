# CTR-3 · La app y las skills, con los Cambios de contrato

## Goal

Que la persona responda a un Cambio de contrato desde la app, y que los agentes declaren, creen, publiquen y se adapten
con las órdenes nuevas. Diseño: [`v0.6.md`](../design/v0.6.md). Va después de `CTR-2`.

## Scope

1. `gvsd-client`: el Canal, sus acciones y `consumers` en el contrato, con fixtures sacadas de la CLI real.
2. Buzón con Conforme y Objetar (con motivo); Detalle con los dos identificadores, el commit del borrador y el estado de
   cada Consumidor. La Notificación del Vigía nombra el Canal. Lo que haga un Consumidor no notifica a
   los demás: hoy `updated` y `last_by` del item son del mensaje entero (revisión de `CTR-2`, parte 1).
3. Skills `gvsd-send` (`consumes scan`, `change`, `publish`) y `gvsd-inbox` (preparar la respuesta leyendo el código,
   `adapt`), en `gvsd/skills/` y en la copia de `.claude/skills/`.

Fuera: crear, publicar y declarar desde la app.

## Acceptance

- [x] Detalle con 1 y con 20 Consumidores, en claro y oscuro, a la anchura mínima.
- [x] Objetar sin motivo no se envía, y un fallo conserva lo escrito.
- [x] Un documento de la 0.5 se lee igual, y una acción desconocida no rompe el Buzón.
- [x] Textos según `docs/marca.md`; skills con las órdenes tal como son en `--help`.
- [x] `h4-skills.md` y `h5-app.md` al día; check completo en verde.

## Files

`app/crates/gvsd-client/`, `app/crates/gvsd-app/`, `gvsd/skills/`, `.claude/skills/gvsd-*/`,
`docs/design/h4-skills.md`, `docs/design/h5-app.md`, `docs/marca.md`, `gvsd/core.py`, `gvsd/inbox.py` y `gvsd/schemas/gvsd.inbox.1.schema.json` (la fecha y el autor del
último evento, por Consumidor), `tests/test_app_fixtures.py`, `tests/test_skills.py` y los tests de lo que se toque en `tests/`

## Change log

- 2026-12-17: creada con el diseño de la v0.6.
- 2026-12-18: partes 1 (gvsd-client, `9893009`) y 3 (skills, `dfe8bf9`) fusionadas; `## Files` ampliado con lo que
  pide el alcance: `gvsd/core.py` y `gvsd/inbox.py` (Buzón por Consumidor), `tests/test_app_fixtures.py` (fixtures
  de cambio) y `tests/test_skills.py` (órdenes de las skills).
- 2026-12-18: parte 2a fusionada (`dd27c4b`): `gvsd/schemas/gvsd.inbox.1.schema.json` a `## Files`, por su `$comment`
  sobre `updated` y `last_by` por Consumidor.
- 2026-12-18: partes 2b (Conforme y Objetar, `d7c810a`) y 2c (Detalle con Consumidores, `dbe307a`) fusionadas; `docs/marca.md` a `## Files`, por la respuesta de un Consumidor y la línea de la Notificación («<Canal> de <Origen>: <título>»).
- 2026-12-18: aceptada. Cierre de ola sin MISSING_ITEMS; cada criterio con su test (`views.rs`, `model.rs`, `fixtures.rs`, `test_skills.py`, `test_inbox.py`); check completo en verde en `dbe307a` y CI en verde en `90acb6a`.
