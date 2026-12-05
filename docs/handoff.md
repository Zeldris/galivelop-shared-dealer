<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h1-nucleo` (sale de `version/0.1.0` = `main` = `216f115`); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H1 (esquemas locales `gvsd.repo/1`, `gvsd.event/1`, `gvsd.inbox/1` y núcleo; especificación en [`docs/design/h1-nucleo.md`](design/h1-nucleo.md)): stack y check fijados, gart vendorizado en `gart/`, esquemas e ids hechos; núcleo de transiciones y Esperas hecho (`gvsd/core.py`); Buzón hecho (`gvsd/inbox.py`). Presupuesto de compactaciones: 1 |
| **Último punto estable** | `337d305`: H1 completo (esquemas, ids, núcleo, Buzón; 75 tests), revisado por trozos y al cierre (`Findings:` en `9ddc998`, `13f8782`, `337d305`), CI en verde |
| **Siguiente paso** | Cierre de H1: PR de `claude/h1-nucleo` a `version/0.1.0` (fase 3: `reviewed.sh` y la skill `pr`). Luego H2 en dos sesiones (retro H1, P1): primero la especificación `docs/design/h2-*.md` con Opus `high`; tras `/clear`, el reparto con Sonnet `medium` |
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
