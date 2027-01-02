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

## Design

Contrato que siguen los tres trozos. Lo marcado **(por defecto)** lo eligió el agente y está por confirmar.

- **Dato:** `wait` del evento `wait` es `{"repo", "version"}` o `{"message": "<ULID>"}`, nunca los dos. El `wait` del
  `created` (`send --wait`) sigue siendo solo de versión.
- **Quién y desde dónde:** Origen o Destino, desde `open`, `seen` o `accepted`, también si ya está en espera (la
  cambia). Un tercero, `wrong_repo`; otro estado, `invalid_transition`.
- **Cuándo se cumple (por defecto):** Petición `delivered` o `closed`; Aviso `seen`; Cambio de contrato `published` o
  `closed`; Propuesta `applied`. **Cae** si el otro mensaje está `rejected` o `withdrawn`.
- **Calculada, no guardada (Q-165):** como la de versión. Si la Entrega del otro mensaje se devuelve, la Petición
  vuelve a estar en espera.
- **Quitar una Espera (Q-164):** `gvsd wait <id> --clear`; el evento `wait` lleva `{"wait": null}`. Quién y desde dónde,
  como al ponerla, de cualquiera de los dos tipos; sin Espera que quitar, `bad_content`.
- **`bad_content`:** el otro mensaje no existe (en orden `(at, id)`), es un Anuncio, ya está rechazado o retirado, o la
  Espera cierra un ciclo. El ciclo se busca siguiendo las Esperas de mensaje, cumplidas o no, y se para en un mensaje
  final: ya no cambiará.
- **Estado mostrado:** `waiting` en lugar de `open`, `seen` o `accepted`. En espera, `ack`, `accept` y `deliver` dan
  `waiting`; `reject`, `withdraw`, `reply`, `deadline` y `wait` valen **(por defecto)**.
- **Al salir de la espera:** `unblocked` (instante y Repo del evento que la cumplió o la hizo caer) vale en los tres
  estados. El item del Buzón usa como `updated` y `last_by` lo más tarde entre el último evento y ese instante, para que
  el Vigía avise también cuando la Espera la puso el propio Destino. Solo con etiquetas, sin instante, no cambia nada.
- **Espera caída en el Buzón:** el item lleva `wait_fell: {"message", "short", "status"}` mientras la Petición no se mueva
  después; un Acuse no cuenta (lo da solo el gancho de inicio). El texto de `gvsd inbox` también lo dice. `short` y
  `status` faltan, como en `wait`, si quien lee no puede ver el otro mensaje **(por defecto)**.
- **`gvsd.message/1`:** `wait` de mensaje es `{"message", "short", "status", "met"}` más `fell: true` si cayó; `short` y
  `status` faltan si quien lee no puede ver el otro mensaje. En espera, `back_to` dice el estado al que vuelve (en las
  dos Esperas).
- **Permisos:** el estado se calcula con todos los mensajes y después se filtra lo visible; si no, una Espera sobre un
  mensaje oculto daría otro estado a cada persona. Solo se puede esperar a un mensaje que se ve (`unknown_message`).

Trozos, en serie: **A** núcleo, Retraso y esquema del evento; **B** Buzón, vistas, sus esquemas y el lector de la app
(que no se rompa; enseñarla bien es `APP-5`); **C** `gvsd wait` y `--clear`, permisos, skills y `h3-cli.md`.

## Acceptance

- [ ] Espera de mensaje desde abierta, vista y aceptada; vuelve al mismo estado al entregarse el otro mensaje.
- [ ] Espera de versión desde vista y aceptada, igual que desde abierta.
- [ ] `gvsd wait <id> --clear` quita la Espera y la Petición vuelve a su estado.
- [ ] La Espera cae con motivo si el otro mensaje se retira o se rechaza.
- [ ] Ciclo de Esperas, mensaje inexistente y estado no permitido: errores con su motivo.
- [ ] `P-r0td7b` se puede poner en espera de `P-1xkevx` (lo hace la persona o su agente tras publicar).
- [ ] Revisión del bloque.

## Files

`gvsd/core.py`, `gvsd/late.py`, `gvsd/ops.py`, `gvsd/cli.py`, `gvsd/inbox.py`, `gvsd/views.py`, `gvsd/versions.py`,
`gvsd/schemas/gvsd.event.1.schema.json`, `gvsd/schemas/gvsd.message.1.schema.json`,
`gvsd/schemas/gvsd.inbox.1.schema.json`, `gvsd/schemas/gvsd.inboxes.1.schema.json`, `gvsd/skills/gvsd-send/SKILL.md`,
`gvsd/skills/gvsd-inbox/SKILL.md`, `.claude/skills/gvsd-send/SKILL.md`, `.claude/skills/gvsd-inbox/SKILL.md`,
`docs/design/h1-nucleo.md`, `docs/design/h3-cli.md`, `app/crates/gvsd-client/src/contract.rs`,
`app/crates/gvsd-client/tests/fixtures.rs`, `app/crates/gvsd-client/tests/fixtures/show-wait-message.json`,
`app/crates/gvsd-app/src/model.rs`, `app/crates/gvsd-app/src/views.rs`, `app/crates/gvsd-app/src/strings.rs`,
`app/crates/gvsd-app/tests/views.rs`, `tests/test_core.py`, `tests/test_late.py`, `tests/test_inbox.py`,
`tests/test_schemas.py`, `tests/test_cli_messages.py`, `tests/test_cli_read.py`, `tests/test_cli_members.py`,
`tests/test_ops.py`, `tests/test_versions.py`, `tests/test_skills.py`, `tests/test_app_fixtures.py`, `AGENTS.md`

## Change log

- 2027-01-02: lista de archivos ampliada al partir la tarea. `gvsd/late.py` y `tests/test_late.py`: la salida de la espera
  vale ya en tres estados. `gvsd/schemas/gvsd.inboxes.1.schema.json`: el item del Buzón gana `wait_fell`.
  `docs/design/h1-nucleo.md`: contrato del núcleo. `app/crates/gvsd-client/src/contract.rs`,
  `app/crates/gvsd-client/tests/fixtures.rs`, `app/crates/gvsd-app/src/views.rs`, `app/crates/gvsd-app/src/strings.rs` y
  `app/crates/gvsd-app/tests/views.rs`: la app instalada no puede fallar al leer una Espera de mensaje. El resto, tests:
  `tests/test_schemas.py`, `tests/test_cli_read.py`, `tests/test_cli_members.py`, `tests/test_ops.py`,
  `tests/test_skills.py`, `tests/test_app_fixtures.py`.
- 2027-01-02: `app/crates/gvsd-client/tests/fixtures/show-wait-message.json`, la fixture de una Espera de
  mensaje, y `app/crates/gvsd-app/src/model.rs`, cuyo mensaje de prueba gana `back_to` (B2).
- 2027-01-02: `AGENTS.md` gana la regla de `gvrun`, pedida por la persona durante esta tarea; no es parte de la Espera.

## Verification

Check completo del proyecto.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
