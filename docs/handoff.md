<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `chore/gw-init` (sale de `main` = `152d1a8`, README vacío) |
| **Fase / tarea** | Fase 1, DDD inicial (F1): **hecho** ([`docs/design/ddd.md`](design/ddd.md)); la persona dio el visto bueno al §7 (2026-12-05). Fases antes de `main` para el PR de `chore/gw-init`: 1 revisión hecha (sin código propio, `Findings: 0`); 2 retro y gasto escritos en [`retro-2026-12-05-ddd-inicial.md`](records/retro-2026-12-05-ddd-inicial.md), **pendientes de la decisión de la persona** (P1-P3 y tres propuestas al flujo) |
| **Último punto estable** | El commit de esta rama que instala el flujo, la licencia doble y la bitácora |
| **Siguiente paso** | Apuntar la decisión de la persona en el `**Estado:**` de la retro y aplicar lo aprobado; luego `reviewed.sh`, push, descripción del PR con la skill `pr` y crear el PR `chore/gw-init` → `main` (fusionar solo con CI en verde y confirmación de la persona). Después, rama de versión 0.1 y H1 |
| **Check** | `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`: verde (aún sin código ni tests propios: deuda hasta fijar el stack en el DDD) |

## Para la próxima publicación

PR `chore/gw-init` → `main` con el flujo instalado. Flujo de ramas acordado tras el DDD: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — DDD inicial: repaso de los repos, dos rondas de preguntas (Q-1 a Q-18), glosario, ADR 0001-0003
   y `docs/design/ddd.md`. Nombre: GVSDealer (Galivelop Share Dealer), prefijo `gvsd`.
2. 2026-12-05 — Repo creado (público, `Zeldris/galivelop-shared-dealer`), `main` con README vacío y Galivelop-workflow
   v0.10.1 aplicado con `/gw-init` (licencia MIT + CC BY-NC-SA 4.0).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
