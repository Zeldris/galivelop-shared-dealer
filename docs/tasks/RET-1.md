# RET-1 · Plazo en toda Petición y Retraso en el Buzón

## Goal

Que lo parado se vea: Plazo en toda Petición y la marca **Retraso** (Plazo vencido o N días sin moverse) en el Buzón
de Origen y Destino ([`v0.8.md`](../design/v0.8.md), decisiones 2 a 4, Q-136 a Q-138).

## Scope

`gvsd send --deadline` con cualquier Tipo de petición (hoy solo `consulta`); evento nuevo `deadline` y orden
`gvsd deadline <id> <fecha>`, solo del Origen. El Plazo vence el día siguiente a su fecha si la Petición no está
entregada ni es final. Días sin moverse: 7 por defecto, un valor por Repo de datos (en `gvsd.data/1`, con orden para
cambiarlo); cuentan desde `stamp` y solo en estados donde alguien tiene que actuar (no en espera ni finales). El
Buzón (`gvsd.inbox/1` y `gvsd.inboxes/1`) lleva cada mensaje en Retraso con su tipo (`overdue`, `idle`) y desde
cuándo, también para el Repo que no tiene acción en él; `show` y el texto de `inbox` lo dicen. Skills `gvsd-send` y
`gvsd-inbox`. Fuera: la app y la Notificación (APP-5).

## Acceptance

- [ ] Ciclo con Plazo: `send --deadline`, `deadline` del Origen, `deadline` del Destino rechazado con su motivo.
- [ ] Retraso `overdue` el día siguiente al Plazo y no antes; desaparece al entregar.
- [ ] Retraso `idle` a los N días, no en espera ni en finales; N leído del Repo de datos.
- [ ] El Origen ve en su Buzón las Peticiones en Retraso aunque no tenga acción.
- [ ] Esquemas validados; un Repo de datos de la 0.7 se lee igual (sin Plazo ni N: 7).
- [ ] Revisión del bloque.

## Files

`gvsd/core.py`, `gvsd/ops.py`, `gvsd/cli.py`, `gvsd/inbox.py`, `gvsd/views.py`, `gvsd/datarepo.py`,
`gvsd/schemas/gvsd.event.1.schema.json`, `gvsd/schemas/gvsd.message.1.schema.json`,
`gvsd/schemas/gvsd.inbox.1.schema.json`, `gvsd/schemas/gvsd.inboxes.1.schema.json`,
`gvsd/schemas/gvsd.data.1.schema.json`, `gvsd/skills/gvsd-send/SKILL.md`, `gvsd/skills/gvsd-inbox/SKILL.md`,
`.claude/skills/gvsd-send/SKILL.md`, `.claude/skills/gvsd-inbox/SKILL.md`, `docs/design/h3-cli.md`,
`tests/test_core.py`, `tests/test_inbox.py`, `tests/test_cli_messages.py`, `tests/test_schemas.py`

## Change log

## Verification

Check completo del proyecto; tests con reloj inyectado para el día del vencimiento y los N días.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
