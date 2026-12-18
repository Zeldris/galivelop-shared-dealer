# CTR-2 · El Canal Cambio de contrato

## Goal

Que el Dueño de un contrato avise de un cambio a todos sus Consumidores con un mensaje, y se vea quién está conforme,
quién objeta y quién se ha adaptado. Diseño: [`v0.6.md`](../design/v0.6.md). Va después de `CTR-1`.

## Scope

1. Esquemas `gvsd.event/1`, `gvsd.message/1`, `gvsd.inbox/1` y `gvsd.list/1`: canal `change`, id `C-…`, eventos `agree`,
   `object`, `publish` y `adapt`, y `reply` con `objection`.
2. Núcleo: estado del mensaje y de cada Consumidor, cierre al adaptarse el último.
3. CLI: `change`, `agree`, `object`, `reply --objection`, `publish`, `adapt`, y `ack`, `close` y `withdraw` en el Canal.
4. Buzón de Dueño y Consumidor, permisos (`denied`, `can_see`), `show` y `list` en texto, y `check`.

## Acceptance

- [x] El ciclo por CLI con dos Consumidores: creado, una Conformidad y una Objeción, contestada, publicado, los dos
  adaptados y cerrado solo; sus declaraciones pasan al identificador nuevo.
- [x] Un cambio compatible no pide nada hasta publicarse, y luego pide adaptarse.
- [x] Cada error de `v0.6.md` con su código y su motivo: `not_owner`, `no_consumers`, `wrong_schema`,
  `missing_response`, `objection_open`, `still_declared`, `not_pushed`.
- [x] `agree`, `object` y publicar con una Objeción mantenida los rechaza el núcleo si el actor es un agente.
- [x] Quien declara el Consumo entre la creación y la publicación entra al publicar.
- [x] Un evento con el reloj atrasado no deshace una publicación.
- [x] Con permisos activos, cada acción y la lectura filtrada, según `v0.6.md`.
- [x] Peticiones, Avisos y Anuncios se comportan igual; `ddd.md`, `h1-nucleo.md` y `h3-cli.md` al día; check completo en
  verde.

## Files

`gvsd/schemas/`, `gvsd/core.py`, `gvsd/ids.py`, `gvsd/inbox.py`, `gvsd/members.py`, `gvsd/ops.py`, `gvsd/delivery.py`,
`gvsd/views.py`, `gvsd/cli.py`, `gvsd/context.py`, `gvsd/change.py`, `gvsd/errors.py`, `tests/`, `docs/design/ddd.md`, `docs/design/h1-nucleo.md`, `docs/design/h3-cli.md`,
`docs/design/v0.6.md`

## Notas para la parte 2c

- `publish`: rechaza con `clock` el que añada Consumidores con un instante no posterior a `Message.updated` (si no,
  `check` daría `not_permitted` a una respuesta legítima del Dueño); mira antes si está retirado (`withdrawn`, no un
  `clock` falso), porque el núcleo ignora la retirada si hay un `publish`; deja fuera al Dueño, como `change`.
- `adapt`: pasa la declaración de `current` a `next` en la misma escritura.
- `publish` incluye a quien se dé de alta antes de publicar aunque declarara antes del `created` (revisión de la 2b).
- `tests-for.py` no elige `test_cli_messages`, `test_cli_delivery`, `test_cli_read` ni `test_cli_members` al tocar
  `cli.py` u `ops.py`: correrlos a mano.

## Change log

- 2026-12-17: creada con el diseño de la v0.6.
- 2026-12-17: tras la parte 1, entran `gvsd/context.py` (no conocía `C-…`) y `gvsd/change.py` (las órdenes nuevas). Un
  `agree`, un `object` o la contestación a una Objeción anteriores al último evento de ese Consumidor los rechaza la CLI
  con motivo `clock`: si no, se perderían sin aviso.
- 2026-12-17: tras la parte 2a, `gvsd.message/1` lleva también con qué se publicó (`without`, `despite`, `reason`), por
  qué se cerró (`closed`) y a qué Objeción contesta cada respuesta (`objection`); entra `v0.6.md` en los archivos.
- 2026-12-17: entra `gvsd/errors.py`: `not_owner`, `no_consumers` y `wrong_schema` faltan en `CODES`.
- 2026-12-17: parte 2b fusionada (`change`, `agree`, `object`, `reply --objection`, `close --person`); tras su revisión, `change` valida commit (7 cifras) y contrato (200 caracteres) antes de la red, y la contestación a una Objeción se rechaza (`clock`) si el Consumidor volvió a objetar entre lecturas.
- 2026-12-17: parte 2c (`publish`, `adapt`): entran `missing_response`, `objection_open` y `still_declared` en `CODES`;
  una Objeción contestada y mantenida sin `--despite-objections` también es `objection_open`; `adapt` sin declaración
  previa añade la nueva, y en un cambio compatible no toca `consumes/`; tests en `tests/test_cli_publish.py`.
- 2026-12-18: aceptación: los ocho criterios tienen test; check completo en verde (966 tests). Los tests de la 2c (`test_cli_publish`, `test_errors`), en rojo sin su arreglo (`red-without-fix.sh --fix-at fa0c0d8`); los de las partes 1, 2a y 2b no se han vuelto a comprobar en rojo.
