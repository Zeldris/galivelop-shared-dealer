# EQP-3 · App y Vigía de Equipos

## Goal

La persona en cada evento y las vistas filtradas en la app y el Vigía.

## Scope

Mostrar `actor.email` en cada evento del Hilo; la app y el Vigía solo llaman a la CLI, así que ven y notifican lo permitido; textos en español.

## Acceptance

- [ ] Dos personas, una de fuera de la organización, ven y hacen solo lo que su correo permite (prueba a mano).

## Files

`app/crates/gvsd-app/`, `app/crates/gvsd-client/`, `docs/marca.md`

## Change log

- 2026-12-13: creada con el diseño de la v0.4 ([`v0.4.md`](../design/v0.4.md)); sin empezar.
- 2026-12-13: hecha en código: `Actor.email` en el cliente, la vista de eventos muestra `correo · tipo (via)`; el filtrado y el Vigía ya salen de la CLI (EQP-2), sin cambio. Falta la prueba a mano (criterio de aceptación), a cargo de la persona.
