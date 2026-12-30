# RET-1 · Plazo en toda Petición y Retraso en el Buzón

## Goal

Que lo parado se vea: Plazo en toda Petición y la marca **Retraso** (Plazo vencido o N días sin moverse) en el Buzón
de Origen y Destino ([`v0.8.md`](../design/v0.8.md), decisiones 2 a 4, Q-136 a Q-138).

## Scope

`gvsd send --deadline` con cualquier Tipo de petición (hoy solo `consulta`); evento nuevo `deadline` y orden
`gvsd deadline <id> <fecha>`, solo del Origen. El Plazo vence el día siguiente a su fecha si la Petición no está
entregada ni es final. Días sin moverse: 7 por defecto, un valor por Repo de datos (en `gvsd-settings.json`, `gvsd.settings/1`, con
`gvsd settings` para cambiarlo; ver «Contrato»); cuentan desde `stamp` y solo en estados donde alguien tiene que actuar (no en espera ni finales). El
Buzón (`gvsd.inbox/1` y `gvsd.inboxes/1`) lleva cada mensaje en Retraso con su tipo (`overdue`, `idle`) y desde
cuándo, también para el Repo que no tiene acción en él; `show` y el texto de `inbox` lo dicen. Skills `gvsd-send` y
`gvsd-inbox`. Fuera: la app y la Notificación (APP-5).

## Contrato

Fijado al empezar (2026-12-30); por defecto, se puede revisar hasta cerrar la versión.

1. **Evento `deadline`:** `data: {"deadline": "AAAA-MM-DD"}`, solo en Peticiones, solo del Origen, desde cualquier estado no
   final (también en espera y entregada: cuenta si se devuelve). Mueve el mensaje como cualquier evento (`updated`,
   `last_by`). Una fecha que no existe, `bad_content`. Con permisos activos pide `sends`, como lo demás del Origen.
   `send --deadline` lo escribe junto al `created`, en el mismo commit; solo la Consulta lleva la fecha en su `created`,
   como en la 0.7. Así un `gvsd` anterior ve la Petición e ignora solo el Plazo.
2. **Los N días** van en `gvsd-settings.json` (`gvsd.settings/1`: `kind`, `idle_days` entero de 1 a 365), no en la marca
   `gvsd.data/1`: su esquema es cerrado y un `gvsd` anterior rechazaría el Repo de datos entero; un archivo que no conoce
   solo lo señala en `check`. `gvsd settings` los enseña y `gvsd settings --idle-days N` los cambia; con permisos
   activos, solo un admin. Sin archivo, 7; si no se entiende, 7 y un problema en `check`.
3. **Tipos:** `overdue` desde las 00:00 UTC del día siguiente al Plazo, si la Petición no está entregada ni es final (en
   espera, también). `idle` desde `stamp` + N días, si el mensaje no está en espera y le pide algo a alguien (la misma
   tabla que el Buzón, en todos los Canales). Con la Espera ya cumplida, los N días de una Petición `open` cuentan desde
   lo más tarde entre `stamp` y el primer Anuncio que la cumple (solo etiquetas, sin fecha: `stamp`). Un mensaje puede tener los dos. `since` es el instante en que entró en Retraso.
4. **Cambio de contrato:** cada Consumidor ve solo lo suyo (su `stamp`); el Dueño, lo suyo y lo de sus Consumidores,
   con el `since` más antiguo.
5. **Buzón:** `items` no cambia (sigue siendo «lo que me pide algo»). Lista nueva `late` arriba, solo si hay alguno, con
   todos los mensajes en Retraso del Repo, tenga acción o no: `id`, `short`, `channel`, `request_type`, `status` (el que
   se muestra, `waiting` incluido), `role`, `from`, `to`, `title`, `created`, `updated`, `deadline` y
   `late: [{"type", "since"}]`. Una app anterior la ignora. `show` y `list` llevan el mismo `late` en `gvsd.message/1`.

## Trozos

| Trozo | Qué | Estado |
|---|---|---|
| A | Punto 1: `send --deadline` en todo tipo, evento y orden `deadline` | hecho: revisado y fusionado (`1bdfd6f`) |
| B | Punto 2: `gvsd-settings.json` y `gvsd settings` | hecho: revisado (dos leves en pendientes) |
| C | Puntos 3 a 5: Retraso en Buzón, `show` y `list`; skills | hecho: revisado con los otros dos, cuatro hallazgos arreglados (`f67e53a`) |

Van en serie: los tres tocan `gvsd/cli.py`.

## Acceptance

