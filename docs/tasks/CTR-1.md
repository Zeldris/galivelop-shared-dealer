# CTR-1 · Consumos declarados

## Goal

Que cada Repo diga en el Repo de datos qué contratos consume, con una orden que los busque en su checkout. Diseño:
[`v0.6.md`](../design/v0.6.md), «Contratos» (`gvsd.consumes/1`) y «Órdenes» (`consumes`).

## Scope

1. Esquema `gvsd.consumes/1` y su lectura en la capa del Repo de datos (`consumes/<owner>__<nombre>.json`).
2. `gvsd consumes add`, `remove` y `list [--contract]`, con `--json` y los permisos de `subscribe`.
3. `gvsd consumes scan`: solo lectura, con los namespaces de `gart/namespaces.json` que no son del propio Repo.

Fuera: el Canal (`CTR-2`), la app y las skills (`CTR-3`).

## Acceptance

- [x] `scan` encuentra una copia del esquema y una constante, no propone lo que solo sale en `.md`, y no da falsos con
  `w3.org/2000`, los namespaces propios, `gart/` ni binarios; enseña lo declarado que ya no está.
- [x] Declarar dos veces lo mismo no escribe nada; dos máquinas a la vez conservan las dos declaraciones.
- [x] Un archivo de `consumes/` ilegible sale en `check` y no impide leer lo demás.
- [x] Con permisos activos, quien no tiene `receives` ni `sends` sobre el Repo recibe `not_permitted`.
- [x] Un Repo de datos sin `consumes/` se lee igual; `h2-repo-datos.md` y `h3-cli.md` al día; check completo en verde.

## Files

`gvsd/schemas/`, `gvsd/datarepo.py`, `gvsd/consumes.py`, `gvsd/ops.py`, `gvsd/views.py`, `gvsd/cli.py`, `gvsd/git.py`,
`tests/`, `docs/design/h2-repo-datos.md`, `docs/design/h3-cli.md`

## Change log

- 2026-12-17: creada con el diseño de la v0.6.
