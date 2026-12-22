# ALL-1 · `gvsd inbox --all` y el Vigía en segundos

## Goal

Que la ronda del Vigía con todos los Repos tarde segundos y no ~2 min: un solo `gvsd inbox --all` en lugar de uno por
Repo ([`v0.8.md`](../design/v0.8.md), decisión 1, Q-135).

## Scope

`gvsd inbox --all`: un proceso, un fetch del Repo de datos y las etiquetas de los Repos esperados en paralelo (cada una
con su tiempo límite); documento nuevo `gvsd.inboxes/1`, un `gvsd.inbox/1` por Repo de `repo list`; solo lectura
(`--all` con `--ack` es `usage`). `gvsd.inbox/1` no cambia. El cliente (`gvsd-client`) gana `inboxes()`; el Vigía
y la app lo usan. Leves del Vigía de `docs/records/pending.md` (Q-131): «Revisión VIG-1», «Revisión VIG-2» y
«Prueba VIG-1». Fuera: Retraso y Esperas (RET-1, ESP-1).

## Acceptance

- [x] `gvsd inbox --all --json` valida contra `gvsd.inboxes/1` y da, por Repo, lo mismo que `gvsd inbox --repo`.
- [x] Un solo fetch del Repo de datos por llamada (test con git contado) y etiquetas de varios Repos en paralelo.
- [x] `--all --ack` falla con `usage` y su motivo.
- [ ] El Vigía hace una sola llamada por ronda; medido en la Deck con todos los Repos: segundos (lo mide la persona).
- [x] Leves del Vigía cerrados o, si no se cierran, apuntados con el motivo.
- [x] Revisión del bloque.

## Files

`gvsd/cli.py`, `gvsd/inbox.py`, `gvsd/versions.py`, `gvsd/views.py`, `gvsd/schemas/gvsd.inboxes.1.schema.json`,
`app/crates/gvsd-client/src/launcher.rs`, `app/crates/gvsd-client/src/contract.rs`,
`app/crates/gvsd-client/tests/launcher.rs`, `app/crates/gvsd-client/tests/fixtures.rs`,
`app/crates/gvsd-app/src/vigia_run.rs`, `app/crates/gvsd-app/src/vigia.rs`, `app/crates/gvsd-app/src/model.rs`,
`docs/design/h3-cli.md`, `docs/records/pending.md`, `tests/test_inbox.py`, `tests/test_versions.py`,
`tests/test_cli_read.py`, `tests/test_schemas.py`, `gvsd/git.py`, `tests/test_git.py`,
`app/crates/gvsd-client/src/lib.rs`, `app/crates/gvsd-app/tests/views.rs`, `tests/test_app_fixtures.py`,
`app/crates/gvsd-client/tests/fixtures/inboxes.json`, `app/crates/gvsd-app/src/strings.rs`,
`app/crates/gvsd-app/src/lib.rs`, `app/crates/gvsd-app/src/autostart.rs`, `app/crates/gvsd-setup/src/home.rs`,
`app/crates/gvsd-setup/tests/setup.rs`, `docs/design/h5-app.md`, `docs/design/v0.3.md`

## Change log

- 2026-12-22: entran `gvsd/git.py` y `tests/test_git.py` (interrumpir las etiquetas en paralelo dejaba procesos `git`
  huérfanos), `app/crates/gvsd-client/src/lib.rs` y `app/crates/gvsd-app/tests/views.rs` (reexportar `Inboxes` y el
  doble del trait) y la muestra `inboxes.json` con `tests/test_app_fixtures.py`.
- 2026-12-22: entra `app/crates/gvsd-app/src/strings.rs` (líneas del registro del Vigía); en `views.rs` se arregla un
  test inestable que cortaba la subida: hacía scroll mientras el Detalle se recargaba.
- 2026-12-22: entran, por los leves del Vigía, `home.rs` y `setup.rs` de `gvsd-setup` (`GVSD_HOME` con `..`),
  `autostart.rs` (macOS) y `docs/design/v0.3.md`; y, por la ventana, `gvsd-app/src/lib.rs` (frecuencia editada a mano)
  y `docs/design/h5-app.md` (la orden que carga el Buzón).

## Verification

Check completo del proyecto; la ronda en la Deck, medida por la persona.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
