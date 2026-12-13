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

- [ ] Un test por leve que falla sin su arreglo (`red-without-fix.sh`) y comprueba el motivo.
- [ ] El check completo en verde.

## Files

`gvsd/ops.py`, `gvsd/members.py`, `tests/`, `docs/records/pending.md`

## Change log

- 2026-12-13: creada en la retro de la v0.4; sin empezar.

## Verification

—
