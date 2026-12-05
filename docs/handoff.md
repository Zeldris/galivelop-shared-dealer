<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/actualizar-siguiente-i2mnhq` (sesión en la nube del 2026-12-05), al día con `version/0.1.0` = `dfd855e` (PR #3 de H2 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H3: diseño cerrado (`docs/design/h3-cli.md`, Q-33 a Q-35 contestadas); B1 hecho y revisado (1 medio y 2 leves arreglados, 5 leves a pendientes); B2 hecho (`b33143d`, sin revisar: se revisa con B3, al pasar de 1000 líneas el bloque); en curso B3. Presupuesto de compactaciones: 1 |
| **Último punto estable** | H3 B2 (`b33143d`): `send`, `notify` y transiciones; 348 tests. Check en verde |
| **Siguiente paso** | H3 por bloques: B3 Entrega, versiones y `announce`; B4 `inbox`, `list`, `show`, `check` y esquemas; B5 escritura real desde la nube (Q-26), incluido el acceso de una sesión en la nube al repo de datos (pregunta de la persona: cómo se enteran los repos). **Autorización de la persona (2026-12-05):** con el CI en verde, el agente fusiona él mismo los PR (sigue haciendo falta la marca de revisión y la retro presentada) |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — H3 B2: `send`, `notify` y transiciones (`ack`, `accept --person`, `reject --person`, `close`, `withdraw`, `reply`, `wait`) comprobadas con `core.compute` (`not_allowed` con `error.reason`, motivo `clock`), `gvsd/views.py`; 348 tests.
2. 2026-12-05 — H3 B1 revisado: corto por defecto ajustado al esquema, alias `insteadOf` resuelto también sobre remotos de GitHub (privacidad), fallo de la marca `synced` tras el push solo avisa; 5 leves a pendientes; 305 tests.
3. 2026-12-05 — H3 B1: convenciones comunes de la CLI (`--json`, `--data`, `--repo`, `--via`, `--no-refresh`, stale), `gvsd/context.py` (Repo que actúa, Repos e ids), `gvsd/ops.py`, `repo add|list`, `subscribe [--remove]`, esquema `gvsd.repos/1`, 7 códigos de error nuevos; 301 tests.
4. 2026-12-05 — H3: diseño en `docs/design/h3-cli.md` (convenciones, subcomandos, Entrega, versiones publicadas, `check`, módulos y tests); preguntas Q-33 a Q-35.
5. 2026-12-05 — H3: barrido de los leves de H2: alias `insteadOf` a GitHub en la comprobación de privacidad, `origin` sin dueño rechazado, mensaje de push con estado remoto desconocido, `OSError` envuelto, `git diff --cached` con 128 es error, `RecursionError` en `_visibility`, `http_status` → `http_get`; 233 tests.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
