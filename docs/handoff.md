<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h2-repo-datos` (sale de `version/0.1.0` = `fa1a762`, con H1 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H2 (repo de datos y sincronización: `init`, escribir con pull/push y reintento; cierra con dos escrituras simultáneas sin conflicto, en test con remoto local; `docs/design/ddd.md` §6). Especificación en curso: ronda 1 de preguntas (Q-19 a Q-26 en `docs/questions.md`) a la espera de la persona. Presupuesto de compactaciones: 1 |
| **Último punto estable** | PR #2 (H1: esquemas `gvsd.*`, núcleo y Buzón; 76 tests) fusionado en `version/0.1.0` el 2026-12-05 (`fa1a762`) con CI en verde y confirmación de la persona |
| **Siguiente paso** | Apuntar las respuestas a Q-19..Q-26 (`questions.py answer`), siguiente ronda si hace falta y escribir la especificación `docs/design/h2-repo-datos.md` con Opus `high` (`grilling` + `domain-modeling`; decisiones a la persona). Tras `/clear`, el reparto con `gw-orchestrate-dealer` en Sonnet `medium` |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — H1: arreglados 3 hallazgos de la revisión de cierre (ULID de más de 48 bits rechazado en los esquemas, tests del Buzón, README).
2. 2026-12-05 — H1: `gvsd/inbox.py` (`build_inbox(result, repo, at)`: documento `gvsd.inbox/1` validado en los tests) y `tests/test_inbox.py`.
3. 2026-12-05 — H1: arreglados 6 hallazgos de la revisión del núcleo (versiones mal formadas, contrato de `versions`, `duplicate_id`, tests de orden de comprobaciones).
4. 2026-12-05 — H1: `gvsd/core.py` (`compute(events, versions)`: estados, Esperas de versión, eventos contradictorios e ignorados con motivo) y `tests/test_core.py`.
5. 2026-12-05 — H1: arreglados 4 hallazgos leves de la revisión de esquemas e ids (validate no lanza con claves no str, rango de `format_instant`, Aviso sin `request_type` en el Buzón, tests de rechazo anidados).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
