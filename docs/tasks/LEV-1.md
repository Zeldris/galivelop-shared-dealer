# LEV-1 · Barrido de leves: Repo de datos, temporales de tests y EQP-4

## Goal

Cerrar siete leves de `docs/records/pending.md` mientras `P-r0td7b` sigue bloqueada (Q-98, a; para la v0.5).

## Scope

1. Privacidad: el push del Repo de datos comprueba la URL de push de `origin` (`git remote get-url --push`), de modo que un `url.<x>.pushInsteadOf` no lo mande a otro owner sin que se vea (H3 B1).
2. `datarepo._clear_locks`: un candado que desaparece entre el glob y el borrado no aborta la orden (H3 B1).
3. `temp()` de `gvsd-setup/tests/setup.rs` y de `tests/launchers.rs` sin ruta predecible en `/tmp` (H6 bloque 1 y paso 3).
4. EQP-4: `restrict` no recalcula los suscriptores por cada mensaje; el formato de `at` que asumen `_last_at`/`_after` lo impone el esquema de Miembros (o se impone); test por CLI (`inbox`/`list`) de un Miembro que solo recibe en el Origen de un Anuncio.

## Acceptance

- [x] Cada cambio de comportamiento tiene un test que falla sin su arreglo (`red-without-fix.sh`) y comprueba el motivo.
- [x] Las siete líneas salen de `docs/records/pending.md`.
- [x] El check completo en verde.

## Files

`gvsd/`, `tests/`, `app/crates/*/tests/`, `docs/records/pending.md`

## Change log

- 2026-12-14: creada al responder Q-98.
- 2026-12-14: hecha. (1) `DataRepo._push` comprueba antes de subir que cada URL de push de `origin`
  (`git remote get-url --push --all`: `pushInsteadOf` y `remote.origin.pushurl` de cualquier configuración) es el mismo
  repo que la de fetch (`privacy.same_repo`); si no, `privacy_unknown` y nada sale; sin `origin`, `git`. Es el único
  sitio de gvsd que hace push. (2) `_clear_locks` borra con `missing_ok=True`. (3) los `temp()` de `setup.rs` y
  `launchers.rs` ya usaban `CARGO_TARGET_TMPDIR` desde APP-2 (114e9c7): solo salen las líneas. (4) `restrict` saca
  el mapa origen -> suscriptores una vez; el esquema de Miembros impone la forma de `at` y la lectura marca `invalid`
  el Miembro con una fecha que no existe (mes 13), que `_after` no podría leer; test por CLI de un Miembro que solo
  recibe en el Origen de un Anuncio (no lo ve en `inbox` ni en `list`; quien recibe en un Repo suscrito, sí).

## Verification

- `red-without-fix.sh`: `PushTargetTest` + `SameRepoTest` (sin `gvsd/datarepo.py` y `gvsd/privacy.py`),
  `test_a_lock_that_vanishes_before_its_removal_is_not_an_error` y
  `test_member_with_an_instant_that_does_not_exist_is_invalid` (sin `gvsd/datarepo.py`): rojos de aserción, verdes
  con el arreglo. El test por CLI del Anuncio falla si `can_see` acepta recibir en el Origen (comprobado a mano).
- Check: unittest, `cargo fmt --check`, `clippy -D warnings` y `cargo test --workspace` en verde.
