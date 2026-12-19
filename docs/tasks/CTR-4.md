# CTR-4 · Barrido de leves de views.rs

## Goal

Cerrar los diez leves abiertos de `app/crates/gvsd-app/src/views.rs` y sus tests, el archivo con más leves de
[`pending.md`](../records/pending.md). Viene de la retro de la v0.6 (R1, Q-119); va en la v0.7.

## Scope

Cada leve, por su texto en `docs/records/pending.md` (se busca con `grep -n`, la línea cambia):

1. `save_error` solo se pinta en ReposView y `choose_repo` salta al Buzón (H5 B3).
2. `channel_values`/`status_values` repiten a mano listas del contrato: sacarlas de los enums de
   `gvsd_client::contract` (H5 B3).
3. «sin actualizar» y error solo probados en el Buzón; faltan Repos, Mensajes y Detalle (H5 B3).
4. En el Detalle se ilumina siempre la pestaña Mensajes aunque se abriera desde el Buzón (H5 B3).
5. El aviso de la acción en el Detalle va fuera del scroll y `content_height` no resta su alto (H5 B4).
6. Faltan tests de Responder desactivado con texto vacío y de la retirada desde `open`, `waiting` y de un Aviso (H5 B4).
7. La prueba contra el portal real (`mod portal_theme`) pasa también sin portal (MARCA-1).
8. `set_theme` rellena `save_error` con «No se pudo recordar el Repo elegido» (revisión VIG-2).
9. El test de ruta larga a la anchura mínima solo comprueba la del archivo (ACT-3).
10. Con 20 Consumidores ningún test prueba que el último se alcance desplazando el Detalle (CTR-3).

Fuera: los leves de `views.rs` que piden el `gvsd` real o rutas temporales de otros crates (H5 B4 escrituras, LEV-1).

## Acceptance

- [x] Cada uno de los diez, arreglado con su test (en rojo sin el arreglo) o, si no aplica, con el porqué en el Change log.
- [x] Sus entradas, fuera de `docs/records/pending.md`.
- [x] Check completo en verde.

## Files

`app/crates/gvsd-app/src/views.rs`, `app/crates/gvsd-app/src/model.rs`, `app/crates/gvsd-app/src/strings.rs`,
`app/crates/gvsd-app/src/layout.rs`, `app/crates/gvsd-client/src/contract.rs`, `app/crates/gvsd-app/src/lib.rs`, `app/crates/gvsd-app/tests/views.rs`, `docs/records/pending.md`,
`docs/tasks/CTR-4.md`, `docs/handoff.md`

## Change log

- 2026-12-19: creada por la retro de la v0.6 (R1, Q-119: los diez leves).
- 2026-12-19: leves 1 a 5. (1) `SaveNotice` (`lib.rs`, bajo la barra, en todas las vistas) sustituye al aviso de Repos y Ajustes. (2) `channel_values` no tenía `change`: añadido y test; las listas siguen a mano porque `wire_enum!` (`gvsd-client/contract.rs`, fuera de Files) no expone sus variantes: un test con `match` exhaustivo avisa si el contrato crece. (3) Tests de «sin actualizar» en Repos, Mensajes y Detalle y de error en Mensajes y Detalle; el error en Repos no aplica: un `repo list` roto abre Preparación. (4) `Bar` ilumina `Model::back()`. (5) La respuesta de la acción entra en el scroll del Detalle.
- 2026-12-19: leves 6 a 10 y cierre del 2. (2) `wire_enum!` expone `VALUES` (los textos de las variantes) y `channel_values`/`status_values` salen de él; el test centinela se sustituye por uno del contrato (`VALUES` sin `Other`) y otro de los filtros. (6) Tests de Retirar desde `open`, `waiting` y de un Aviso, y de Responder con texto vacío o en blanco (de cobertura: el código ya era correcto). (7) La prueba del portal real exige Claro u Oscuro con `GVSD_REAL_PORTAL=1` (sesión con portal); sin ella pasa como antes, porque un portal ausente es legítimo; el filtro tiene su test. (8) `not_remembered` dice «lo elegido (Repo o tema)». (9) El test mide también la ruta dentro de los detalles de la Pieza. (10) Test que desplaza el Detalle de 20 Consumidores hasta el último (de cobertura).

## Verification

- Leves 1 a 5: tests nuevos en `tests/views.rs` y `views.rs`; sin los cambios de `src/`, fallan los de 1, 4 y 5 (comprobado con stash; el de 2 es evidente, falta `change`; el de 3 es de cobertura y pasa también sin cambios).
- Leves 6 a 10: sin los cambios de `src/` (stash de `gvsd-app/src` y `gvsd-client/src`) solo falla el test del 8; los de 2 (no compila sin `VALUES`), 6, 7, 9 y 10 son de cobertura o prueban código del propio test.
- fmt, clippy y test de Rust en verde.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
