<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/actualizar-siguiente-i2mnhq` (sesión en la nube del 2026-12-05), al día con `version/0.1.0` = `dfd855e` (PR #3 de H2 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H3: diseño cerrado (`docs/design/h3-cli.md`, Q-33 a Q-35 contestadas); B1 hecho y revisado (1 medio y 2 leves arreglados, 5 leves a pendientes); B2 (`b33143d`) y B3 (`9b34831`) hechos; revisión del bloque B2+B3 cerrada (`44cc235`, `Findings: 3`: el medio y 2 leves arreglados, 3 leves a pendientes); B4 hecho (`inbox`, `list`, `show`, `check`, esquemas `gvsd.message/1` y `gvsd.list/1`, `tests/test_cli_read.py`: la cobertura casa con «Leer» y «`gvsd check`» del diseño; 429 tests); revisión del bloque B4 hecha (1 medio y 1 leve de la misma causa en arreglo por subagente; 2 leves a pendientes). Presupuesto de compactaciones: 1 |
| **Último punto estable** | H3 B4 hecho (inbox, list, show, check); 429 tests. Check en verde |
| **Siguiente paso** | H3: commit de arreglos de la revisión de B4 (eventos ignorados por objeto, no por id, en `gvsd/views.py`, con `Findings: 1`; si no está, rehacerlo); B5 escritura real desde la nube (Q-26), incluido el acceso de una sesión en la nube al repo de datos (pregunta de la persona: cómo se enteran los repos). **Autorización de la persona (2026-12-05):** con el CI en verde, el agente fusiona él mismo los PR (sigue haciendo falta la marca de revisión y la retro presentada) |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — H3 B2+B3 revisado: la red (fetch de la Entrega, etiquetas) sale del cerrojo del repo de datos, `fetch --prune`, sha abreviado que choca con una etiqueta es `usage`; 3 leves a pendientes; 398 tests.
2. 2026-12-05 — H3 B3: `deliver` (`gvsd/delivery.py`: commit subido, archivo en `origin/HEAD`, versión con aviso), versiones publicadas desde etiquetas solo para Esperas pendientes (`gvsd/versions.py`), `announce` con `duplicate`; 393 tests.
3. 2026-12-05 — H3 B2: `send`, `notify` y transiciones (`ack`, `accept --person`, `reject --person`, `close`, `withdraw`, `reply`, `wait`) comprobadas con `core.compute` (`not_allowed` con `error.reason`, motivo `clock`), `gvsd/views.py`; 348 tests.
4. 2026-12-05 — H3 B1 revisado: corto por defecto ajustado al esquema, alias `insteadOf` resuelto también sobre remotos de GitHub (privacidad), fallo de la marca `synced` tras el push solo avisa; 5 leves a pendientes; 305 tests.
5. 2026-12-05 — H3 B1: convenciones comunes de la CLI (`--json`, `--data`, `--repo`, `--via`, `--no-refresh`, stale), `gvsd/context.py` (Repo que actúa, Repos e ids), `gvsd/ops.py`, `repo add|list`, `subscribe [--remove]`, esquema `gvsd.repos/1`, 7 códigos de error nuevos; 301 tests.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
