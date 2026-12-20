# PRO-2 · App y skills de Propuesta y Consulta; Petición al flujo para retirar harvest.py

## Goal

Que la app y las skills conozcan la Propuesta al flujo y la Consulta ([`v0.7.md`](../design/v0.7.md), decisión 6), y pedir
al flujo que retire `harvest.py`. La app solo muestra (Buzón, lista, detalle): crear, solo con la CLI.

## Scope

- App (`app/crates/gvsd-client`, `app/crates/gvsd-app`): Canal `proposal`; Tipo `consulta`; estados `deferred` y `applied`;
  eventos `defer` y `apply`; `Delivery.answer`; en el detalle de una Consulta, `paths`, `commit` y `deadline`, y la
  respuesta; en el de una Propuesta, `repos`, `commit`, `reason` y `applied_version`; el nombre del Canal en la lista, los
  filtros y la Notificación. Acciones de la app sobre una Propuesta: solo las que ya existen y valen (`ack`, `accept`,
  `withdraw`, `reply`); `reject` y `defer` piden motivo y `apply` versión, y quedan para la CLI.
- Skills `gvsd-send` y `gvsd-inbox`: Propuesta (`propose`, `ack`, `accept`, `reject`, `defer`, `apply`) y su marca de versión.
- Petición al flujo (`gvsd send zeldris/galivelop-workflow`) para retirar `harvest.py` en favor de `gvsd propose`.
- Cierra el pendiente «CON-1 (medio, para PRO-2)» de `docs/records/pending.md`.

## Acceptance

- [ ] El cliente Rust lee un `show`, un `inbox` y un `list` de Propuesta y de Consulta (fixtures nuevos de la CLI real).
- [ ] La vista de detalle pinta la respuesta de la Consulta con su alcance y plazo, y los campos de la Propuesta.
- [ ] Las skills describen ambos flujos y llevan la versión 0.7.0 donde la llevan las demás.
- [ ] La Petición al flujo está enviada y su id, en la bitácora.
- [ ] Tests nuevos; el check entero en verde.

## Files

—

## Change log

—

## Verification

Check del proyecto (AGENTS.md).

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
