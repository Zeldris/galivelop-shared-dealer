# DSK-1 · Menos disco en las compilaciones de la app

## Goal

Que `app/target` no llene el disco de la Steam Deck: llegó a 23 GB, y cada worktree de agente que compiló, a 3-5 GB
(Petición `P-3h4zc1` de galivelop-marketplace, aceptada por la persona el 2026-12-16; para la v0.6).

## Scope

1. Menos información de depuración en el perfil `dev` de `app/Cargo.toml`, midiendo `app/target` antes y después.
2. `docs/build.md` dice cómo y cuándo limpiar `app/target` (al cerrar un PR).

Fuera: un `CARGO_TARGET_DIR` común para los worktrees. Los binarios de test guardan la ruta del worktree donde se
compilaron y fallan cuando se borra (2026-12-11). Los worktrees ya fusionados se borraron el 2026-12-16.

## Acceptance

- [x] Tamaño de `app/target` tras clippy y test desde cero (`du -sh`, worktree propio): **antes 5,4 GB, después 2,4 GB** con
  `[profile.dev] debug = "line-tables-only"` y `[profile.dev.package."*"] debug = false` (`opt-level` y `release` intactos).
- [x] Un fallo de test sigue enseñando archivo y línea: con un test temporal (no subido), `assert_eq!` y un índice fuera de
  rango dan `crates/gvsd-client/tests/zz_tmp.rs:3:19` y, con `RUST_BACKTRACE=1`, `at ./tests/zz_tmp.rs:1:49` en el backtrace.
- [x] El check completo en verde (el `pre-push` de `153313b`, 2026-12-17).
- [x] `gvsd deliver P-3h4zc1 --commit bd84c95`, con el commit ya subido (2026-12-17).

## Files

`app/Cargo.toml`, `docs/build.md`

## Change log
