<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.5-tras-eqp4` (desde `version/0.5.0`); EQP-4 fusionada en `version/0.5.0` (PR #25, `04fa179`, CI verde, 2026-12-14). `GART-1` en el [PR #26](https://github.com/Zeldris/galivelop-shared-dealer/pull/26) fusionado en `version/0.5.0` (`065b87f`, CI verde, 2026-12-14) |
| **Fase / tarea** | **v0.4, Equipos**: diseño cerrado el 2026-12-13 (Q-89 a Q-95, según la recomendación) en [`docs/design/v0.4.md`](design/v0.4.md), ADR 0006 y glosario (Miembro, Permiso). Tareas en orden: `MARCA-3` → `VIG-2` → `EQP-1` → `EQP-2` → `EQP-3` (registros en `docs/tasks/`); `MARCA-3` hecha y subida (CI verde); `EQP-1` hecha (núcleo de Equipos, `gvsd/members.py`); `EQP-2` hecha (CLI de Equipos); `EQP-3` hecha en código (la app muestra `actor.email` en cada evento; filtrado y Vigía ya salen de la CLI), falta la prueba a mano con dos personas; `VIG-2` hecha (los diez leves, commits `f58273c`..`18c3764`; sin probar en máquina real: SIGTERM en la Deck y reintento en Windows) |
| **Último punto estable** | `main` en `f2d79bb` (PR #24): **v0.4.0 publicada** el 2026-12-13, etiqueta `v0.4.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`) |
| **Siguiente paso** | v0.5: petición `P-r0td7b` (volver a vendorizar `gart`) **bloqueada**: el 2026-12-14 `P-1xkevx` seguía aceptada sin entregar y `main` de gart con la descripción vieja de `grun`; volver a mirar con `gvsd show P-1xkevx`. Vuelto a mirar el mismo día (ni `main` ni `v/0.2.0` de gart cambiados; check en verde): esperando la respuesta de la persona sobre qué hacer mientras (pregunta abierta en `questions.py list`). `GART-1` hecha (`gart/` recopiada de `origin/v/0.2.0` de gart, `0d26517`; `gvsd/schemas/` con `owner="gvsd"`, `P-d0qbrn`). Probar el botón de actualizar con una 0.3 o 0.4 instalada ahora que hay una versión mayor publicada. Pendientes de la persona: prueba a mano de EQP-3 con dos personas, SIGTERM en la Deck y reintento en Windows (VIG-2), NSIS, registro y foco en Windows, y las de la v0.2 |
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
