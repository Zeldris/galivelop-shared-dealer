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

- [ ] Cada uno de los diez, arreglado con su test (en rojo sin el arreglo) o, si no aplica, con el porqué en el Change log.
- [ ] Sus entradas, fuera de `docs/records/pending.md`.
- [ ] Check completo en verde.

## Files

`app/crates/gvsd-app/src/views.rs`, `app/crates/gvsd-app/src/model.rs`, `app/crates/gvsd-app/src/strings.rs`,
`app/crates/gvsd-app/src/layout.rs`, `app/crates/gvsd-app/tests/views.rs`, `docs/records/pending.md`,
`docs/tasks/CTR-4.md`, `docs/handoff.md`

## Change log

- 2026-12-19: creada por la retro de la v0.6 (R1, Q-119: los diez leves).

## Verification

—

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
