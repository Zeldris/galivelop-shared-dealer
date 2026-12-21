# ESP-1 · Espera de mensaje

## Goal

Decir «esta Petición espera a aquel mensaje» en el Repo de datos y no solo en la bitácora: **Espera de mensaje**,
hermana de la Espera de versión ([`v0.8.md`](../design/v0.8.md), decisiones 5 y 6, Q-139 y Q-140).

## Scope

`gvsd wait <id> <otro-id>` (el segundo argumento es un mensaje o `REPO@VERSION`) pone la Petición en espera hasta que
el otro mensaje esté entregado o cerrado; vuelve sola al estado del que salió. Si el otro mensaje se retira o se
rechaza, la Espera cae, la Petición vuelve a su estado y el Buzón dice por qué. Las dos Esperas, desde abierta, vista
y aceptada; las pone el Origen o el Destino. Sin ciclos (una Espera que se espera a sí misma, directa o no, es
`bad_content`). `show`, `inbox` y skills. Fuera: la app (APP-5).

## Acceptance

- [ ] Espera de mensaje desde abierta, vista y aceptada; vuelve al mismo estado al entregarse el otro mensaje.
- [ ] Espera de versión desde vista y aceptada, igual que desde abierta.
- [ ] La Espera cae con motivo si el otro mensaje se retira o se rechaza.
- [ ] Ciclo de Esperas, mensaje inexistente y estado no permitido: errores con su motivo.
- [ ] `P-r0td7b` se puede poner en espera de `P-1xkevx` (lo hace la persona o su agente tras publicar).
- [ ] Revisión del bloque.

## Files

`gvsd/core.py`, `gvsd/ops.py`, `gvsd/cli.py`, `gvsd/inbox.py`, `gvsd/views.py`, `gvsd/versions.py`,
`gvsd/schemas/gvsd.event.1.schema.json`, `gvsd/schemas/gvsd.message.1.schema.json`,
`gvsd/schemas/gvsd.inbox.1.schema.json`, `gvsd/skills/gvsd-send/SKILL.md`, `gvsd/skills/gvsd-inbox/SKILL.md`,
`.claude/skills/gvsd-send/SKILL.md`, `.claude/skills/gvsd-inbox/SKILL.md`, `docs/design/h3-cli.md`,
`tests/test_core.py`, `tests/test_inbox.py`, `tests/test_cli_messages.py`, `tests/test_versions.py`

## Change log

## Verification

Check completo del proyecto.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
