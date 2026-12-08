<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h6-instalador` (sesión en local del 2026-12-08), sale de `claude/h5-app` (`c6313ed`) con `origin/version/0.1.0` fusionada (`4257db7`, PR #7). Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, **H6 (primer arranque e instalador) empezado**: diseño en `docs/design/h6-instalador.md` (Q-48 a Q-53 contestadas, todas «a»: CLI dentro del instalador y copiada a `GVSD_HOME/cli/<versión>`, la app la lanza con `python -m gvsd`; lanzador propio en el PATH; vista Preparación; `release.yml` con AppImage, `.deb` y NSIS por usuario; versión compartida `0.1.0-alpha.2`/`0.1.0a2`, etiqueta `v0.1.0-a2`). Q-54 contestada «a» (icono provisional: cuadrado #4391d7 con el chaflán, sin letras, PNG y .ico generados por script, solo para empaquetar; se corrige `docs/marca.md`). Peticiones abiertas sin respuesta: **P-xva4sd** (a `gw`) y **P-d0qbrn** (a `gart`). Presupuesto de compactaciones: 2 |
| **Último punto estable** | H6 paso 5 fusionado (`8c4a50b`, rama del trabajador `claude/h6-paso5`): icono provisional (`tools/icono.py`, Q-54 a), `[package.metadata.packager]` en `gvsd-app` (AppImage, `.deb`, NSIS por usuario, recurso `python`), `tools/version.py` comprueba también esa versión, y `release.yml` (check por `workflow_call`, matriz, prueba de humo, Release con etiqueta). **Sin probar en el CI:** `workflow_dispatch` da 404 hasta que `release.yml` esté en `main` (Q-62). Captura de Preparación hecha y `tools/shot.sh` con la vista `preparacion` (`5ad7ffb`, CI verde). Antes: pasos 1 a 4 (ver Hecho) |
| **Siguiente paso** | 1) Con la respuesta a **Q-62** (cómo probar `release.yml` antes de `main`; recomendada a: disparador push fuera de `main` con filtro de rutas), probar los paquetes en el CI y arreglar lo que falle (vigilar: AppImage sin FUSE, carpeta de salida `target/release`, `check.yml` por `workflow_call`). 2) Paso 6 del «Orden de trabajo» de `docs/design/h6-instalador.md`: revisión del bloque (pasos 5 y `tools/shot.sh`/`tools/sheet.sh`), etiqueta `v0.1.0-a2`, prueba de la persona en la Deck y Windows. Pendiente de la persona: confirmar las 9 decisiones por defecto del paso 4 (commit `a8e531c`) y 4 del paso 5 (escala del chaflán 10/44; `product-name` GVSDealer sin `identifier`; `gh release create`; prueba de humo con `gvsd --version`). Pendientes v0.2: `MARCA-1`, `MARCA-2`, `MARCA-R`, `APP-1` |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-08 — H6 pasos 1 a 3: versión compartida y `tools/version.py`; `gvsd-client` con programa + argumentos previos + entorno; crate `gvsd-setup` (`gvsd_home`, `find_python`, `install_cli`, lanzadores del PATH con marca, PATH del usuario en Windows, `.desktop` de la AppImage); bloque del paso 3 revisado (`6e850f9`, `Findings: 1`, estado `Shadowed`)
2. 2026-12-08 — Q-61 a: anonimización del repo público: licencias con «Galivelop and Zeldris» sin email, allowEmails vacío y commits con el email noreply de GitHub; el historial no se reescribe.
3. 2026-12-08 — Flujo a 0.10.2 (Q-55..Q-59), clave gvsd encendida (venv en ~/.local/share/gvsd-venv, skills gvsd-inbox y gvsd-send) y Q-60: tools/cargo.sh usa el cargo del sistema solo si hay cc.
4. 2026-12-07 — Alta en bloque en `zeldris/gvsd-data` de los 17 repos de Zeldris que faltaban (todos menos `gvsd-data` y `Zeldris`) con `gvsd repo add`, nombre corto por defecto: 20 repos dados de alta.
5. 2026-12-07 — Pre-release v0.1.0-a1: `gvsd.__version__` = `0.1.0a1` (PR #6), etiqueta `v0.1.0-a1` en `bdfed97` y GitHub release como pre-release; `gvsd` no la cuenta como versión publicada (no cumple Esperas de `0.1`).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
