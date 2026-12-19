# Plan hasta la 1.0.0

**Estado:** decidido por la persona el 2026-12-10 (Q-69 a Q-73). La 1.0.0 cierra la beta: desde ella, ningún
Repo de datos se rompe al actualizar. El 2026-12-11 la persona añade antes de la 1.0 la colaboración en equipo
(versión 0.4; cambia Q-74), y las versiones que iban de la 0.4 a la 0.7 pasan a la 0.5–0.8.

Cada versión sigue el camino de siempre: ramas de trabajo → `version/<x.y.z>` → `main`, con las tres fases antes de
`main` (`AGENTS.md`). El alcance de una versión se puede mover a la siguiente; lo que no se mueve son los criterios
de la 1.0.0.

## Versiones

| Versión | Tema | Qué | Cierra cuando |
|---|---|---|---|
| 0.2 | Pulido (Q-69 a) | Barridos `CLI-1`, `SKL-1`, `APP-1` y `APP-2`; `MARCA-1` (tema claro que sigue al del sistema) y `MARCA-2` (fuentes dentro del binario); el test inestable de H6; notas de la release desde `docs/releases/<etiqueta>.md` y `SHA256SUMS` publicados | los barridos vacíos en `docs/records/pending.md`; la app en claro y oscuro en la Deck y en Windows |
| 0.3 | La app trabaja sola | Vigía que sincroniza sin ventana; Notificación cuando llega algo al Buzón; Notificación de versión nueva y actualización de la CLI copiada ([`v0.3.md`](v0.3.md)) | llega una Petición sin abrir la app y se ve la Notificación; actualizar de 0.2 a 0.3 sin pasos a mano |
| 0.4 | Equipos | Varias personas, en remoto, sobre un Repo de datos privado compartido con gente de confianza; permisos por correo (de qué Repos recibe cada persona y a cuáles envía desde cuáles; los miembros de la organización, todo en sus Repos) que aplican `gvsd` y la app, no son seguridad; la persona que actúa, en cada evento. Diseño pendiente | dos personas, una de fuera de la organización, ven y hacen solo lo que su correo permite |
| 0.5 | Petición de activos con archivos | Entrega con la lista de sus archivos, Piezas, Devolución y `gvsd fetch` ([`v0.5.md`](v0.5.md)); Portal → gimg, el tipo más repetido (Q-7) | una Petición real entre esos dos Repos, entregada con sus archivos y recibida con `gvsd fetch` |
| 0.6 | Cambios de contrato | Consumos declarados y Canal Cambio de contrato, del Dueño a todos sus Consumidores ([`v0.6.md`](v0.6.md)) | un cambio real de `grun.lock/1` llega a sus Consumidores y quedan adaptados |
| 0.7 | Más canales | Canal Propuesta al flujo (sustituye a `harvest.py`); Consultas a otro Repo | `harvest.py` retirado en el flujo; una Consulta respondida |
| 0.8 | Integraciones | Paneles en el ADE y en GVTerm, pedidos a esos Repos como Peticiones; aquí solo el contrato `gvsd.inbox/1` y los que hagan falta | los paneles leen `gvsd --json` en sus Repos |
| 0.9 | Camino a la 1.0 | Política de compatibilidad de esquemas (ADR) y migraciones (la `/2` lee la `/1`); copia y recuperación del Repo de datos; rendimiento con miles de eventos; guía de usuario en inglés; uso completo con teclado | todos los criterios de la 1.0.0 en verde salvo el mes de uso |

## Criterios de la 1.0.0

- **Compatibilidad (Q-73):** desde la 1.0 no se rompe ningún Repo de datos; todo cambio de esquema trae su migración
  y un test que lee datos de cada versión anterior.
- Se actualiza desde cualquier 0.x sin pasos a mano.
- Ningún leve abierto en `docs/records/pending.md`.
- Un mes de uso real sin incidencias en la Deck y en Windows.
- Guía de usuario en inglés publicada.

## Fuera de la 1.0

- Lanzar una sesión en el Repo Destino al llegar una Petición (Q-5, Q-70): después de la 1.0.
- macOS (Q-71): sin máquina donde probarlo; después de la 1.0.
- Firma del instalador de Windows (Q-72): no; se publican los `SHA256SUMS` y la guía explica el aviso de SmartScreen.
- Lo que ya estaba fuera en `ddd.md` (§Fuera): coordinar la máquina, escribir en los Repos Destino, sustituir los
  issues de GitHub para terceros.
