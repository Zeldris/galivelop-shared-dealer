<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `chore/gw-init` (sale de `main` = `152d1a8`, README vacío) |
| **Fase / tarea** | Fase 1, DDD inicial (F1): **redactado** en [`docs/design/ddd.md`](design/ddd.md), con [`GLOSSARY.md`](../GLOSSARY.md), ADR [0001](adr/0001-almacen-en-repo-git-de-datos.md), [0002](adr/0002-mensajes-como-eventos-inmutables.md) y [0003](adr/0003-app-en-freya-sin-tauri.md) y las preguntas Q-1 a Q-18 contestadas. Pendiente que la persona lo lea y confirme las «decisiones tomadas por defecto» del §7 |
| **Último punto estable** | El commit de esta rama que instala el flujo, la licencia doble y la bitácora |
| **Siguiente paso** | Que la persona revise el DDD (sobre todo el §7); con su visto bueno, las tres fases antes de `main` y PR de `chore/gw-init` (flujo + DDD); luego crear la rama de versión 0.1 y empezar H1 (fijar el check del proyecto antes) |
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
