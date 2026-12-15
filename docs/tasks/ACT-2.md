# ACT-2 · `gvsd fetch`

## Goal

Que el Origen reciba los archivos de una Entrega con una orden, comprobados. Diseño:
[`v0.5.md`](../design/v0.5.md), «Órdenes» (`fetch`). Va después de `ACT-1`.

## Scope

1. `gvsd fetch <id> --into <carpeta> [--piece <clave>]… [--force] [--json]`, en un módulo propio.
2. Remoto del Destino desde el `origin` del checkout; solo el commit entregado, sin historial.
3. Comprobar todo en una carpeta temporal y escribir después, o no escribir nada.

## Acceptance

- [x] Trae los archivos con sus bytes exactos desde un remoto de prueba, también de una rama que no es la principal.
- [x] No escribe nada si falla algo: `sha256` o tamaño distinto, ruta que sale de `--into` (`..`, absoluta, enlace),
  nombre que Windows no admite, choque de mayúsculas, archivo distinto ya presente sin `--force`.
- [x] Repetirlo no cambia nada; `--force` sustituye; `--piece` trae solo esa Pieza.
- [x] `not_in_repo`, `not_available` y Entrega sin archivos, con su motivo.
- [x] No deja carpetas temporales, tampoco al fallar; ningún test sale a la red.
- [ ] `h3-cli.md` al día; check completo en verde.

## Files

`gvsd/fetch.py` (nuevo), `gvsd/paths.py` (nuevo), `gvsd/cli.py`, `gvsd/delivery.py`, `gvsd/errors.py`, `gvsd/git.py`,
`tests/test_fetch.py` (nuevo), `tests/test_paths.py` (nuevo), `tests/test_cli_delivery.py`, `tests/test_errors.py`,
`tests/test_git.py`, `docs/design/h3-cli.md`, `docs/design/v0.5.md`

## Change log

- 2026-12-15: creada con el diseño de la v0.5 ([`v0.5.md`](../design/v0.5.md)).
- 2026-12-15: hecha y revisada. La revisión movió la comprobación de rutas a `gvsd/paths.py`: `deliver` rechaza ya con
  `usage` lo que `fetch` no podría escribir. «Files», al día con lo que se tocó (`gvsd/home.py` no hizo falta).
