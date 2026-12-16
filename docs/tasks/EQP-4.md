# EQP-4 · Barrido de leves de Equipos en `ops.py`

## Goal

Cerrar los cuatro leves de la revisión EQP-1..3 que tocan `gvsd/ops.py` (para la v0.5; retro de la v0.4, P3).

## Scope

1. `members_change`: `replay` ordena por `at`, no por la posición en `history`; con el reloj de un admin adelantado, el cambio queda mal ordenado.
2. `ack_all` / `can_see`: quien solo tiene `sends A:B` ve en el Buzón de B items con `action: ack` que no puede acusar.
3. `can_see` de Anuncios mira el Origen, no el suscriptor: un Miembro de fuera con `receives` no ve los Anuncios que sí le tocan.
4. Con `members/` presente pero sin entrada válida, el primer `add` sustituye el documento del autor por `[first]` y pierde su historial.

Detalle de cada uno en `docs/records/pending.md` («Revisión EQP-1..3 (leve)»; se quitan de allí al cerrarlos).

## Acceptance

- [x] Un test por leve que falla sin su arreglo (`red-without-fix.sh`) y comprueba el motivo.
- [x] El check completo en verde.

## Files

`gvsd/ops.py`, `gvsd/members.py`, `tests/`, `docs/records/pending.md`

## Change log

- 2026-12-13: creada en la retro de la v0.4; sin empezar.
- 2026-12-13: hecha, un commit por leve. (1) `members_change` pone el `at` nuevo 1 ms tras la última entrada del objetivo y del autor (`_last_at`). (2) `ack_all` salta los items que `authorize` rechaza con `not_permitted` (los ve por `sends` pero no puede acusarlos); sin nada acusable, `Unchanged`. (3) `members.can_see` recibe los suscriptores (`subscribers`) y `ops.restrict` los saca de `repos/`: el Anuncio lo ve quien envía desde el Origen o recibe en un Repo suscrito a él. (4) el primer `add` añade `first` al `history` del autor en vez de sustituirlo. Las cuatro líneas «(leve)» salen de `docs/records/pending.md`.

## Verification

- `python3 -B -m unittest discover -s tests -t .`: 550 tests, OK. `bash tools/cargo.sh fmt --all --check`, `python3 .claude/gw/scripts/md-links.py` y `agent-map.py`: OK.
- `red-without-fix.sh` sobre `gvsd/ops.py` (y `gvsd/members.py` en el 3): `tests.test_members.ChangeAfterAhead`, `tests.test_cli_members.AccessTest.test_inbox_ack_only_acks_what_is_visible`, `tests.test_members.AnnouncementsFollowTheSubscriber` y `tests.test_members.FirstAddKeepsHistory` fallan sin el arreglo (por aserción) y pasan con él.
