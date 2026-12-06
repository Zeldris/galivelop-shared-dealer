<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/actualizar-siguiente-i2mnhq` (sesión en la nube del 2026-12-05), al día con `version/0.1.0` = `dfd855e` (PR #3 de H2 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H3: diseño cerrado (`docs/design/h3-cli.md`, Q-33 a Q-35 contestadas); B1 hecho y revisado (1 medio y 2 leves arreglados, 5 leves a pendientes); B2 (`b33143d`) y B3 (`9b34831`) hechos; revisión del bloque B2+B3 cerrada (`44cc235`, `Findings: 3`: el medio y 2 leves arreglados, 3 leves a pendientes); B4 hecho (`inbox`, `list`, `show`, `check`, esquemas `gvsd.message/1` y `gvsd.list/1`, `tests/test_cli_read.py`: la cobertura casa con «Leer» y «`gvsd check`» del diseño; 429 tests); revisión del bloque B4 cerrada (`Findings: 1`: el medio y el leve de la misma causa arreglados en `gvsd/views.py`; 2 leves a pendientes); B5 hecho: primera escritura real desde la nube (`repo add` → `96ae349` en `zeldris/gvsd-data`), con lo que H3 cumple «Cierra cuando». Presupuesto de compactaciones: 1 |
| **Último punto estable** | H3 B5: escritura real desde la nube apuntada en `docs/design/h3-cli.md`; 432 tests. Check en verde |
| **Siguiente paso** | Cierre de H3 hacia `version/0.1.0`: revisión del diff desde `3bfcf75` (solo docs: trivial), `gw-opt-tokens` y `retro` presentadas a la persona, `reviewed.sh`, PR con la skill `pr`. **Autorización de la persona (2026-12-05):** con el CI en verde, el agente fusiona él mismo los PR (sigue haciendo falta la marca de revisión y la retro presentada) |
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
