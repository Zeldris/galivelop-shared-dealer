# APP-5 · La app enseña Retrasos, Esperas de mensaje y `doctor`

## Goal

Que lo de la v0.8 se vea en la app y no solo en la CLI ([`v0.8.md`](../design/v0.8.md), decisiones 4 a 8, Q-141 y
Q-142).

## Scope

Buzón de la app: marca de Retraso (Plazo vencido o sin moverse, desde cuándo) y Espera de mensaje (a qué mensaje
espera y, si cayó, por qué); el Plazo en el detalle. Ajustes: resultado de `gvsd doctor --json` con la orden de cada
fallo. Vigía: una Notificación cuando un mensaje entra en Retraso, una vez por mensaje y tipo, agrupada con las demás
de la ronda. Textos en español y en inglés según la app. Fuera: crear o cambiar Plazos y Esperas desde la app (v0.9).

## Acceptance

- [ ] Vistas con un Buzón de ejemplo con Retraso `overdue`, `idle` y una Espera de mensaje (tests de `views`).
- [ ] La Notificación de Retraso sale una sola vez por mensaje y tipo (test del Vigía con fuente falsa).
- [ ] Ajustes enseña `doctor` con un `fail` y su orden.
- [ ] Captura de la app en la Deck con una Petición vencida y una en espera (lo mira la persona).
- [ ] Revisión del bloque.

## Files

`app/crates/gvsd-client/src/contract.rs`, `app/crates/gvsd-client/src/launcher.rs`,
`app/crates/gvsd-client/tests/fixtures.rs`, `app/crates/gvsd-app/src/model.rs`, `app/crates/gvsd-app/src/views.rs`,
`app/crates/gvsd-app/src/strings.rs`, `app/crates/gvsd-app/src/state.rs`, `app/crates/gvsd-app/src/vigia.rs`,
`app/crates/gvsd-app/src/vigia_run.rs`, `app/crates/gvsd-app/tests/views.rs`, `docs/marca.md`

## Change log

## Verification

Check completo del proyecto; capturas en la Deck.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
