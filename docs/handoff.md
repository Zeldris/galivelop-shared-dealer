<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.7-diseno`, desde `version/0.7.0` en `b0dfa7c` |
| **Fase / tarea** | **v0.7 diseñada** ([`v0.7.md`](design/v0.7.md), Q-121 a Q-126 respondidas, todo «a»): `PRO-1`, `CON-1` y `PRO-2`. `CTR-4` fusionada en `version/0.7.0` (PR #36). v0.6 y v0.5 publicadas. Sin probar a mano: de la v0.4, `EQP-3` con dos personas y `VIG-2` en máquina real; de la v0.5, `fetch` y `deliver --files` en Windows y macOS |
| **Último punto estable** | `main` en `371c88f` (PR #31, confirmado por la persona): **v0.5.0 publicada** el 2026-12-16, etiqueta `v0.5.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`, sumas comprobadas) |
| **Siguiente paso** | **v0.7 en `version/0.7.0`:** CTR-4, PRO-1, CON-1 y PRO-2 hechas; PR #37 fusionado (`a8f5d89`, CI verde, versión 0.7.0, retro aplicada, `LEV-4` abierta para la versión siguiente). Falta para cerrar la v0.7: entregar `P-azdz1g` (retirar `harvest.py`; el flujo avisado con el Anuncio `A-d6fxvk` el 2026-12-20, a la espera de su Entrega) y responder una Consulta real. Después, PR a `main` con las tres fases y confirmación de la persona. Además: instalar la 0.6 y declarar los Consumos con `consumes scan`; actualizar `gvsd` y la app en las demás máquinas. `P-r0td7b` sigue bloqueada (`P-1xkevx` sin entregar). Buzón revisado el 2026-12-21: `P-91m9e7` (AppImage en `~/Desktop/galivelop-apps/`) aceptada (Q-127 a); `APP-4` en curso (iconos de ventana, menú y `.exe`, y carpeta del AppImage) en un subagente. Al acabar: revisar, subir y `gvsd deliver P-91m9e7 --commit <sha>`. |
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
