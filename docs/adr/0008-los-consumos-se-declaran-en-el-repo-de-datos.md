# Los Consumos se declaran en el Repo de datos

Para avisar de un Cambio de contrato hay que saber a quién afecta. Cada Repo declara qué contratos consume en un archivo
propio del Repo de datos (`consumes/<owner>__<nombre>.json`), y `gvsd consumes scan` busca en su checkout y propone la
lista, que se confirma. Decidido el 2026-12-17 (Q-104 a Q-115, [`v0.6.md`](../design/v0.6.md)).

## Considered Options

- **Solo la búsqueda automática:** no ve a quien lee la salida de una orden sin nombrar el contrato (el flujo con
  `gvsd.inbox/1`), y obliga al Dueño a tener en su máquina los checkouts de todos.
- **Que el Dueño escriba los destinatarios en cada cambio:** depende de su memoria, que es lo que falla hoy.
- **Un campo en `gvsd.repo/1`:** ese esquema no admite campos de más, y un `gvsd` anterior perdería el Repo entero en
  lugar de ignorar un archivo que no conoce.

## Consequences

- Una declaración se puede quedar vieja: `scan` enseña las diferencias, pero alguien tiene que correrlo.
- La lista de Consumidores se copia en el mensaje al crearlo y se completa al publicarlo: cambiar una declaración
  después no cambia un mensaje ya escrito (ADR 0002).
- El Repo de datos guarda identificadores y rutas, nunca el esquema (como el ADR 0007 con los archivos entregados).
