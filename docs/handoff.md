<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.4-equipos` (desde `main` fusionada, 2026-12-13); diseño de la v0.4 Equipos; irá por PR a `version/0.4.0` |
| **Fase / tarea** | **v0.4, Equipos**: diseño cerrado el 2026-12-13 (Q-89 a Q-95, según la recomendación) en [`docs/design/v0.4.md`](design/v0.4.md), ADR 0006 y glosario (Miembro, Permiso). Tareas en orden: `MARCA-3` → `VIG-2` → `EQP-1` → `EQP-2` → `EQP-3` (registros en `docs/tasks/`); `MARCA-3` hecha y subida (CI verde); `EQP-1` hecha (núcleo de Equipos, `gvsd/members.py`); `EQP-2` hecha (CLI de Equipos); `EQP-3` hecha en código (la app muestra `actor.email` en cada evento; filtrado y Vigía ya salen de la CLI), falta la prueba a mano con dos personas; `VIG-2` hecha (los diez leves, commits `f58273c`..`18c3764`; sin probar en máquina real: SIGTERM en la Deck y reintento en Windows) |
| **Último punto estable** | `main` en `57887d0` (PR #19 y #20): **v0.3.0 publicada** el 2026-12-13, etiqueta `v0.3.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`); `P-wffbca` entregada (`gvsd deliver`, commit `9da506a`) |
| **Siguiente paso** | Revisión del bloque EQP-1..3 hecha (7 medios, 4 leves; leves en `pending.md`); medios 1, 3, 4, 5 y 7 arreglados y commiteados (`df3fe9e`); un segundo worker hace 2 y 6 (en el árbol, sin commit), Q-96 y Q-97 respondidas «a» (medio 2: la CLI lee el correo del clon del Repo de datos y la ayuda dice `--global`; medio 6: `repos/` exige Miembro), por hacer tras el worker; falta el commit con `Findings: 7`; luego cierre de la v0.4 (PR a `version/0.4.0`). La prueba a mano de EQP-3 (dos personas, una de fuera) la hace la persona. Pendientes de la persona: pruebas a mano en Windows (NSIS, registro, foco) y las de la v0.2 |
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
