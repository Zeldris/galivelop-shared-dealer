<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h2-repo-datos` (sale de `version/0.1.0` = `fa1a762`, con H1 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H2 (repo de datos y sincronización), especificación en [`docs/design/h2-repo-datos.md`](design/h2-repo-datos.md). Trozos A (errors, git, lock, home, privacy) y B (`datarepo.py`, esquema `gvsd.data.1`) revisados y fusionados; falta C (`cli.py`, `__main__.py`, `init`). Presupuesto de compactaciones: 1 |
| **Último punto estable** | PR #2 (H1: esquemas `gvsd.*`, núcleo y Buzón; 76 tests) fusionado en `version/0.1.0` el 2026-12-05 (`fa1a762`) con CI en verde y confirmación de la persona |
| **Siguiente paso** | Repartir C (`gw-worker` Sonnet `medium`, en worktree, con revisión antes de fusionar). Para C: `init` guarda en `config.json` el remoto ya resuelto y no muestra la contraseña de un `origin` con token. Dudas para la persona: `owner/nombre` con proxy `…/git/o/r` pierde `/git/` (recomendado: sustituir los dos últimos componentes); `config.json` roto da `no_data_repo` y `a/b` es `owner/nombre` (recomendado: dejarlo). ¿Normalizar `owner/nombre` a minúsculas? (hoy se rechaza la ruta que solo difiere en mayúsculas). Al cerrar H2, la persona comprueba la nube (Q-26) |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — H2: especificación `docs/design/h2-repo-datos.md`, ADR 0004 (escritura solo en el remoto, reintento rehaciendo la operación), «Repo de datos» en el glosario.
2. 2026-12-05 — H1: arreglados 3 hallazgos de la revisión de cierre (ULID de más de 48 bits rechazado en los esquemas, tests del Buzón, README).
3. 2026-12-05 — H1: `gvsd/inbox.py` (`build_inbox(result, repo, at)`: documento `gvsd.inbox/1` validado en los tests) y `tests/test_inbox.py`.
4. 2026-12-05 — H1: arreglados 6 hallazgos de la revisión del núcleo (versiones mal formadas, contrato de `versions`, `duplicate_id`, tests de orden de comprobaciones).
5. 2026-12-05 — H1: `gvsd/core.py` (`compute(events, versions)`: estados, Esperas de versión, eventos contradictorios e ignorados con motivo) y `tests/test_core.py`.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
