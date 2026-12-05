<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h2-repo-datos` (sale de `version/0.1.0` = `fa1a762`, con H1 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H2 (repo de datos y sincronización: `init`, escribir con pull/push y reintento; cierra con dos escrituras simultáneas sin conflicto, en test con remoto local; `docs/design/ddd.md` §6). Especificación escrita: [`docs/design/h2-repo-datos.md`](design/h2-repo-datos.md) (Q-19 a Q-26 con las recomendaciones; ADR 0004). Implementación en curso: trozo A (errors, git, lock, home, privacy; 138 tests, check verde en su worktree) en la rama `agent/H2-base` (`a65d197`), **sin revisar ni fusionar y solo en local** (el `private-check` del `pre-push` rechaza `a65d197`; hay que arreglar ese commit sin subir antes de subir la rama; worktree en `.claude/worktrees/agent-a2746780a0fed766b`); faltan B (`datarepo.py`, esquema `gvsd.data.1`) y C (`cli.py`, `__main__.py`, `init`). Presupuesto de compactaciones: 1 |
| **Último punto estable** | PR #2 (H1: esquemas `gvsd.*`, núcleo y Buzón; 76 tests) fusionado en `version/0.1.0` el 2026-12-05 (`fa1a762`) con CI en verde y confirmación de la persona |
| **Siguiente paso** | Revisar `agent/H2-base` con `gw-reviewer` (diff `665f93b..a65d197`), arreglar, fusionar con `merge-branch.sh` y repartir B y luego C; Sonnet `medium`. Dudas del trozo A: `owner/nombre` toma solo protocolo y host del `origin` (con proxy `…/git/o/r` se pierde `/git/`; recomendado: sustituir los dos últimos componentes); `config.json` roto da `no_data_repo` y `a/b` se lee como `owner/nombre` (recomendado: dejarlo). Al cerrar H2, la persona comprueba la nube (Q-26) |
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
