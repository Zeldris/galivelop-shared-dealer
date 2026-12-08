<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h6-instalador` (sesión en local del 2026-12-08), sale de `claude/h5-app` (`c6313ed`) con `origin/version/0.1.0` fusionada (`4257db7`, PR #7). Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, **H6 (primer arranque e instalador) empezado**: diseño en `docs/design/h6-instalador.md` (Q-48 a Q-53 contestadas, todas «a»: CLI dentro del instalador y copiada a `GVSD_HOME/cli/<versión>`, la app la lanza con `python -m gvsd`; lanzador propio en el PATH; vista Preparación; `release.yml` con AppImage, `.deb` y NSIS por usuario; versión compartida `0.1.0-alpha.2`/`0.1.0a2`, etiqueta `v0.1.0-a2`). Q-54 contestada «a» (icono provisional: cuadrado #4391d7 con el chaflán, sin letras, PNG y .ico generados por script, solo para empaquetar; se corrige `docs/marca.md`). Peticiones abiertas sin respuesta: **P-xva4sd** (a `gw`) y **P-d0qbrn** (a `gart`). Presupuesto de compactaciones: 2 |
| **Último punto estable** | H6 paso 3b: en `gvsd-setup`, lanzadores `gvsd` del PATH (`install_launchers`, marca `gvsd-app launcher`; `python -c` sin la carpeta actual en `sys.path`, conserva la carpeta de quien llama), PATH del usuario en Windows (`user_path_with`, `add_to_user_path` a probar en Windows) y `.desktop` de la AppImage. Antes: paso 3a, crate `gvsd-setup` (`gvsd_home`, `find_python`, `install_cli`, `python_launcher`) y arreglos de su revisión; pasos 1 y 2 |
| **Siguiente paso** | **Actualización del flujo 0.10.1 → 0.10.2 en curso** (`/gw-update`): ensayo hecho con la etiqueta en un worktree del clon (el clon tiene su ledger sin commit); esperan respuesta Q-55 a Q-59 de `docs/questions.md` (`--update`, línea de `branchCheck` en `AGENTS.md`, entrada antigua de `review-before-main` en `settings.json`, `core.hooksPath` relativo, clave `gvsd`). Con las respuestas: `apply.py --update`, fusionar los `.gw-new`, `doctor.py`, commit y push. Antes de eso: su push del 2026-12-08 falló en el pre-push por «disk quota exceeded» en `/tmp` (tmpfs de 7,3 GB; la compilación de Rust del check en su worktree temporal la llenó); reintentar `push.sh` y, si vuelve a pasar, mirar dónde pone el check su `target` (debería reutilizar `app/target`). Luego: Implementar H6 por el «Orden de trabajo» de `docs/design/h6-instalador.md`, repartido con `gw-orchestrate-dealer`: revisión del bloque del paso 3 y paso 4 (pasos 1, 2, 3a y 3b hechos; el lanzador conserva la carpeta de quien llama (la CLI lee su `origin`) y quita `''` de `sys.path` con `python -c` + `runpy`, aceptado en la sesión principal; el 4 añade la búsqueda de la copia propia de `gvsd`). El paso 5 (empaquetar) lleva el icono provisional de Q-54. Pendiente de la persona: probar acciones y táctil en la Deck (`bash tools/start.sh`). Pendientes v0.2: `MARCA-1`, `MARCA-2`, `MARCA-R`, `APP-1` |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-07 — Alta en bloque en `zeldris/gvsd-data` de los 17 repos de Zeldris que faltaban (todos menos `gvsd-data` y `Zeldris`) con `gvsd repo add`, nombre corto por defecto: 20 repos dados de alta.
2. 2026-12-07 — Pre-release v0.1.0-a1: `gvsd.__version__` = `0.1.0a1` (PR #6), etiqueta `v0.1.0-a1` en `bdfed97` y GitHub release como pre-release; `gvsd` no la cuenta como versión publicada (no cumple Esperas de `0.1`).
3. 2026-12-06 — H3 B5: primera escritura real desde la nube en `zeldris/gvsd-data` (`repo add` → `96ae349`, repetirla no escribe); el acceso de una sesión en la nube, en `docs/design/h3-cli.md`; pendiente de Q-26 cerrado.
4. 2026-12-05 — H3 B2+B3 revisado: la red (fetch de la Entrega, etiquetas) sale del cerrojo del repo de datos, `fetch --prune`, sha abreviado que choca con una etiqueta es `usage`; 3 leves a pendientes; 398 tests.
5. 2026-12-05 — H3 B3: `deliver` (`gvsd/delivery.py`: commit subido, archivo en `origin/HEAD`, versión con aviso), versiones publicadas desde etiquetas solo para Esperas pendientes (`gvsd/versions.py`), `announce` con `duplicate`; 393 tests.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
