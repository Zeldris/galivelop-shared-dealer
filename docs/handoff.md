<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/flujo-0.11.0`, desde `main` en `371c88f` |
| **Fase / tarea** | **v0.5 publicada.** Ahora, la propuesta P4 de la [`retro`](records/retro-2026-12-16-v0.5-activos.md), ya aprobada: actualizar el flujo de la 0.10.2 a la 0.11.0. Sin probar a mano: de la v0.4, `EQP-3` con dos personas y `VIG-2` en máquina real; de la v0.5, `fetch` y `deliver --files` en Windows y macOS |
| **Último punto estable** | `main` en `371c88f` (PR #31, confirmado por la persona): **v0.5.0 publicada** el 2026-12-16, etiqueta `v0.5.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`, sumas comprobadas) |
| **Siguiente paso** | Actualizar el flujo a la 0.11.0 en esta rama con `/gw-update` (P4). Después, la v0.6 (Cambios de contrato, [`roadmap-1.0.md`](design/roadmap-1.0.md)): su diseño con la persona, y [`LEV-3`](tasks/LEV-3.md). La persona: actualizar `gvsd` y la app a la 0.5.0 en las demás máquinas antes de usar Piezas o archivos. Presupuesto de compactaciones: 1. `P-r0td7b` sigue bloqueada (`P-1xkevx` sin entregar). |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.3 (la v0.2.0 ya está publicada). Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-16 — **v0.5.0 publicada**: PR #29, #30 y #31 a `main` (`371c88f`), etiqueta `v0.5.0` y Release verde.
2. 2026-12-16 — 2026-12-16, prueba de la v0.5 con repos reales (`P-gtkgb4`, filas 73 y 74 de Tarkor repetidas): Piezas, Entrega incompleta rechazada, Entrega, Devolución, segunda Entrega, `fetch` (SHA-256 iguales; repetido, con conflicto y con `--force`) y cierre.
3. 2026-12-16 — **ACT-3**: el Detalle de la app enseña Piezas, archivos y Devoluciones, solo lectura, y las skills `gvsd-send` y `gvsd-inbox` usan `--pieces-file`, `fetch`, `return` y `deliver` con Piezas. Revisada: 2 hallazgos leves, en `pending.md`. `P-xva4sd` comprobada y cerrada.
4. 2026-12-15 — **ACT-2**: `gvsd fetch` trae al checkout del Origen los archivos de una Entrega, comprobados y todo o nada; `deliver` rechaza ya las rutas que no se podrían recibir (`gvsd/paths.py`). Revisada: 9 hallazgos, 8 arreglados y 1 en `pending.md`.
5. 2026-12-15 — **ACT-1**: Piezas, archivos de la Entrega y Devolución por la CLI (`send --pieces-file`, `deliver --files/--piece/--candidate/--without`, `return`), en tres trozos revisados.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
