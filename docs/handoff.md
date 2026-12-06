<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/actualizar-siguiente-i2mnhq` (sesión en la nube del 2026-12-05), al día con `version/0.1.0` = `0d3619e` (PR #4 de H3 fusionado con el CI en verde); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1: H3 cerrado y fusionado (PR #4; retro `docs/records/retro-2026-12-06-h3-cli.md`). H4 en curso: diseño cerrado en `docs/design/h4-skills.md` (Q-36 a Q-39 respondidas, todas «a»); B1 hecho (empaquetado con `pip install`, `gvsd skills install`, arreglo H3 B4; 441 tests). B2 hecho (texto de las skills `gvsd-send` y `gvsd-inbox`). B3 hecho: alta de `gw` (`Zeldris/Galivelop-workflow`) y `gart` (`Zeldris/galivelop-artifacts`); Peticiones enviadas **P-xva4sd** (a `gw`, `integracion`) y **P-d0qbrn** (a `gart`, `alta`), abiertas. H4 cumple su «cierra cuando»; falta la revisión del bloque y el PR a `version/0.1.0`. Presupuesto de compactaciones: 1 |
| **Último punto estable** | Arreglos de la revisión del bloque H4 (6 aceptados, 444 tests; gart vendorizado se instala como `gvsd._vendor.gart`). Check en verde; falta la retro y el PR |
| **Siguiente paso** | Cierre de H4: revisión y arreglos hechos (`c84f009`, `Findings: 6`). Retro decidida y aplicada (`docs/records/retro-2026-12-06-h4-skills.md`; barrido `SKL-1` para v0.2). Falta: marca de revisión, PR a `version/0.1.0` y fusionarlo con el CI en verde. Seguir P-xva4sd y P-d0qbrn con `gvsd show`; cerrar cada una con `gvsd close` tras comprobar su Entrega. Camino a `main`: rama de trabajo → PR a `version/0.1.0` → PR a `main` (regla en `AGENTS.md`, persona 2026-12-06). El barrido `CLI-1` queda para v0.2 (`docs/records/pending.md`). **Autorización de la persona (2026-12-05):** con el CI en verde, el agente fusiona él mismo los PR |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-06 — H3 B5: primera escritura real desde la nube en `zeldris/gvsd-data` (`repo add` → `96ae349`, repetirla no escribe); el acceso de una sesión en la nube, en `docs/design/h3-cli.md`; pendiente de Q-26 cerrado.
2. 2026-12-05 — H3 B2+B3 revisado: la red (fetch de la Entrega, etiquetas) sale del cerrojo del repo de datos, `fetch --prune`, sha abreviado que choca con una etiqueta es `usage`; 3 leves a pendientes; 398 tests.
3. 2026-12-05 — H3 B3: `deliver` (`gvsd/delivery.py`: commit subido, archivo en `origin/HEAD`, versión con aviso), versiones publicadas desde etiquetas solo para Esperas pendientes (`gvsd/versions.py`), `announce` con `duplicate`; 393 tests.
4. 2026-12-05 — H3 B2: `send`, `notify` y transiciones (`ack`, `accept --person`, `reject --person`, `close`, `withdraw`, `reply`, `wait`) comprobadas con `core.compute` (`not_allowed` con `error.reason`, motivo `clock`), `gvsd/views.py`; 348 tests.
5. 2026-12-05 — H3 B1 revisado: corto por defecto ajustado al esquema, alias `insteadOf` resuelto también sobre remotos de GitHub (privacidad), fallo de la marca `synced` tras el push solo avisa; 5 leves a pendientes; 305 tests.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
