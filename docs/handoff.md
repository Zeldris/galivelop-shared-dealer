<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `chore/gw-init` (sale de `main` = `152d1a8`, README vacío) |
| **Fase / tarea** | Fase 1, DDD inicial (F1): repaso hecho ([`docs/design/repaso-repos-2026-12-05.md`](design/repaso-repos-2026-12-05.md)); rondas 1 y 2 contestadas (nombre **GVSDealer**, Galivelop Share Dealer, prefijo `gvsd`; lo demás según la recomendación); [`GLOSSARY.md`](../GLOSSARY.md), [ADR 0001](adr/0001-almacen-en-repo-git-de-datos.md) y [ADR 0002](adr/0002-mensajes-como-eventos-inmutables.md) escritos. **Abierta Q-12**: la persona duda entre Tauri y algo más ligero para la app (el ADE usa Freya); se está leyendo el spike T1 del ADE para comparar |
| **Último punto estable** | El commit de esta rama que instala el flujo, la licencia doble y la bitácora |
| **Siguiente paso** | Comparar para la persona Tauri, Freya y opciones más ligeras con las cifras del spike T1 del ADE (`galivelop-ade/docs/adr/0006-rust-and-freya.md`, `galivelop-ade-spike/spike/`; leer con subagente) y cerrar Q-12; luego redactar `docs/design/ddd.md` |
| **Check** | `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`: verde (aún sin código ni tests propios: deuda hasta fijar el stack en el DDD) |

## Para la próxima publicación

PR `chore/gw-init` → `main` con el flujo instalado. Flujo de ramas acordado tras el DDD: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — Repo creado (público, `Zeldris/galivelop-shared-dealer`), `main` con README vacío y Galivelop-workflow
   v0.10.1 aplicado con `/gw-init` (licencia MIT + CC BY-NC-SA 4.0).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
