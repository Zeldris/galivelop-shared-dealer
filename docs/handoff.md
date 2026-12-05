<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/actualizar-siguiente-i2mnhq` (sesión en la nube del 2026-12-05), al día con `version/0.1.0` = `dfd855e` (PR #3 de H2 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H3: barrido de los seis leves de H2 hecho; falta el diseño de H3. Presupuesto de compactaciones: 1 |
| **Último punto estable** | Barrido de leves de H2 (233 tests), revisado en la sesión. Check en verde |
| **Siguiente paso** | Diseño de H3 (`docs/design/h3-*.md`, desde el plan de `docs/design/ddd.md`). **Autorización de la persona (2026-12-05):** con el CI en verde, el agente fusiona él mismo los PR (sigue haciendo falta la marca de revisión y la retro presentada) |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — H3: barrido de los leves de H2: alias `insteadOf` a GitHub en la comprobación de privacidad, `origin` sin dueño rechazado, mensaje de push con estado remoto desconocido, `OSError` envuelto, `git diff --cached` con 128 es error, `RecursionError` en `_visibility`, `http_status` → `http_get`; 233 tests.
2. 2026-12-05 — H2 fusionado en `version/0.1.0` por el PR #3 (`dfd855e`), con el CI en verde.
3. 2026-12-05 — H2 (Q-26) en la nube: con acceso de la app y `add_repo`, `init` daba `public_repo` con `Zeldris/gvsd-data` privado, porque el proxy de la sesión pone credenciales y la API responde 200; `gvsd/privacy.py` lee ahora el campo `private` (200 sin él: desconocido). Después, `init` clona el repo (`private: true`) y repetirlo no cambia nada; el permiso de escritura, comprobado con `git push --dry-run` desde el clon, sin subir nada.
4. 2026-12-05 — H2 (Q-26): desde local, `python3 -m gvsd init --create` creó el Repo de datos privado `Zeldris/gvsd-data` y dejó `config.json`; un segundo `init` da `created: false`.
5. 2026-12-05 — H2: Q-27 (no se guarda en `config.json` un remoto con credenciales del `origin`), Q-28 (`owner/nombre` en minúsculas en esquemas, Repo de datos, núcleo y derivación) y Q-29 (se conserva el prefijo del `origin`, p. ej. `/git/`); revisión con 3 hallazgos arreglados; 223 tests.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
