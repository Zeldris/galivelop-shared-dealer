<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h6-instalador` (sesión en local del 2026-12-08), sale de `claude/h5-app` (`c6313ed`) con `origin/version/0.1.0` fusionada (`4257db7`, PR #7). Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, **H6 (primer arranque e instalador) empezado**: diseño. Hallado: el ADE no empaqueta aún (sin `cargo-packager` ni release); Tarkor: el instalador solo copia, por usuario, y el primer arranque hace el resto; `gvsd` lee sus datos con `Path(__file__)` (no cabe en un zipapp); SteamOS no trae `pip`; `app/Cargo.toml` sigue en `0.0.0`; sin icono hasta R2 (`docs/marca.md:98`). Preguntas **Q-48 a Q-53** abiertas (CLI dentro del instalador, qué `gvsd` usa la app, PATH, Preparación, publicación, versión). Peticiones abiertas sin respuesta: **P-xva4sd** (a `gw`) y **P-d0qbrn** (a `gart`). Presupuesto de compactaciones: 2 |
| **Último punto estable** | Marca de `docs/marca.md` en `gvsd-app`: títulos en acento y chaflán de 10 px en los botones; colores solo en `src/tokens.rs` (con origen y test de contraste ≥4,5), estados con icono y color, «sin actualizar» ▲ ámbar, errores ✗ en `--peligro`, vista activa con marcador de acento, filas y botones de 44 px, ventana 1280×800 (mínimo 960×600), JetBrains Mono/Literata por nombre; en Mensajes, Id de ancho fijo y repos por su nombre corto. `tests/brand.rs` rechaza colores fuera de los tokens. Antes: binario del CI como artefacto |
| **Siguiente paso** | Con Q-48 a Q-53 contestadas: escribir `docs/design/h6-instalador.md` (y el ADR si la decisión de la CLI empaquetada lo pide) y repartir la implementación (versión y test que casa, `release.yml`, recursos de cargo-packager, `gvsd-client` con programa+args+entorno, vista Preparación). Revisar `tools/shot.sh` y `tools/sheet.sh` con el primer bloque de H6. Pendiente de la persona: probar acciones y táctil en la Deck (`bash tools/start.sh`). Pendientes v0.2: `MARCA-1`, `MARCA-2`, `MARCA-R`, `APP-1` |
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