- [x] Ciclo con Plazo: `send --deadline`, `deadline` del Origen, `deadline` del Destino rechazado con su motivo.
- [x] Retraso `overdue` el día siguiente al Plazo y no antes; desaparece al entregar.
- [x] Retraso `idle` a los N días, no en espera ni en finales; N leído del Repo de datos.
- [x] El Origen ve en su Buzón las Peticiones en Retraso aunque no tenga acción.
- [x] Esquemas validados; un Repo de datos de la 0.7 se lee igual (sin Plazo ni N: 7), y con N puesto la marca
      `gvsd.data/1` no cambia.
- [x] Revisión del bloque.

Comprobada el 2026-12-30 por el revisor del trozo C con la CLI real sobre un Repo de datos temporal nuevo (no uno creado por una
0.7 real); el `idle` tras una Espera cumplida, con los tests de `tests/test_late.py`.

## Files

`gvsd/core.py`, `gvsd/late.py`, `gvsd/members.py`, `gvsd/ops.py`, `gvsd/cli.py`, `gvsd/inbox.py`, `gvsd/views.py`, `gvsd/datarepo.py`,
`gvsd/schemas/gvsd.event.1.schema.json`, `gvsd/schemas/gvsd.message.1.schema.json`,
`gvsd/schemas/gvsd.inbox.1.schema.json`, `gvsd/schemas/gvsd.inboxes.1.schema.json`,
`gvsd/schemas/gvsd.settings.1.schema.json`, `gvsd/skills/gvsd-send/SKILL.md`, `gvsd/skills/gvsd-inbox/SKILL.md`,
`.claude/skills/gvsd-send/SKILL.md`, `.claude/skills/gvsd-inbox/SKILL.md`,
`docs/design/h1-nucleo.md`, `docs/design/h2-repo-datos.md`, `docs/design/h3-cli.md`, `docs/design/v0.8.md`,
`app/crates/gvsd-client/src/contract.rs`, `tests/test_cli_consulta.py`,
`tests/test_core.py`, `tests/test_inbox.py`, `tests/test_cli_messages.py`, `tests/test_schemas.py`,
`tests/test_late.py`, `tests/test_members.py`, `tests/test_datarepo.py`, `tests/test_cli_settings.py`,
`tests/test_cli_read.py`, `tests/test_app_fixtures.py`, `app/crates/gvsd-client/tests/fixtures.rs`,
`app/crates/gvsd-app/tests/views.rs`, `app/crates/gvsd-client/tests/fixtures/consulta-inbox.json`,
`app/crates/gvsd-client/tests/fixtures/consulta-show.json`,
`app/crates/gvsd-client/tests/fixtures/consulta-show-answered.json`

## Change log

- 2026-12-30: los N días pasan de la marca `gvsd.data/1` a un archivo propio (Contrato, punto 2); Q-137 no cambia. Por eso entran
  `gvsd/schemas/gvsd.settings.1.schema.json`, `docs/design/h2-repo-datos.md`, `docs/design/v0.8.md`, `tests/test_datarepo.py`
  y `tests/test_cli_settings.py`.
- 2026-12-30: el Retraso se calcula en un módulo puro, `gvsd/late.py` (`tests/test_late.py`); los eventos y permisos
  nuevos tocan `gvsd/members.py`, `tests/test_members.py` y `docs/design/h1-nucleo.md`.
- 2026-12-30, revisión de A: el Plazo de una Petición nueva va en un evento aparte (Contrato, punto 1), porque un `gvsd`
  anterior daba por inválida la Petición entera. Entran `tests/test_cli_consulta.py` y, por el evento nuevo,
  `app/crates/gvsd-client/src/contract.rs`.
- 2026-12-30, revisión de C: con la Espera cumplida, `idle` cuenta desde lo más tarde entre `updated` y el primer Anuncio
  que la cumple (solo etiquetas: `updated`). Entran `tests/test_cli_read.py`, `tests/test_app_fixtures.py` y, porque el
  Plazo de sus fixtures pasa a `9999-12-31` (el reloj real no lo alcanza), `app/crates/gvsd-client/tests/fixtures.rs`,
  `app/crates/gvsd-app/tests/views.rs`, `app/crates/gvsd-client/tests/fixtures/consulta-inbox.json`,
  `app/crates/gvsd-client/tests/fixtures/consulta-show.json` y
  `app/crates/gvsd-client/tests/fixtures/consulta-show-answered.json`.

## Verification

Check completo del proyecto; tests con reloj inyectado para el día del vencimiento y los N días.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
