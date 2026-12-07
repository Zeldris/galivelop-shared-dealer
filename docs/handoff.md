<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/release-v0.1.0-a1` (sesión en local del 2026-12-07), al día con `version/0.1.0` = `bdfed97` (PR #6 fusionado con el CI en verde). `claude/h2-repo-datos` queda abandonada (su único commit propio, la pregunta Q-33, quedó obsoleto). Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1: H3 y H4 cerrados y fusionados (PR #4 y #5; retros `docs/records/retro-2026-12-06-h3-cli.md` y `retro-2026-12-06-h4-skills.md`). Peticiones abiertas: **P-xva4sd** (a `gw`, `integracion`; aún sin ver: la persona tiene el prompt para la sesión de Galivelop-workflow) y **P-d0qbrn** (a `gart`, `alta`). Siguen H5 (app Freya) y H6 (instalador). Presupuesto de compactaciones: 1 |
| **Último punto estable** | `bdfed97`: pre-release **v0.1.0-a1** publicada (etiqueta anotada sobre `version/0.1.0` y GitHub release marcada como pre-release; `gvsd` 0.1.0a1, comprobado `pip install git+…@v0.1.0-a1`). 444 tests, check y CI en verde |
| **Siguiente paso** | Script de entorno de la nube **hecho** (README §Instalar en la nube, fijado a `@v0.1.0-a1`, probado en local con un HOME aislado: instala y es idempotente; pip --user con reserva `--break-system-packages`). Falta que la persona lo pegue en los ajustes del entorno y añada `Zeldris/gvsd-data` con escritura; la primera sesión en la nube con él confirma que funciona allí. Luego H5 (app Freya). Seguir P-xva4sd y P-d0qbrn con `gvsd show`; cerrarlas con `gvsd close` tras comprobar su Entrega. Barridos `CLI-1` y `SKL-1` para v0.2. **Autorización de la persona (2026-12-05):** con el CI en verde, el agente fusiona él mismo los PR |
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
