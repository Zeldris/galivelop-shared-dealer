<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.2-pulido` (sesión en local del 2026-12-10), sale de `version/0.2.0`, creada desde `main` en `e5f0797` (la v0.1.0). Camino: PR a `version/0.2.0` → PR a `main` → etiqueta `v0.2.0` |
| **Fase / tarea** | **v0.2: pulido** (plan en `docs/design/roadmap-1.0.md`, Q-69 a Q-75). Barridos `CLI-1`, `SKL-1`, `APP-2` y `APP-1` hechos (revisados y fusionados, 2026-12-11); quedan `MARCA-1` (tema claro que sigue al sistema) y `MARCA-2` (fuentes dentro del binario); el test inestable de H6; notas de la release desde `docs/releases/<etiqueta>.md` y `SHA256SUMS`. Q-74: nada más antes de la 1.0; Q-75: se queda la copia `SKILL.md.bak`. Las imágenes y voces que hagan falta se piden a Galivelop IG y VG sin consultar (`docs/marca.md`). Petición abierta sin respuesta: **P-xva4sd** (a `gw`). `P-r0td7b` aceptada: volver a copiar `gart/` cuando `gart` entregue `P-1xkevx`. Requisito nuevo sin fase, pendiente de diseño: `EQUIPOS` (pendientes; permisos por correo sobre un Repo de datos central). Presupuesto de compactaciones: 2 (llevadas: 0) |
| **Último punto estable** | `main` en `e5f0797` (PR #11): **v0.1.0 publicada** el 2026-12-10, etiqueta `v0.1.0`, Release verde con AppImage, `.deb` e instalador NSIS; notas de `docs/releases/v0.1.0.md` puestas en GitHub |
| **Siguiente paso** | **MARCA-1**: hecho en `agent/MARCA-1-tema-claro` (`c81eb71`, solo en local, sin fusionar), en revisión; fusionar con sus arreglos. **Q-76 a** contestada: un subagente añade `mundy` en Linux (`agent/MARCA-1-linux`, sobre `c81eb71`); revisar y fusionar esa rama, que lleva las dos. Falta verlo en Windows y en la Deck (la persona). Después **MARCA-2** (fuentes dentro del binario) |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.2 en `version/0.2.0` (la v0.1.0 ya está en `main`). Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-10 — **Barridos CLI-1, SKL-1 y APP-2** cerrados, revisados y fusionados en `claude/v0.2-pulido`; `skills install` guarda `SKILL.md.bak` de una skill editada a mano (por defecto) y no pisa la de un gvsd posterior. APP-2 sin probar en Windows.
2. 2026-12-10 — **v0.1.0 publicada**: PR #10 (cierre: versión 0.1.0, notas, plan hasta la 1.0.0) a `version/0.1.0` y PR #11 a `main` (`e5f0797`), etiqueta `v0.1.0` y Release verde con los tres instaladores. Abiertas `version/0.2.0` y `claude/v0.2-pulido`.
3. 2026-12-10 — Etiqueta `v0.1.0-a2` (`1fa78ca`) publicada como prerelease con notas en inglés. Antes: la AppImage daba Python por ausente (el `PYTHONHOME` de `AppRun` llegaba a los hijos), arreglado en `gvsd-app` y probado por la persona en la Deck con la AppImage del CI.
4. 2026-12-10 — Ramas al día y `version/0.1.0` (PR #8, PUB) fusionada en `claude/h6-instalador` (preguntas de PUB renumeradas a Q-63..Q-66); descripción del repo y notas de la release v0.1.0-a1 puestas en inglés en GitHub con confirmación de la persona (PUB cerrada).
5. 2026-12-08 — La persona confirma las 9 decisiones por defecto del paso 4 de H6 y las 4 del paso 5; Q-62 a: release.yml se prueba con un push a la rama que toca el empaquetado.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
