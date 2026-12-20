# CON-1 · Tipo de petición consulta: esquema, CLI y Buzón

## Goal

Una pregunta («¿cómo funciona X?») a otro Repo como Tipo de petición `consulta` de la Petición, sin Canal nuevo, con la
respuesta en texto en la Entrega ([`v0.7.md`](../design/v0.7.md), decisiones 4 y 5).

## Scope

`send --type consulta` con `--path`, `--commit` y `--deadline`; `deliver --answer` y `--answer-file`; núcleo, esquemas,
vistas, Buzón, skills y docs. Fuera: archivos o varias preguntas, la app (PRO-2).

## Acceptance

- [x] Ciclo send consulta, ack, accept, `deliver --answer`, close, con `show` e `inbox` que muestran tipo, alcance,
  plazo y respuesta.
- [x] Errores con su motivo: opciones de consulta con otro tipo, plazo mal formado, `--answer` con otras opciones,
  Consulta entregada con commit, `answer` en una Petición que no es consulta.
- [ ] Revisión del bloque.

## Files

`gvsd/core.py`, `gvsd/ops.py`, `gvsd/cli.py`, `gvsd/delivery.py`, `gvsd/views.py`, `gvsd/inbox.py`,
`gvsd/schemas/gvsd.event.1.schema.json`, `gvsd/schemas/gvsd.message.1.schema.json`,
`gvsd/schemas/gvsd.inbox.1.schema.json`, `gvsd/skills/gvsd-send/SKILL.md`, `gvsd/skills/gvsd-inbox/SKILL.md`,
`.claude/skills/gvsd-send/SKILL.md`, `.claude/skills/gvsd-inbox/SKILL.md`, `GLOSSARY.md`, `docs/design/ddd.md`,
`docs/design/h3-cli.md`, `tests/test_cli_consulta.py`, `tests/test_core.py`, `tests/test_inbox.py`,
`tests/test_schemas.py`

## Change log

- Datos del `created`: `paths`, `commit`, `deadline`; Entrega `{"answer": texto}`. Buzón: `deadline` en cada item.
- El núcleo valida (`bad_content`) la ruta relativa, el plazo y que `answer` y Consulta vayan juntos.

## Verification

Check completo del proyecto; `tests/test_cli_consulta.py` recorre el ciclo y los errores.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
