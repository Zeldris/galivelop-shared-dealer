# DOC-1 · `gvsd doctor`

## Goal

Que cuando algo no va (PATH, copia vieja de la CLI, sin permiso de subida) una orden diga qué es y cómo se arregla
([`v0.8.md`](../design/v0.8.md), decisión 7, Q-141).

## Scope

`gvsd doctor` con texto y `--json` (`gvsd.doctor/1`): una lista de comprobaciones, cada una `ok`, `warn` o `fail`,
con el detalle y la orden que la arregla. Comprueba: Python (versión), `gvsd` en el PATH y cuál, la copia de la CLI
de la app (versión igual a la que corre), la carpeta de gvsd y el Repo de datos, su remoto (alcanzable), el permiso de
subida (`git push --dry-run`), la persona en `members/` con el correo de `git config`, el Repo que actúa (su `origin`
en `repo list`) y las skills instaladas (versión). No arregla nada. Sale con código distinto de 0 si hay algún `fail`.
Leves de la Preparación de `docs/records/pending.md` (Q-131) que `doctor` toca: «H6 paso 3» y «H6 paso 4». Fuera:
enseñarlo en la app (APP-5).

## Acceptance

- [ ] Cada comprobación con un test de su `ok` y de su `fail` (con el motivo), con red y git falsos donde haga falta.
- [ ] `--json` valida contra `gvsd.doctor/1`.
- [ ] En verde en la Deck y en Windows (lo comprueba la persona en cada máquina).
- [ ] Leves de la Preparación cerrados o apuntados con el motivo.
- [ ] Revisión del bloque.

## Files

`gvsd/doctor.py`, `gvsd/cli.py`, `gvsd/views.py`, `gvsd/home.py`, `gvsd/members.py`, `gvsd/skillsinstall.py`,
`gvsd/schemas/gvsd.doctor.1.schema.json`, `app/crates/gvsd-app/src/setup.rs`, `app/crates/gvsd-setup/src/python.rs`,
`app/crates/gvsd-setup/src/desktop.rs`, `docs/design/h3-cli.md`, `docs/records/pending.md`, `tests/test_doctor.py`,
`tests/test_schemas.py`

## Change log

## Verification

Check completo del proyecto; `gvsd doctor` en la Deck y en Windows, por la persona.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
