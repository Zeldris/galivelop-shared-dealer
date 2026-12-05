<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/actualizar-siguiente-i2mnhq` (sesión del 2026-12-05, al día con `claude/h2-repo-datos` = `835bef9`, que sale de `version/0.1.0` = `fa1a762`, con H1 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H2 (repo de datos y sincronización), [`docs/design/h2-repo-datos.md`](design/h2-repo-datos.md): implementado y fusionado en la rama; sin PR todavía. Presupuesto de compactaciones: 1 |
| **Último punto estable** | `5247add`: H2 completo en `claude/h2-repo-datos`, 216 tests y check en verde |
| **Siguiente paso** | En curso en `claude/actualizar-siguiente-i2mnhq`: aplicar Q-27, Q-28 y Q-29 (detalle en [`docs/records/pending.md`](records/pending.md)) con `gw-orchestrate-dealer` y revisión; luego la persona comprueba la nube (Q-26: `python3 -m gvsd init` en una sesión en la nube) y, hecho eso, PR de `claude/h2-repo-datos` a `version/0.1.0` (Q-32); después, H3 |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — H2: repo de datos y sincronización implementados (errors, git, lock, home, privacy, datarepo, esquema gvsd.data.1, cli con init), revisados por trozos y fusionados; 216 tests, cierre de escrituras simultáneas incluido.
2. 2026-12-05 — H2: especificación `docs/design/h2-repo-datos.md`, ADR 0004 (escritura solo en el remoto, reintento rehaciendo la operación), «Repo de datos» en el glosario.
3. 2026-12-05 — H1: arreglados 3 hallazgos de la revisión de cierre (ULID de más de 48 bits rechazado en los esquemas, tests del Buzón, README).
4. 2026-12-05 — H1: `gvsd/inbox.py` (`build_inbox(result, repo, at)`: documento `gvsd.inbox/1` validado en los tests) y `tests/test_inbox.py`.
5. 2026-12-05 — H1: arreglados 6 hallazgos de la revisión del núcleo (versiones mal formadas, contrato de `versions`, `duplicate_id`, tests de orden de comprobaciones).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
