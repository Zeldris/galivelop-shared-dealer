# ACT-1 · Piezas, archivos de la Entrega y Devolución

## Goal

Que una Petición de activos pueda decir qué Piezas pide, su Entrega qué archivos trae, y el Origen devolverla si no
vale. Diseño: [`v0.5.md`](../design/v0.5.md), «Contratos», «Órdenes» (`deliver`, `return`) y «Compatibilidad».

## Scope

1. Esquemas `gvsd.event/1` y `gvsd.message/1`: `pieces`, `files`, evento `return` y `returns`.
2. Núcleo (`gvsd/core.py`): `return` de `delivered` a `accepted`; la Entrega devuelta deja de ser la vigente. Lo que el
   esquema no pueda decir (clave o ruta repetida, `piece` que no está en la Petición), evento ignorado con su motivo.
3. `send --pieces-file`; `deliver` con `--files`, `--piece`, `--candidate` y `--without`; `return --reason`.
4. Tamaños y `sha256` leídos del commit, en binario (`git.run` decodifica texto: no sirve para un PNG).
5. `show` en texto con Piezas, archivos y Devoluciones; permisos y `check` con el evento nuevo.

Fuera: `gvsd fetch` (`ACT-2`), la app y las skills (`ACT-3`).

## Acceptance

- [ ] El ciclo entero por CLI: `send` con Piezas, `accept`, `deliver` con archivos, `return`, `deliver`, `close`.
- [ ] El `sha256` de un binario con bytes no UTF-8 y `\r\n` es el del archivo.
- [ ] Cada error de `v0.5.md` con su código y su motivo: ruta fuera del commit, enlace, submódulo, puntero de LFS,
  `--files` sin `--commit`, Pieza sin archivo (`missing_piece`) y `--without`.
- [ ] Un `deliver` sin opciones nuevas escribe lo mismo que en la 0.4, y un Repo de datos anterior se lee igual.
- [ ] Con permisos activos, `return` de quien no tiene `sends` da `not_permitted`.
- [ ] `h1-nucleo.md` y `h3-cli.md` al día; check completo en verde.

## Files

`gvsd/schemas/`, `gvsd/core.py`, `gvsd/ops.py`, `gvsd/delivery.py`, `gvsd/git.py`, `gvsd/views.py`, `gvsd/cli.py`,
`tests/`, `docs/design/ddd.md`, `docs/design/h1-nucleo.md`, `docs/design/h3-cli.md`
