# LEV-1 · Barrido de leves: Repo de datos, temporales de tests y EQP-4

## Goal

Cerrar siete leves de `docs/records/pending.md` mientras `P-r0td7b` sigue bloqueada (Q-98, a; para la v0.5).

## Scope

1. Privacidad: el push del Repo de datos comprueba la URL de push de `origin` (`git remote get-url --push`), de modo que un `url.<x>.pushInsteadOf` no lo mande a otro owner sin que se vea (H3 B1).
2. `datarepo._clear_locks`: un candado que desaparece entre el glob y el borrado no aborta la orden (H3 B1).
3. `temp()` de `gvsd-setup/tests/setup.rs` y de `tests/launchers.rs` sin ruta predecible en `/tmp` (H6 bloque 1 y paso 3).
4. EQP-4: `restrict` no recalcula los suscriptores por cada mensaje; el formato de `at` que asumen `_last_at`/`_after` lo impone el esquema de Miembros (o se impone); test por CLI (`inbox`/`list`) de un Miembro que solo recibe en el Origen de un Anuncio.

## Acceptance

- [ ] Cada cambio de comportamiento tiene un test que falla sin su arreglo (`red-without-fix.sh`) y comprueba el motivo.
- [ ] Las siete líneas salen de `docs/records/pending.md`.
- [ ] El check completo en verde.

## Files

`gvsd/`, `tests/`, `app/crates/*/tests/`, `docs/records/pending.md`

## Change log

- 2026-12-14: creada al responder Q-98.

## Verification

Pendiente.
