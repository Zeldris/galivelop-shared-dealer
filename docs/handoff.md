<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h6-instalador` (sesión en local del 2026-12-08), sale de `claude/h5-app` (`c6313ed`) con `origin/version/0.1.0` fusionada (`4257db7`, PR #7; `8d93511`, PR #8). Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, **H6 (primer arranque e instalador) empezado**: diseño en `docs/design/h6-instalador.md` (Q-48 a Q-53 contestadas, todas «a»: CLI dentro del instalador y copiada a `GVSD_HOME/cli/<versión>`, la app la lanza con `python -m gvsd`; lanzador propio en el PATH; vista Preparación; `release.yml` con AppImage, `.deb` y NSIS por usuario; versión compartida `0.1.0-alpha.2`/`0.1.0a2`, etiqueta `v0.1.0-a2`). Q-54 contestada «a» (icono provisional: cuadrado #4391d7 con el chaflán, sin letras, PNG y .ico generados por script, solo para empaquetar; se corrige `docs/marca.md`). Peticiones abiertas sin respuesta: **P-xva4sd** (a `gw`) y **P-d0qbrn** (a `gart`). **PUB** (lo público en inglés, Q-63 a Q-66) fusionada en `version/0.1.0` (PR #8). Presupuesto de compactaciones: 2 |
| **Último punto estable** | H6 paso 5 **probado en el CI** (`34f215d`, run `48158854770` de `release.yml`: check, AppImage + `.deb` y NSIS con sus pruebas de humo en verde; los paquetes quedan como artefactos 30 días). Arreglo: `AppRun` 0755 en la caché de `cargo-packager` antes de empaquetar. Q-62 a: `release.yml` se dispara con un push fuera de `main` que toca el empaquetado. Recursos del instalador en `docs/marca.md` (R1 a R5) pedidos: P-2nwger, P-f74xyc. Antes: pasos 1 a 4 (ver Hecho) |
| **Siguiente paso** | Revisión del bloque `c2f84ea...982c5e7` hecha (2 medios del humo de `release.yml` arreglados; leves en pendientes). Recursos de P-2nwger/P-f74xyc copiándose en `agent/H6-recursos` (revisar y fusionar). 1) Paso 6 del «Orden de trabajo» de `docs/design/h6-instalador.md`: revisión del bloque desde `c2f84ea` (paso 5, `release.yml`, `tools/icono.py`, `tools/version.py`, `tools/shot.sh`/`tools/sheet.sh`), arreglos, etiqueta `v0.1.0-a2` (con confirmación de la persona) y prueba de la persona en la Deck (AppImage del artefacto) y Windows (NSIS). 2) Con la Entrega de **P-2nwger** (Portal, R1) y **P-f74xyc** (Galivelop IG, R2 a R5): copiar a `app/crates/gvsd-app/assets/`, ponerlos en `[package.metadata.packager.nsis]` y `gvsd close`. Pendientes v0.2: `MARCA-1`, `MARCA-2`, `MARCA-R`, `APP-1` |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-10 — Ramas al día y `version/0.1.0` (PR #8, PUB) fusionada en `claude/h6-instalador` (preguntas de PUB renumeradas a Q-63..Q-66); descripción del repo y notas de la release v0.1.0-a1 puestas en inglés en GitHub con confirmación de la persona (PUB cerrada).
2. 2026-12-08 — La persona confirma las 9 decisiones por defecto del paso 4 de H6 y las 4 del paso 5; Q-62 a: release.yml se prueba con un push a la rama que toca el empaquetado.
3. 2026-12-08 — H6 pasos 1 a 3: versión compartida y `tools/version.py`; `gvsd-client` con programa + argumentos previos + entorno; crate `gvsd-setup` (`gvsd_home`, `find_python`, `install_cli`, lanzadores del PATH con marca, PATH del usuario en Windows, `.desktop` de la AppImage); bloque del paso 3 revisado (`6e850f9`, `Findings: 1`, estado `Shadowed`)
4. 2026-12-08 — Q-61 a: anonimización del repo público: licencias con «Galivelop and Zeldris» sin email, allowEmails vacío y commits con el email noreply de GitHub; el historial no se reescribe.
5. 2026-12-08 — Flujo a 0.10.2 (Q-55..Q-59), clave gvsd encendida (venv en ~/.local/share/gvsd-venv, skills gvsd-inbox y gvsd-send) y Q-60: tools/cargo.sh usa el cargo del sistema solo si hay cc.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
