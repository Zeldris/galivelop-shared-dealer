<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h6-instalador` (sesión en local del 2026-12-08), sale de `claude/h5-app` (`c6313ed`) con `origin/version/0.1.0` fusionada (`4257db7`, PR #7; `8d93511`, PR #8). Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, **H6 (primer arranque e instalador) empezado**: diseño en `docs/design/h6-instalador.md` (Q-48 a Q-53 contestadas, todas «a»: CLI dentro del instalador y copiada a `GVSD_HOME/cli/<versión>`, la app la lanza con `python -m gvsd`; lanzador propio en el PATH; vista Preparación; `release.yml` con AppImage, `.deb` y NSIS por usuario; versión compartida `0.1.0-alpha.2`/`0.1.0a2`, etiqueta `v0.1.0-a2`). Q-54 «a» (icono provisional) ya superada: están los recursos finales (R1 a R5). Petición abierta sin respuesta: **P-xva4sd** (a `gw`); **P-d0qbrn** (a `gart`) cerrada. **PUB** (lo público en inglés, Q-63 a Q-66) fusionada en `version/0.1.0` (PR #8). Presupuesto de compactaciones: 2 |
| **Último punto estable** | H6 paso 5 **probado en el CI** (`34f215d`, run `48158854770` de `release.yml`: check, AppImage + `.deb` y NSIS con sus pruebas de humo en verde; los paquetes quedan como artefactos 30 días). Arreglo: `AppRun` 0755 en la caché de `cargo-packager` antes de empaquetar. Q-62 a: `release.yml` se dispara con un push fuera de `main` que toca el empaquetado. Recursos del instalador (R1 a R5, `docs/marca.md`) entregados: P-2nwger, P-f74xyc. Revisión del bloque desde `982c5e7` hecha (1 media arreglada: `APPDIR` por un symlink; leves en pendientes). Antes: pasos 1 a 4 (ver Hecho) |
| **Siguiente paso** | Cerrar H6 hacia `version/0.1.0` con las tres fases (fases 1 y 2 hechas; retro `docs/records/retro-2026-12-10-h6-instalador.md` aprobada: Q-67 a, P1 hecho y revisado sin hallazgos (`agent/H6-apprun` fusionada: `gvsd-app --check-child-env` por `AppRun` en `release.yml`, en verde en el CI sobre `9879df3`); Q-68, `APP-2` apuntada. Marca de revisión puesta; PR #9 a `version/0.1.0` abierto, falta fusionarlo con CI en verde y confirmación de la persona). NSIS en Windows: sin probar a mano (pendiente de la persona). `P-r0td7b` aceptada: volver a copiar `gart/` cuando `gart` entregue `P-1xkevx` y entregar con `gvsd deliver`. Pendientes v0.2: `MARCA-1`, `MARCA-2`, `APP-1` |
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
