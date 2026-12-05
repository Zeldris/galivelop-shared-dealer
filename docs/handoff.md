<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h1-nucleo` (sale de `version/0.1.0` = `main` = `216f115`); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H1 (esquemas locales `gvsd.repo/1`, `gvsd.event/1`, `gvsd.inbox/1` y núcleo que calcula el estado a partir de los eventos; ver [`docs/design/ddd.md`](design/ddd.md) §6): sin empezar |
| **Último punto estable** | PR #1 (flujo + DDD inicial) fusionado en `main` el 2026-12-05 con CI en verde y confirmación de la persona |
| **Siguiente paso** | Fijar el stack y el check del proyecto (Python ≥3.10 sin dependencias, tests con `unittest`, en `AGENTS.md` «Reglas del proyecto» y en el CI), y empezar H1 con la skill `gw-orchestrate-dealer` |
| **Check** | `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`: verde (aún sin código ni tests propios: se fijan al empezar H1) |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — PR #1 fusionado en `main` (`216f115`): flujo v0.10.1 y DDD inicial; creada `version/0.1.0`.
2. 2026-12-05 — DDD inicial: repaso de los repos, dos rondas de preguntas (Q-1 a Q-18), glosario, ADR 0001-0003
   y `docs/design/ddd.md`. Nombre: GVSDealer (Galivelop Share Dealer), prefijo `gvsd`.
3. 2026-12-05 — Repo creado (público, `Zeldris/galivelop-shared-dealer`), `main` con README vacío y Galivelop-workflow
   v0.10.1 aplicado con `/gw-init` (licencia MIT + CC BY-NC-SA 4.0).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
