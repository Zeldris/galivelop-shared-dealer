<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.6-diseno`, desde `version/0.6.0` en `e54220a` |
| **Fase / tarea** | **v0.5 publicada.** Flujo 0.11.0 fusionado en `version/0.6.0` (PR #32, confirmado por la persona). **v0.6 diseñada** ([`v0.6.md`](design/v0.6.md), Q-104 a Q-115 respondidas, todo «a»): `CTR-1`, `CTR-2` y `CTR-3`. `DSK-1` fusionada y `P-3h4zc1` entregada (`bd84c95`). `LEV-3` fusionada y aceptada (cada test, en rojo sin su arreglo). `CTR-1` fusionada (revisada: 7 hallazgos arreglados, 4 leves en `records/pending.md`). `CTR-2`: partes 2a, 2b y 2c fusionadas (la 2c en `fa0c0d8`, revisada sin hallazgos con ancla; 4 observaciones en `records/pending.md`). Sin probar a mano: de la v0.4, `EQP-3` con dos personas y `VIG-2` en máquina real; de la v0.5, `fetch` y `deliver --files` en Windows y macOS |
| **Último punto estable** | `main` en `371c88f` (PR #31, confirmado por la persona): **v0.5.0 publicada** el 2026-12-16, etiqueta `v0.5.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`, sumas comprobadas) |
| **Siguiente paso** | `CTR-3` en curso: partes 1, 3, 2a y 2b fusionadas (la 2b en `d7c810a`: Conforme y Objetar en la app, `agree`/`object` en el trait `Gvsd`, cambiar de respuesta hasta publicar, Acuse del Canal; revisada, 6 hallazgos arreglados). Falta **B2c**: Detalle con los dos identificadores, el commit del borrador y los Consumidores (1 y 20, claro y oscuro, anchura mínima); `h5-app.md`; formato de la Notificación en `docs/marca.md`; test de que Conforme ignora el borrador escrito. La persona: actualizar `gvsd` y la app a la 0.5.0 en las demás máquinas antes de usar Piezas o archivos. Presupuesto de compactaciones: 1. `P-r0td7b` sigue bloqueada (`P-1xkevx` sin entregar). |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Hecho (5 últimas)

1. 2026-12-18 — **`CTR-3`, partes 1, 3 y 2a** (`9893009`, `dfe8bf9`, `dd27c4b`): `gvsd-client` lee el Canal `change` (fixtures de la CLI real); skills `gvsd-send` y `gvsd-inbox` con Cambios de contrato (test `NamedOrdersExistTest`); sello `(at, Repo)` por Consumidor en el Buzón y la Notificación del Vigía nombra el Canal. Revisadas, 5 hallazgos arreglados, 2 leves a `records/pending.md`; check completo en verde.
2. 2026-12-17 — **`CTR-2`, partes 1 y 2a** (`3d0fb0d`, `f665234`): núcleo, esquemas, Buzón, lectura y permisos del Cambio de contrato; revisadas, con el check completo y el CI en verde.
3. 2026-12-16 — **Flujo 0.11.0** (P4, PR #32, [`retro`](records/retro-2026-12-16-flujo-0.11.0.md)): copia directa, sin ediciones locales que fusionar; `AGENTS.md` y `CLAUDE.md` solo cambian de marca.
4. 2026-12-16 — **v0.5.0 publicada**: PR #29, #30 y #31 a `main` (`371c88f`), etiqueta `v0.5.0` y Release verde.
5. 2026-12-16 — 2026-12-16, prueba de la v0.5 con repos reales (`P-gtkgb4`, filas 73 y 74 de Tarkor repetidas): Piezas, Entrega incompleta rechazada, Entrega, Devolución, segunda Entrega, `fetch` (SHA-256 iguales; repetido, con conflicto y con `--force`) y cierre.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
