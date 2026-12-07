<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h5-app` (sesión en local del 2026-12-07), sale de `claude/release-v0.1.0-a1` (`f2da2e7`: script de la nube y bitácora, aún sin PR a `version/0.1.0`; irá con el PR de H5). `claude/h2-repo-datos` queda abandonada. Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, **H5 (app Freya) empezado**: Esqueleto `app/` con CI en verde (`e291183`); diseño en `docs/design/h5-app.md` (reglas del ADE: Rust 1.100.1, `freya =0.5.4`, `app/` con `gvsd-client` y `gvsd-app`, fixtures de contrato generadas desde Python). Q-40 a Q-42 contestadas (a, a, a); Q-43 contestada (a: los valores de la CLI se enseñan tal cual en la v0.1). Peticiones abiertas sin respuesta (2026-12-07): **P-xva4sd** (a `gw`) y **P-d0qbrn** (a `gart`). Sigue H6 (instalador). Presupuesto de compactaciones: 1 |
| **Último punto estable** | Workflow `.github/workflows/app-binary.yml` (paso 5 de H5): `check.yml` no subía ningún binario, así que no había «binario del CI» que probar; ahora cada push que toca `app/` compila `gvsd-app` en `--release` y lo sube como artefacto `gvsd-app-linux-x86_64` (30 días). Cómo bajarlo: `docs/build.md` §Binarios para la Deck. Antes: arreglos de la revisión del bloque `3c23bf2..b15bfa2` (`bb76d6c`) |
| **Siguiente paso** | Marca de GVSD en H5 (Q-45 a, Q-46 a; tono pendiente en **Q-47**: a azul acero matiz 248 `#4391d7`/hondo `#2577bb`, b jade 174 `#0ca387`/`#08836c`): `docs/marca.md` al modo de `galivelop-ade/docs/marca.md` (hereda del Portal; recursos de imagen y voz apuntados para los generadores), tokens en `gvsd-app` (hoy seis RGB en `views.rs`) y Mensajes con Id completo y nombres cortos. Prueba de lectura con el repo real (2026-12-07) bien; acciones y táctil, la persona. Luego el PR de H5 a `version/0.1.0` («Antes de ir a `main`»). Autorización (2026-12-05): con el CI en verde, el agente fusiona los PR |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-07 — Alta en bloque en `zeldris/gvsd-data` de los 17 repos de Zeldris que faltaban (todos menos `gvsd-data` y `Zeldris`) con `gvsd repo add`, nombre corto por defecto: 20 repos dados de alta.
2. 2026-12-07 — Pre-release v0.1.0-a1: `gvsd.__version__` = `0.1.0a1` (PR #6), etiqueta `v0.1.0-a1` en `bdfed97` y GitHub release como pre-release; `gvsd` no la cuenta como versión publicada (no cumple Esperas de `0.1`).
3. 2026-12-06 — H3 B5: primera escritura real desde la nube en `zeldris/gvsd-data` (`repo add` → `96ae349`, repetirla no escribe); el acceso de una sesión en la nube, en `docs/design/h3-cli.md`; pendiente de Q-26 cerrado.
4. 2026-12-05 — H3 B2+B3 revisado: la red (fetch de la Entrega, etiquetas) sale del cerrojo del repo de datos, `fetch --prune`, sha abreviado que choca con una etiqueta es `usage`; 3 leves a pendientes; 398 tests.
5. 2026-12-05 — H3 B3: `deliver` (`gvsd/delivery.py`: commit subido, archivo en `origin/HEAD`, versión con aviso), versiones publicadas desde etiquetas solo para Esperas pendientes (`gvsd/versions.py`), `announce` con `duplicate`; 393 tests.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
