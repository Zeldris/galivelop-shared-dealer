<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.3-sola` (desde `claude/v0.2-pulido`, al día con `main`); va por PR a `version/0.3.0` (creada desde `main` en `87f3eb5` y subida). Camino: PR a la rama de versión → PR a `main` → etiqueta |
| **Fase / tarea** | **Diseño de la v0.3, la app trabaja sola** (`docs/design/roadmap-1.0.md`): sincronización en segundo plano, notificación de escritorio al llegar algo al Buzón, aviso de versión nueva y actualización de la CLI copiada; con los leves `APP-3`. Ojo al término: «Aviso» es un Canal del glosario, la ventana del sistema necesita otro nombre. Presupuesto de compactaciones: 1. `P-wffbca` aceptada el 2026-12-11 (Q-77): manifiesto en la release v0.3.0. Abierta: **P-xva4sd** (a `gw`). `P-r0td7b` aceptada: copiar `gart/` cuando entregue `P-1xkevx` |
| **Último punto estable** | `main` en `87f3eb5` (PR #16): **v0.2.0 publicada** el 2026-12-11, etiqueta `v0.2.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` |
| **Siguiente paso** | Diseño de la v0.3, ronda 2: **Q-84 a Q-88** (modo Juego, texto de la Notificación, ventana abierta, tareas y orden, dependencias) a la espera de la persona. Ronda 1 (Q-77 a Q-83) decidida y escrita en `docs/design/v0.3.md`, ADR 0005 y el glosario (Vigía, Notificación); `P-wffbca` aceptada (MKT-1, con la release v0.3.0). Con las respuestas: cerrar `v0.3.md`, registros de tarea y empezar por APP-3. Sin ver a mano, y la v0.2 lo pedía: tema claro en la Deck y en Windows, y las fuentes en Windows (pendientes) |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.3 (la v0.2.0 ya está publicada). Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-11 — **v0.2.0 publicada**: PR #14 y #16 (`README.md` en beta 0.2) a `main`, etiqueta `v0.2.0` y Release verde.
2. 2026-12-11 — **v0.2 en `version/0.2.0`**: versión 0.2.0, revisión de bloque (los instaladores llevan las licencias OFL) y PR #12 fusionado (`4cede60`).
3. 2026-12-10 — **Barridos CLI-1, SKL-1 y APP-2** cerrados, revisados y fusionados en `claude/v0.2-pulido`; `skills install` guarda `SKILL.md.bak` de una skill editada a mano (por defecto) y no pisa la de un gvsd posterior. APP-2 sin probar en Windows.
4. 2026-12-10 — **v0.1.0 publicada**: PR #10 (cierre: versión 0.1.0, notas, plan hasta la 1.0.0) a `version/0.1.0` y PR #11 a `main` (`e5f0797`), etiqueta `v0.1.0` y Release verde con los tres instaladores. Abiertas `version/0.2.0` y `claude/v0.2-pulido`.
5. 2026-12-10 — Etiqueta `v0.1.0-a2` (`1fa78ca`) publicada como prerelease con notas en inglés. Antes: la AppImage daba Python por ausente (el `PYTHONHOME` de `AppRun` llegaba a los hijos), arreglado en `gvsd-app` y probado por la persona en la Deck con la AppImage del CI.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
