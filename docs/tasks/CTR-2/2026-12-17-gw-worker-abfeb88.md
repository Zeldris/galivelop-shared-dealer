# 2026-12-17 · gw-worker · pending · CTR-2

<!-- Campo commit (el tercero del título): `pending` hasta que el trabajo está en un commit; luego, su sha. -->

## Why

Parte 2b: crear un Cambio de contrato y contestarlo. Dueño, Consumidores y permisos se deciden dentro de la escritura; el
borrador se comprueba con git una sola vez, como una Entrega.

Donde el diseño calla:

- El Dueño no entra entre sus Consumidores: si declara el contrato (solo puede con un namespace fuera de la tabla), se
  salta; con `--also`, `same_repo`. Quien lo declara sin estar dado de alta no podría contestar ni adaptarse, y el cambio
  no se cerraría: fuera, con aviso.
- Sin `--to`, el `$id` es el de ahora. Un `.json` ilegible es `usage`; lo que no es JSON no se mira.
- Con el reloj atrasado se prueba antes el evento como el último del mensaje: así el motivo es el real (ya publicado) y no
  el reloj, y una respuesta no se cuela por instante delante de una publicación.
- Un `ack` no llega nunca a compararse con `Consumer.updated`: quien puede darlo no tiene aún ningún evento.
- `close --person` en una Petición solo cambia el `actor.kind` escrito; sin la opción, todo igual.

## Alternatives

- Rechazar el cambio entero si un Repo que declara no está dado de alta: se descarta, un archivo viejo de otro bloquearía al
  Dueño.
- `close` sin `--person` como `usage`, igual que `accept`: se descarta, hasta leer el mensaje no se sabe el Canal, y en una
  Petición no hace falta; el motivo del núcleo, `not_person`, dice ya qué opción falta.
- Documentar que el texto de `reply` va antes de las opciones: se descarta, el diseño lo escribe detrás y `argparse` lo
  rechazaba (también `reply <id> --repo x "texto"`); lo recoge `_Parser.parse_known_args`.

## Changed because

El cuerpo es obligatorio (`gvsd.event/1` lo exige en este Canal): sin él, `usage`, y no el `invalid` del núcleo.
