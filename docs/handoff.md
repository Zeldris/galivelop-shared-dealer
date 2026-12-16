<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.5-cierre` (desde `version/0.5.0`, con `claude/v0.5-pedidos` ya fusionada por el PR #28, `5e07be7`, CI verde) |
| **Fase / tarea** | **v0.5, Petición de activos con archivos**: diseño cerrado el 2026-12-15 (Q-99 a Q-103, según la recomendación) en [`docs/design/v0.5.md`](design/v0.5.md), ADR 0007 y glosario (Devolución, Pieza, Candidata). Tareas en orden: `ACT-1`, `ACT-2` y `ACT-3`, **hechas** y en `version/0.5.0` (registros en `docs/tasks/`). Ya en `version/0.5.0`: `EQP-4`, `GART-1`, `LEV-1` y `LEV-2`. De la v0.4 falta probar a mano `EQP-3` con dos personas y `VIG-2` en máquina real |
| **Último punto estable** | `main` en `f2d79bb` (PR #24): **v0.4.0 publicada** el 2026-12-13, etiqueta `v0.4.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`) |
| **Siguiente paso** | Cerrar la v0.5 en `claude/v0.5-cierre`: versión 0.5.0 en todos los archivos, `gvsd skills install` otra vez y notas que digan que hay que actualizar todas las máquinas antes de usar Piezas, archivos o `return`. Después, PR a `version/0.5.0` y las tres fases antes de `main`, que pide la confirmación de la persona. El criterio de cierre es una Petición real de activos del Portal al generador con la 0.5 instalada en la máquina ([`v0.5.md`](design/v0.5.md)). Presupuesto de compactaciones: 1. `P-r0td7b` sigue bloqueada el 2026-12-15 (`P-1xkevx` aceptada sin entregar; `gvsd show P-1xkevx`). Pendientes de la persona: EQP-3 con dos personas, VIG-2 en Deck y Windows, NSIS, botón de actualizar y los de la v0.2 (en `pending.md`). |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.3 (la v0.2.0 ya está publicada). Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-16 — **ACT-3**: el Detalle de la app enseña Piezas, archivos y Devoluciones, solo lectura, y las skills `gvsd-send` y `gvsd-inbox` usan `--pieces-file`, `fetch`, `return` y `deliver` con Piezas. Revisada: 2 hallazgos leves, en `pending.md`. `P-xva4sd` comprobada y cerrada.
2. 2026-12-15 — **ACT-2**: `gvsd fetch` trae al checkout del Origen los archivos de una Entrega, comprobados y todo o nada; `deliver` rechaza ya las rutas que no se podrían recibir (`gvsd/paths.py`). Revisada: 9 hallazgos, 8 arreglados y 1 en `pending.md`.
3. 2026-12-15 — **ACT-1**: Piezas, archivos de la Entrega y Devolución por la CLI (`send --pieces-file`, `deliver --files/--piece/--candidate/--without`, `return`), en tres trozos revisados.
4. 2026-12-11 — **v0.2.0 publicada**: PR #14 y #16 (`README.md` en beta 0.2) a `main`, etiqueta `v0.2.0` y Release verde.
5. 2026-12-11 — **v0.2 en `version/0.2.0`**: versión 0.2.0, revisión de bloque (los instaladores llevan las licencias OFL) y PR #12 fusionado (`4cede60`).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
