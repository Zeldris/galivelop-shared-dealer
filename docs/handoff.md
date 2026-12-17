<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.6-diseno`, desde `version/0.6.0` en `e54220a` |
| **Fase / tarea** | **v0.5 publicada.** Flujo 0.11.0 fusionado en `version/0.6.0` (PR #32, confirmado por la persona). **v0.6 diseñada** ([`v0.6.md`](design/v0.6.md), Q-104 a Q-115 respondidas, todo «a»): `CTR-1`, `CTR-2` y `CTR-3`. `DSK-1` fusionada y `P-3h4zc1` entregada (`bd84c95`). `LEV-3` fusionada y aceptada (cada test, en rojo sin su arreglo). `CTR-1` fusionada (revisada: 7 hallazgos arreglados, 4 leves en `records/pending.md`). Sin probar a mano: de la v0.4, `EQP-3` con dos personas y `VIG-2` en máquina real; de la v0.5, `fetch` y `deliver --files` en Windows y macOS |
| **Último punto estable** | `main` en `371c88f` (PR #31, confirmado por la persona): **v0.5.0 publicada** el 2026-12-16, etiqueta `v0.5.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`, sumas comprobadas) |
| **Siguiente paso** | `CTR-2`: fusionadas la parte 1 (esquemas, núcleo y Buzón) y la 2a (lectura y permisos; revisada: 1 medio y 2 leves; arreglados el medio y un leve, el otro va a la 2c). La 2b (`change`, `agree`, `object`, `reply --objection`, `close --person` y el motivo `clock`, también con el mismo instante; `gvsd/change.py` y `cli.py`) está **en curso** en la rama local `agent/CTR-2-ordenes`, con su worktree en `.claude/worktrees/`, desde `9d1397a`, sin revisar ni subir: ver qué tiene (`git log 9d1397a..agent/CTR-2-ordenes`, la entrada en `docs/tasks/CTR-2/`), terminarla si falta algo, revisarla con `gw-reviewer` (opus), arreglar y fusionar con `merge-branch.sh … --reviewed`. Luego, igual (opus): 2c) `publish` (rechaza con `clock` el que añada Consumidores con un instante no posterior a lo último del mensaje) y `adapt`. Después, marcar la aceptación de `CTR-2` y seguir con `CTR-3`. La persona: actualizar `gvsd` y la app a la 0.5.0 en las demás máquinas antes de usar Piezas o archivos. Presupuesto de compactaciones: 1. `P-r0td7b` sigue bloqueada (`P-1xkevx` sin entregar). |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Hecho (5 últimas)

1. 2026-12-16 — **Flujo 0.11.0** (P4, PR #32, [`retro`](records/retro-2026-12-16-flujo-0.11.0.md)): copia directa, sin ediciones locales que fusionar; `AGENTS.md` y `CLAUDE.md` solo cambian de marca.
2. 2026-12-16 — **v0.5.0 publicada**: PR #29, #30 y #31 a `main` (`371c88f`), etiqueta `v0.5.0` y Release verde.
3. 2026-12-16 — 2026-12-16, prueba de la v0.5 con repos reales (`P-gtkgb4`, filas 73 y 74 de Tarkor repetidas): Piezas, Entrega incompleta rechazada, Entrega, Devolución, segunda Entrega, `fetch` (SHA-256 iguales; repetido, con conflicto y con `--force`) y cierre.
4. 2026-12-16 — **ACT-3**: el Detalle de la app enseña Piezas, archivos y Devoluciones, solo lectura, y las skills `gvsd-send` y `gvsd-inbox` usan `--pieces-file`, `fetch`, `return` y `deliver` con Piezas. Revisada: 2 hallazgos leves, en `pending.md`. `P-xva4sd` comprobada y cerrada.
5. 2026-12-15 — **ACT-2**: `gvsd fetch` trae al checkout del Origen los archivos de una Entrega, comprobados y todo o nada; `deliver` rechaza ya las rutas que no se podrían recibir (`gvsd/paths.py`). Revisada: 9 hallazgos, 8 arreglados y 1 en `pending.md`.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
