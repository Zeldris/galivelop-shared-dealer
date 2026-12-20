# PRO-1 · Canal Propuesta al flujo: núcleo, esquemas, gvsd propose, Buzón y permisos

## Goal

El quinto Canal, **Propuesta al flujo** (`channel: "proposal"`), de un Repo al Repo del flujo
([`v0.7.md`](../design/v0.7.md), decisiones 1 a 3). `gvsd` transporta; el flujo decide.

## Scope

Decidido (Q-121 a Q-123); lo demás, por defecto y revisable:

- Letra de id corta: `R` (`ids.py`, `context.py`).
- `created`: `title`, `to` (el Repo del flujo), `body` (texto), `repos` (Repos afectados, opcional, `$defs/repos`), `commit`
  (opcional, `$defs/commit`). Sin Piezas, sin Espera, sin Entrega.
- Estados: `open` → `seen` (`ack`, Destino) → `accepted` | `rejected` (final) | `deferred` (los tres, solo persona,
  `accept`/`reject`/`defer`; `reject` y `defer` llevan `reason` obligatorio, no en blanco); `deferred` → `accepted` |
  `rejected`; `accepted` → `applied` (final; `apply` del Destino con `version`, la del flujo). `withdraw` del Origen
  mientras no sea final; `reply` del Origen y del Destino. Final: `rejected`, `applied`, `withdrawn`.
- Permisos (v0.4): el canal `proposal` entra donde hoy están los de `request`/`notice` en `members.py`, con `sends` y
  `receives` del canal.
- Sin Entrega ni Consumidores.

## Acceptance

- [x] Esquemas (`gvsd.event.1`, `gvsd.message.1`, `gvsd.list.1`, `gvsd.inbox.1` si hace falta) aceptan `proposal` y
      rechazan campos ajenos; validados con `gart`.
- [x] Núcleo: la tabla de transiciones de arriba, con sus motivos de ignorar (`wrong_repo`, `not_person`,
      `invalid_transition`, `after_final`, `channel_not_allowed`).
- [x] `gvsd propose <destino> --title … (--body|--body-file) [--repos a,b] [--commit <sha>]` crea la Propuesta;
      `ack`, `accept`, `reject --reason`, `defer --reason`, `apply --version`, `withdraw`, `reply` funcionan con sus
      permisos.
- [x] El Buzón (`inbox`) del Destino enseña la Propuesta abierta con su acción siguiente; `list --channel proposal`.
- [x] Tests nuevos del núcleo, de la CLI y de los permisos; el check entero en verde.
- [x] `docs/design/h1-nucleo.md` y `h3-cli.md` al día; `GLOSSARY.md` sin cambios salvo que haga falta.

## Files

`gvsd/core.py`, `gvsd/ids.py`, `gvsd/context.py`, `gvsd/members.py`, `gvsd/ops.py`, `gvsd/inbox.py`, `gvsd/views.py`,
`gvsd/cli.py`, `gvsd/schemas/gvsd.event.1.schema.json`, `gvsd/schemas/gvsd.message.1.schema.json`,
`gvsd/schemas/gvsd.inbox.1.schema.json`, `tests/test_core.py`, `tests/test_schemas.py`, `tests/test_ids.py`,
`tests/test_context.py`, `tests/test_members.py`, `tests/test_inbox.py`, `tests/test_cli_proposals.py`,
`docs/design/h1-nucleo.md`, `docs/design/h3-cli.md`.

## Change log

Partes: A (núcleo, esquemas, ids, permisos) y B (ops, CLI, Buzón, vistas, diseño).

- Parte A: `gvsd/core.py` (canal `proposal`, estados `deferred` y `applied`), `gvsd/ids.py`, `gvsd/context.py`, `gvsd/members.py`, los tres esquemas (`gvsd/schemas/gvsd.event.1.schema.json`, `gvsd/schemas/gvsd.message.1.schema.json`, `gvsd/schemas/gvsd.inbox.1.schema.json`) y `tests/test_core.py`, `tests/test_schemas.py`, `tests/test_ids.py`, `tests/test_context.py`, `tests/test_members.py`.
- Parte B: `gvsd propose`, `defer`, `apply` y `reject --reason` en `gvsd/ops.py` y `gvsd/cli.py`; Buzón y vistas (`gvsd/inbox.py`, `gvsd/views.py`, `tests/test_inbox.py`, `tests/test_cli_proposals.py`); sin cambios en `gvsd/core.py` ni en los esquemas.

## Verification

Check del proyecto (AGENTS.md).

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
