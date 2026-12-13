# VIG-2 · Barrido de leves del Vigía y su autostart

## Goal

Limpiar los leves abiertos de `app/crates/gvsd-app/src/vigia.rs` y su autostart que dejaron la revisión y la prueba de VIG-1 y VER-1 (P2 de la retro del 2026-12-12). Para la v0.4 o la versión que elija la persona.

## Scope

Los diez leves de `docs/records/pending.md` (VIG-1/VER-1):
1. `autostart::sync` registra también en macOS: limitar el XDG a `target_os = "linux"`.
2. `"minutes": 0` en `vigia.json` apaga el Vigía y el siguiente guardado cambia la frecuencia sin avisar.
3. `vigia.log` se reescribe entero sin cerrojo.
4. `write_atomic` no reintenta el `rename` en Windows.
5. La espera cuenta ticks de 2 s, no reloj.
6. La ventana no relee `vigia.json` antes de guardar.
7. `window_tick` pierde el foco ganado y el temporizador corre fuera del Buzón.
8. `cargo run` de desarrollo registra `target/debug/gvsd-app` en el autostart.
9. Sin `git` en el PATH el Vigía repite el mismo error en cada vuelta.
10. SIGTERM no deja línea de parada en `vigia.log`.

## Acceptance

- [x] Cada leve arreglado con su test y quitado de `pending.md`.

## Files

`app/crates/gvsd-app/src/strings.rs` (solo `VIGIA_SIGNAL`), `app/crates/gvsd-app/src/vigia.rs`, `app/crates/gvsd-app/src/vigia_run.rs`, `app/crates/gvsd-app/src/autostart.rs`, `app/crates/gvsd-app/src/model.rs`, `app/crates/gvsd-app/src/views.rs`, sus tests, `docs/records/pending.md`, `docs/handoff.md`.

## Change log

- 2026-12-13: `Files` se amplía a `app/crates/gvsd-app/src/vigia_run.rs`, `model.rs` y `views.rs`: el código de los leves 2-7, 9 y 10 está ahí, no en `vigia.rs`.

- 2026-12-13: `app/crates/gvsd-app/src/strings.rs` gana `VIGIA_SIGNAL`, el texto de la línea de parada por señal (leve 10).

## Verification

- `bash tools/cargo.sh fmt --all --check`, `clippy --workspace --all-targets --locked -- -D warnings`, `test --workspace --locked` y `md-links.py`: en verde.
- Cada leve con test nuevo o ajustado (`vigia_run`, `model`, `autostart`). Rojo sin arreglo comprobado solo en el leve 2 (revirtiendo `Some(0) => None`); los demás usan API nueva (`Env`, `retrying`, `sync_xdg`) o no se han vuelto a poner en rojo a mano.
- Sin comprobar en una máquina real: SIGTERM contra el Vigía de la Deck, el reintento en Windows.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
