# ACT-3 · La app y las skills, con Piezas y archivos

## Goal

Que la persona vea en la app qué se pidió, qué archivos llegaron y qué se devolvió, y que los agentes usen las órdenes
nuevas. Diseño: [`v0.5.md`](../design/v0.5.md). Va después de `ACT-1` y `ACT-2`.

## Scope

1. `gvsd-client`: `pieces`, `files`, `returns` y el evento `return` en el contrato, con fixtures sacadas de la CLI real.
2. Detalle de la app: lista de Piezas, archivos (ruta, tamaño, Pieza, Candidata) y Devoluciones con su motivo. Solo
   lectura.
3. Skills `gvsd-send` (Piezas, `fetch`, `return`) y `gvsd-inbox` (`deliver` con archivos, volver a entregar tras una
   Devolución, no borrar la rama entregada hasta el cierre), en `gvsd/skills/` y en la copia de `.claude/skills/`.

## Acceptance

- [x] El Detalle se ve bien sin archivos, con 2 y con 93 (desplazamiento), en claro y oscuro.
- [x] Un documento de la 0.4, sin los campos nuevos, se lee igual.
- [x] Textos según `docs/marca.md`; skills con las órdenes tal como son en `--help`.
- [x] `h5-app.md` y `h4-skills.md` al día; check completo en verde.

## Files

`app/crates/gvsd-client/`, `app/crates/gvsd-app/src/{views,strings,model}.rs`, `app/crates/gvsd-app/tests/views.rs`,
`gvsd/skills/`, `.claude/skills/gvsd-*/`, `docs/design/h4-skills.md`, `docs/design/h5-app.md`
