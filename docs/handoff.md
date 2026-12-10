<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/cierre-v0.1.0` (sesión en local del 2026-12-10), sale de `origin/version/0.1.0` (`8981e93`) con `claude/h6-instalador` fusionada. Camino: PR a `version/0.1.0` → PR a `main` → etiqueta `v0.1.0` en `main` |
| **Fase / tarea** | **Cierre de la v0.1** (H1 a H6 hechos). La persona confirmó el 2026-12-10 que las pruebas en Windows y en la Deck pasaron (H6 cerrado; sus entradas, fuera de pendientes). Versión subida a `0.1.0` (`gvsd/__init__.py`, `app/Cargo.toml`, `gvsd-app/Cargo.toml`, `Cargo.lock`) y notas en `docs/releases/v0.1.0.md`. Después: plan hasta la 1.0.0 (fin de la beta), preguntas en `docs/questions.md`. Petición abierta sin respuesta: **P-xva4sd** (a `gw`). `P-r0td7b` aceptada: volver a copiar `gart/` cuando `gart` entregue `P-1xkevx`. Presupuesto de compactaciones: 1 |
| **Último punto estable** | `version/0.1.0` en `8981e93` (PR #9, H6). Fase 1 del cierre: sin código desde la última revisión de bloque (`9879df3`); retro y `gw-opt-tokens` de H6, del 2026-12-10 |
| **Siguiente paso** | Check, marca de revisión y PR de `claude/cierre-v0.1.0` a `version/0.1.0`; luego PR `version/0.1.0` → `main` y etiqueta `v0.1.0` (confirmado por la persona el 2026-12-10: «cerramos ya esta versión»). Después, decidir el plan hasta la 1.0.0 (propuesta: 0.2 pulido, 0.3 sincronización y avisos, 0.4 pedido de activos, 0.5 cambios de contrato, 0.6 propuestas al flujo y consultas, 0.7 paneles ADE/GVTerm, 0.8–0.9 compatibilidad, copias y guía; preguntas Q-69 a Q-74) y escribirlo en `docs/design/roadmap-1.0.md` |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-10 — Etiqueta `v0.1.0-a2` (`1fa78ca`) publicada como prerelease con notas en inglés. Antes: la AppImage daba Python por ausente (el `PYTHONHOME` de `AppRun` llegaba a los hijos), arreglado en `gvsd-app` y probado por la persona en la Deck con la AppImage del CI.
2. 2026-12-10 — Ramas al día y `version/0.1.0` (PR #8, PUB) fusionada en `claude/h6-instalador` (preguntas de PUB renumeradas a Q-63..Q-66); descripción del repo y notas de la release v0.1.0-a1 puestas en inglés en GitHub con confirmación de la persona (PUB cerrada).
3. 2026-12-08 — La persona confirma las 9 decisiones por defecto del paso 4 de H6 y las 4 del paso 5; Q-62 a: release.yml se prueba con un push a la rama que toca el empaquetado.
4. 2026-12-08 — H6 pasos 1 a 3: versión compartida y `tools/version.py`; `gvsd-client` con programa + argumentos previos + entorno; crate `gvsd-setup` (`gvsd_home`, `find_python`, `install_cli`, lanzadores del PATH con marca, PATH del usuario en Windows, `.desktop` de la AppImage); bloque del paso 3 revisado (`6e850f9`, `Findings: 1`, estado `Shadowed`)
5. 2026-12-08 — Q-61 a: anonimización del repo público: licencias con «Galivelop and Zeldris» sin email, allowEmails vacío y commits con el email noreply de GitHub; el historial no se reescribe.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
