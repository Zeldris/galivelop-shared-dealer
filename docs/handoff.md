<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/release-v0.1.0-a1` (sesión en local del 2026-12-07), desde `claude/actualizar-siguiente-i2mnhq` = `4d6da99` (= `version/0.1.0` `8433049` + bitácora); PR a `version/0.1.0`. `claude/h2-repo-datos` queda abandonada (su único commit propio, la pregunta Q-33, quedó obsoleto) |
| **Fase / tarea** | v0.1: H3 y H4 cerrados y fusionados (PR #4 y #5; retros `docs/records/retro-2026-12-06-h3-cli.md` y `retro-2026-12-06-h4-skills.md`). Peticiones abiertas: **P-xva4sd** (a `gw`, `integracion`; aún sin ver: la persona tiene el prompt para la sesión de Galivelop-workflow) y **P-d0qbrn** (a `gart`, `alta`). Siguen H5 (app Freya) y H6 (instalador). Presupuesto de compactaciones: 1 |
| **Último punto estable** | `8433049`: H4 fusionado en `version/0.1.0` (444 tests). En esta rama, `gvsd.__version__` = `0.1.0a1` para la pre-release; 444 tests en verde |
| **Siguiente paso** | Pre-release `v0.1.0-a1` (OK de la persona, 2026-12-07: «lo que creas mejor» → etiqueta previa con GitHub release marcada como pre-release, sin pasar por `main`): PR de esta rama a `version/0.1.0`, fusionarlo con el CI en verde, etiquetar `v0.1.0-a1` el commit de la fusión y `gh release create --prerelease`. `gvsd` no cuenta `v0.1.0-a1` como versión publicada (`core.normalize_published`), así que no cumple Esperas de `0.1`. Después, el resto del plan del 2026-12-06: alta en bloque de los repos con `gvsd repo add`, script de entorno de la nube, acceso a `Zeldris/gvsd-data`; luego H5. Seguir P-xva4sd y P-d0qbrn con `gvsd show`. **Autorización de la persona (2026-12-05):** con el CI en verde, el agente fusiona él mismo los PR |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-06 — H3 B5: primera escritura real desde la nube en `zeldris/gvsd-data` (`repo add` → `96ae349`, repetirla no escribe); el acceso de una sesión en la nube, en `docs/design/h3-cli.md`; pendiente de Q-26 cerrado.
2. 2026-12-05 — H3 B2+B3 revisado: la red (fetch de la Entrega, etiquetas) sale del cerrojo del repo de datos, `fetch --prune`, sha abreviado que choca con una etiqueta es `usage`; 3 leves a pendientes; 398 tests.
3. 2026-12-05 — H3 B3: `deliver` (`gvsd/delivery.py`: commit subido, archivo en `origin/HEAD`, versión con aviso), versiones publicadas desde etiquetas solo para Esperas pendientes (`gvsd/versions.py`), `announce` con `duplicate`; 393 tests.
4. 2026-12-05 — H3 B2: `send`, `notify` y transiciones (`ack`, `accept --person`, `reject --person`, `close`, `withdraw`, `reply`, `wait`) comprobadas con `core.compute` (`not_allowed` con `error.reason`, motivo `clock`), `gvsd/views.py`; 348 tests.
5. 2026-12-05 — H3 B1 revisado: corto por defecto ajustado al esquema, alias `insteadOf` resuelto también sobre remotos de GitHub (privacidad), fallo de la marca `synced` tras el push solo avisa; 5 leves a pendientes; 305 tests.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
