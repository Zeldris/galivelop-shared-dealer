# Retro 2026-12-10: H6, cierre del instalador (`claude/h6-instalador`)

**Estado:** aprobada por la persona el 2026-12-10: P1 aplicado (`9879df3`) y P2 aplazado a la v0.2 (`APP-2`).

Tramo: bloque desde `982c5e7` (recursos gráficos, arreglo del entorno de la AppImage, a2). Sin desviaciones
(`task.py deviations` vacío). Revisión del bloque: 1 media y 4 leves, `Findings: 5`.

## Gasto medido (`gw-opt-tokens`, tres sesiones del bloque)

| Sesión | Principal (sonnet) | Contexto medio | Subagentes |
|---|---|---|---|
| `f23c4b90` (recursos) | 42 llamadas, 4,3 M | 102k | 4, 2,2 M |
| `fa63c85c` (AppImage, a2) | 61 llamadas, 5,5 M | 90k | 1, 0,4 M |
| `2c91fab8` (cierre, hasta la medida) | 13 llamadas, 1,0 M | 73k | 2 en opus, 2,1 M |

Sin compactaciones; arranque fijo ~25k por llamada (25 a 35 %).

## Propuestas

- **P1 (proyecto, comprobación): la prueba de humo del paquete Linux lanza un hijo a través de `AppRun`.** La a2 se
  publicó con los hijos de la AppImage rotos (`python3` sin `encodings`) y se vio en la Deck: la prueba de humo corre
  `python3` sobre el árbol extraído, sin pasar por `AppRun`.
  - Cambio: un modo de prueba de `gvsd-app` que ejecute `python3 -c pass` y salga, y un paso en `release.yml` que lo
    llame con `squashfs-root/AppRun`; de paso, `main.rs` y `gvsd-setup/src/**` en el filtro `paths`.
  - Riesgo: ninguno; coste, una tarea corta. Cierra los dos leves de `release.yml` y pruebas del cierre de H6.
- **P2 (barrido): `APP-2`, leves de `gvsd-setup` y `setup.rs`, para la v0.2.** La sonda de Python en `temp_dir()` sin
  carpeta personal; `InstallOutcome.warnings` descartados en `CliFact::Copied`; `on_path` ofrece nuestro lanzador roto;
  `report(facts)` lee `PATH` del proceso; las dos rutas temporales predecibles de `tests/setup.rs` y
  `tests/launchers.rs`. `views.rs` tiene más leves, pero son de H5.

Sin propuesta de ahorro en el proyecto: lo más arrastrado (bitácora leída con `cat`, 78k) ya tiene su regla en
`AGENTS.md` y pesa ≈8k de entrada normal.

## For Galivelop-workflow

- `gw-reviewer` sigue revisando en dos capas (repite P4 de la retro de H5): para 298 líneas, el revisor en opus
  (1,27 M) y un `general-purpose` opus de su `/code-review` (0,80 M).
