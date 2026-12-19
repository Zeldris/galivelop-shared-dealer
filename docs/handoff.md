<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.6-diseno`, desde `version/0.6.0` en `e54220a` |
| **Fase / tarea** | **v0.6 publicada** (`main` en `eac6bc4`, etiqueta `v0.6.0`, Release verde con AppImage, `.deb`, NSIS y `SHA256SUMS`, sumas comprobadas; PR #34 y #35, confirmados por la persona). **v0.5 publicada.** Flujo 0.11.0 fusionado en `version/0.6.0` (PR #32, confirmado por la persona). **v0.6 diseñada** ([`v0.6.md`](design/v0.6.md), Q-104 a Q-115 respondidas, todo «a»): `CTR-1`, `CTR-2` y `CTR-3`. `DSK-1` fusionada y `P-3h4zc1` entregada (`bd84c95`). `LEV-3` fusionada y aceptada (cada test, en rojo sin su arreglo). `CTR-1` fusionada (revisada: 7 hallazgos arreglados, 4 leves en `records/pending.md`). `CTR-2` fusionada. **`CTR-3` aceptada**: todas las tareas de la v0.6 hechas. Sin probar a mano: de la v0.4, `EQP-3` con dos personas y `VIG-2` en máquina real; de la v0.5, `fetch` y `deliver --files` en Windows y macOS |
| **Último punto estable** | `main` en `371c88f` (PR #31, confirmado por la persona): **v0.5.0 publicada** el 2026-12-16, etiqueta `v0.5.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`, sumas comprobadas) |
| **Siguiente paso** | **CTR-4 (rama `claude/v0.7-ctr-4`): leves 1 a 10 hechos y revisión del diff hecha (1 leve arreglado: `GVSD_REAL_PORTAL=1`); `version/0.7.0` creada desde `main` y PR #36 de CTR-4 abierto a ella (confirmado por la persona); siguiente: CI en verde, fusionarlo (con confirmación) y la siguiente tarea de la v0.7.** v0.6.0 publicada el 2026-12-19; además, instalar la 0.6 y declarar los Consumos con `consumes scan` (criterio de cierre). **v0.6 fusionada en `version/0.6.0`** (PR #33, `c7d4425`, confirmado por la persona; CI en verde; retro aprobada y aplicada). Con la 0.6 instalada, el criterio de cierre de [`v0.6.md`](design/v0.6.md) «Tareas»: declarar los Consumos con `consumes scan` y hacer el cambio real. La persona: actualizar `gvsd` y la app a la 0.5.0 en las demás máquinas antes de usar Piezas o archivos. Presupuesto de compactaciones: 1. `P-r0td7b` sigue bloqueada (`P-1xkevx` sin entregar). |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Hecho (5 últimas)

1. 2026-12-19 — **`CTR-3` aceptada** (`d7c810a`, `dbe307a`): en la app, Conforme y Objetar (con motivo obligatorio y cambio de respuesta hasta publicar), Acuse del Canal y Detalle de un Cambio con contrato, borrador y Consumidores (1 y 20, claro y oscuro, anchura mínima); `h5-app.md` y `docs/marca.md` al día. Revisadas, 9 hallazgos arreglados, 1 leve a `records/pending.md`; check completo y CI en verde.
2. 2026-12-18 — **`CTR-3`, partes 1, 3 y 2a** (`9893009`, `dfe8bf9`, `dd27c4b`): `gvsd-client` lee el Canal `change` (fixtures de la CLI real); skills `gvsd-send` y `gvsd-inbox` con Cambios de contrato (test `NamedOrdersExistTest`); sello `(at, Repo)` por Consumidor en el Buzón y la Notificación del Vigía nombra el Canal. Revisadas, 5 hallazgos arreglados, 2 leves a `records/pending.md`; check completo en verde.
3. 2026-12-17 — **`CTR-2`, partes 1 y 2a** (`3d0fb0d`, `f665234`): núcleo, esquemas, Buzón, lectura y permisos del Cambio de contrato; revisadas, con el check completo y el CI en verde.
4. 2026-12-16 — **Flujo 0.11.0** (P4, PR #32, [`retro`](records/retro-2026-12-16-flujo-0.11.0.md)): copia directa, sin ediciones locales que fusionar; `AGENTS.md` y `CLAUDE.md` solo cambian de marca.
5. 2026-12-16 — **v0.5.0 publicada**: PR #29, #30 y #31 a `main` (`371c88f`), etiqueta `v0.5.0` y Release verde.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
