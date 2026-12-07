<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h5-app` (sesión en local del 2026-12-07), sale de `claude/release-v0.1.0-a1` (`f2da2e7`: script de la nube y bitácora, aún sin PR a `version/0.1.0`; irá con el PR de H5). `claude/h2-repo-datos` queda abandonada. Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, **H5 (app Freya) empezado**: Esqueleto `app/` con CI en verde (`e291183`); diseño en `docs/design/h5-app.md` (reglas del ADE: Rust 1.100.1, `freya =0.5.4`, `app/` con `gvsd-client` y `gvsd-app`, fixtures de contrato generadas desde Python). Q-40 a Q-42 contestadas (a, a, a); Q-43 contestada (a: los valores de la CLI se enseñan tal cual en la v0.1). Peticiones abiertas sin respuesta (2026-12-07): **P-xva4sd** (a `gw`) y **P-d0qbrn** (a `gart`). Sigue H6 (instalador). Presupuesto de compactaciones: 1 |
| **Último punto estable** | Paso 3 de H5: vistas de lectura en `app/crates/gvsd-app` (Repos, Buzón, Mensajes con filtros y `--all`, Detalle con Entrega, Espera, Hilo y eventos; «sin actualizar», errores con código y motivo, pantalla sin `gvsd`, Repo elegido en `state.json`), modelo sin Freya con llamadas por `blocking::unblock`; 9 tests de `freya-testing` con cliente falso sobre las fixtures (`0e820b6`). Revisión del bloque `bb7f2b7..0e820b6`: 8 hallazgos (3 medios, 5 leves); arreglados 1 (recargas solapadas y Buzón tras `repo list`), 2 (`PATHEXT` en Windows), 3 (test de respuestas viejas) y 7 (carrera en test) en el commit «gvsd-app: arreglos de la revisión del bloque bb7f2b7..0e820b6 (H5)»; el resto, a `docs/records/pending.md`. Antes: `bb7f2b7` (arreglos de la revisión de `0dace97..75f792a`) |
| **Siguiente paso** | Paso 4 de `h5-app.md` §Orden de trabajo: Acciones de la persona en el detalle (hueco `actions()` en `app/crates/gvsd-app/src/views.rs`; Acuse, Aceptación, Rechazo con motivo, cierre, retirada, respuesta; recargar tras cada una). Pendiente de la persona: pegar el script de README §Instalar en la nube en el entorno y dar escritura a `Zeldris/gvsd-data`. Seguir P-xva4sd y P-d0qbrn con `python3 -m gvsd show`; cerrarlas con `gvsd close` tras comprobar su Entrega. Barridos `CLI-1` y `SKL-1` para v0.2. **Autorización de la persona (2026-12-05):** con el CI en verde, el agente fusiona él mismo los PR |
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
