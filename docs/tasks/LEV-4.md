# LEV-4 · Barrido de leves de tools/shot.sh

## Goal

Limpiar los leves abiertos de `tools/shot.sh` (retro de la v0.7, P2) en la versión siguiente a la 0.7.

## Scope

Los leves de `docs/records/pending.md` que nombran `tools/shot.sh` (`grep -n 'shot.sh' docs/records/pending.md`: el `trap` que no cierra la app, `"${args[@]}"` con `set -u` en bash < 4.4, captura a los 3 s con «Cargando…», `close_app` sin `</dev/null`, sin tests). La persona elige cuáles entran al empezar.

## Acceptance

- [ ] Cada leve elegido, arreglado con su comprobación y quitado de `pending.md`.

## Files

`tools/shot.sh`, `tools/sheet.sh`, `tests/test_sheet.py`, `docs/records/pending.md`.

## Change log

—

## Verification

—

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
