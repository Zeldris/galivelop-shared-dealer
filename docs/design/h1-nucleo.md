# H1: esquemas locales y núcleo

Especificación de H1 de la v0.1 ([`ddd.md`](ddd.md) §6): los tres esquemas locales y el núcleo que calcula el estado
de cada mensaje a partir de sus eventos. Usa los términos de [`GLOSSARY.md`](../../GLOSSARY.md). Las decisiones
marcadas **(por defecto)** las tomó el agente al empezar H1 y son revisables hasta publicar la v0.1: ningún consumidor
lee todavía estos contratos.

## Stack

- Python ≥3.10, solo la biblioteca estándar; paquete `gvsd/` en la raíz, tests con `unittest` en `tests/`.
- El núcleo es **puro**: recibe eventos ya leídos (diccionarios) y devuelve estado; no toca git ni el disco. Leer y
  escribir el repo de datos es de H2.

## Formato de los esquemas

El de galivelop-artifacts (gart), para que el namespace `gvsd` pase allí sin reescribirlos (Q-15):

- Un archivo por esquema en `gvsd/schemas/`, llamado `<namespace>.<nombre>.<n>.schema.json`
  (`gvsd.event.1.schema.json`), con `"$id": "gvsd.event/1"` y sin `$schema`.
- El subconjunto de JSON Schema que valida gart: `$ref`/`$defs`, `allOf`, `const`, `enum`, `if`/`then`/`else`,
  `type`, `properties`, `required`, `additionalProperties`, `propertyNames`, `items`, `pattern`, límites de longitud,
  número y cantidad, `dependentRequired`. Ni `anyOf`, ni `oneOf`, ni `not`, ni `format`.
- Cada documento declara su tipo en el campo `kind` (`"kind": "gvsd.event/1"`), como en gart.
- Se validan con el validador de gart **vendorizado** con `gart vendor` (copia de solo lectura con su `VENDOR.json` y
  su test de sha256; ADR 0002 y 0014 de gart), no con uno propio. La copia va en `gart/`, en la raíz, porque
  gart se importa a sí mismo como `gart`. El namespace `gvsd` está dado de alta en gart
  (P-d0qbrn) y los esquemas se cargan con `Registry(<carpeta>, owner="gvsd")`: un esquema de otro namespace en la
  carpeta es un error.

## Identificadores (por defecto)

- **Id** de mensaje y de evento: ULID (26 caracteres Crockford base32 en mayúsculas: 48 bits de milisegundos y 80
  aleatorios), generado con `secrets`; ordena por tiempo y no necesita contador compartido.
- **Id corto** de un mensaje, para mostrar: letra del Canal (`P` Petición, `A` Aviso, `N` Anuncio, `C` Cambio de contrato, `R` Propuesta al flujo), guion y los
  **6 últimos** caracteres del ULID en minúsculas (`P-7f3a2c`): los últimos son aleatorios, los primeros se repiten
  entre mensajes del mismo instante.
- **Instante**: UTC en ISO 8601 con milisegundos y `Z` (`2026-12-05T15:32:07.123Z`).
- **Repo**: siempre `owner/nombre` en los datos; el nombre corto (`grun`) es solo para escribir y mostrar.
  `owner/nombre` va **en minúsculas** (Q-28): los esquemas lo exigen (`repo`, `to`, `wait.repo`, `subscriptions`, `consumers`, `objection`),
  así que el núcleo compara Repos con `==` sin más; quien recibe un `owner/nombre` escrito por una persona lo pasa a
  minúsculas antes de guardarlo (GitHub no distingue mayúsculas en él). Se exige en el esquema en vez de normalizar
  al leer para que haya una sola grafía en disco y en `--json`. Las claves de las versiones publicadas que pasa quien
  llama al núcleo sí se pasan a minúsculas al leerlas.

## Eventos (`gvsd.event/1`)

Campos comunes: `kind` (`"gvsd.event/1"`), `id` (ULID del evento), `message` (ULID del mensaje), `event` (tipo),
`at` (instante), `repo` (Repo que actúa), `actor` (`{"kind": "agent"|"person", "via": "<sesión o herramienta>"}`, más `email` opcional desde la v0.4: el
`user.email` de git, ver [`v0.4.md`](v0.4.md)) y `data` (objeto, según el tipo).

| `event` | Canal | `data` |
|---|---|---|
| `created` | todos | `channel` (`request`, `notice`, `announcement`), `to` (Destino; no en Anuncio), `title`, `body` (opcional); en Petición `request_type` (Tipo de petición), `wait` (opcional), solo con `request_type` `consulta`, `deadline` (opcional, el Plazo; el de las demás va en un evento `deadline` aparte, para que un `gvsd` anterior no dé por inválido el `created`) y, solo con `request_type` `activo`, `pieces` (Piezas); en Anuncio `version` |
| `ack` | Petición, Aviso | — |
| `accept`, `reject` | Petición | `reason` (opcional) |
| `deliver` | Petición | `delivery`: un objeto con una sola clave, `{"commit": "<sha>"}`, `{"version": "0.4"}` o `{"file": "<ruta>"}`; `files` (opcional, solo con `delivery.commit`, que entonces es el sha entero, de 40 o 64 hexadecimales; sin `files`, de 7 a 64): los archivos entregados |
| `return` | Petición | `reason` (obligatorio): la Devolución |
| `close`, `withdraw` | Petición (`withdraw` también Aviso) | `reason` (opcional) |
| `reply` | Petición | `text` (mensaje del Hilo) |
| `wait` | Petición | `wait` (pone o cambia la Espera: de versión, `{"repo", "version"}`, o de mensaje, `{"message"}`; `null` la quita) |
| `deadline` | Petición | `deadline`: `AAAA-MM-DD` (pone o cambia el Plazo; una fecha que no existe, `bad_content`) |

Los del Cambio de contrato (`change`, v0.6) están en la tabla de [`v0.6.md`](v0.6.md#contratos-por-defecto): `created`,
`ack`, `agree`, `object`, `reply`, `publish`, `adapt`, `close` y `withdraw`. `reply` con `objection` y `close` sin
`reason` pasan el esquema en cualquier Canal, porque no sabe cuál es: los comprueba el núcleo. `draft.commit` y los
commits de `publish` y `adapt` tienen de 7 a 64 hexadecimales, como el de una Entrega.

- **Piezas** (`pieces`, v0.5): de 1 a 1000 objetos `{"key", "description", "format"?, "width"?, "height"?, "path"?}`;
  `key` cumple `^[a-z0-9][a-z0-9._-]{0,63}$`; `width` y `height` son enteros ≥ 1. **Archivos** (`files`): de 1 a 1000
  objetos `{"path", "size", "sha256", "piece"?, "candidate"?}`; `size` entero de 0 a 9007199254740991 (`width` y `height`, de 1 a lo mismo), `sha256` en 64 hexadecimales
  minúsculos, `piece` con el patrón de `key`, y `candidate: true` solo con `piece`. Lo que el esquema no puede
  decir (clave de Pieza o ruta repetida, un `piece` que la Petición no tiene, una ruta de archivo absoluta, con unidad de Windows, con `\\` o con segmentos vacíos, `.` o `..`; la `path` de una Pieza es solo informativa y no se comprueba) lo comprueba el núcleo: el evento se
  ignora con `bad_content`. Que cada Pieza tenga archivo (`missing_piece`) no lo comprueba el núcleo, sino la CLI.
- **Tipo de petición** (`request_type`): `contrato`, `version`, `integracion`, `activo`, `alta`, `otro` (lista del DDD).
- **Espera de versión** (`wait`): `{"repo": "owner/nombre", "version": "0.4"}`; se cumple cuando ese Repo ha publicado
  una versión ≥ la indicada. Las versiones se comparan por sus números (`0.4` = `0.4.0` < `0.4.1` < `0.10`), sin
  prefijo `v` ni sufijos. Las versiones publicadas que llegan de etiquetas del remoto pierden una `v` inicial; las
  que aun así no son números ASCII separados por puntos (`0.4-rc1`, `beta`) no cuentan como publicadas y nunca
  hacen fallar el cálculo.
- **Espera de mensaje** (ESP-1): `{"message": "<ULID>"}`; solo en un evento `wait` (el `wait` del `created` es solo de
  versión), y nunca con `repo` o `version`. **(por defecto)** Se cumple cuando el otro mensaje está: Petición
  `delivered` o `closed`; Aviso `seen`; Cambio de contrato `published` o `closed`; Propuesta `applied`. **Cae** si está
  `rejected` o `withdrawn`: la Petición vuelve a su estado. **(por defecto)** Se calcula, no se guarda: si la Entrega
  del otro se devuelve, la Petición vuelve a estar en espera (Q-165).
- **(por defecto)** `bad_content` de una Espera de mensaje: el otro mensaje no existe (en orden `(at, id)`), es un
  Anuncio, ya está rechazado o retirado, o la Espera cierra un ciclo (también esperarse a sí misma). El ciclo se busca
  siguiendo las Esperas de mensaje, cumplidas o no, y se para en un mensaje final: ya no cambiará.
- **Quitar la Espera** (Q-164): un evento `wait` con `{"wait": null}` quita la puesta, de cualquiera de las dos clases;
  lo pone quien puede ponerla y desde los mismos estados. Sin Espera que quitar, `bad_content`. Después no hay Espera,
  `unblocked` ni enlace que siga la búsqueda de ciclos. El `wait` del `created` no admite `null`.

## Estado de una Petición

Estados: `open`, `seen`, `accepted`, `delivered`, `closed` (final), `rejected` (final), `withdrawn` (final). En espera
no es un estado guardado sino calculado: `waiting` se muestra en lugar de `open`, `seen` o `accepted` mientras la Espera
(de versión o de mensaje) no se cumple ni cae.

| Evento | Desde | A | Quién (`repo`, `actor.kind`) |
|---|---|---|---|
| `created` | — | `open` | Origen, cualquiera |
| `ack` | `open` (no en espera) | `seen` | Destino, cualquiera |
| `accept` | `seen` (no en espera) | `accepted` | Destino, `person` |
| `reject` | `seen` | `rejected` | Destino, `person` |
| `deliver` | `accepted` (no en espera) | `delivered` | Destino, cualquiera |
| `return` | `delivered` | `accepted` | Origen, cualquiera |
| `close` | `delivered` | `closed` | Origen, cualquiera |
| `withdraw` | cualquiera no final | `withdrawn` | Origen, cualquiera |
| `reply` | cualquiera no final | (igual) | Origen o Destino |
| `wait` | `open`, `seen`, `accepted` (también en espera) | (igual) | Origen o Destino, cualquiera |
| `deadline` | cualquiera no final | (igual) | Origen, cualquiera |

- **(por defecto)** Mientras está en `waiting`, el Destino no puede dar Acuse, aceptar ni entregar (`ack`, `accept` y
  `deliver` se ignoran con `waiting`, solo si valdrían desde el estado guardado); `reject`, `withdraw`, `reply`,
  `deadline` y `wait` sí valen. Al cumplirse o caer la Espera, vuelve al estado del que salió sin ningún evento.
- El mensaje guarda en `version_waits` todas sus Esperas de versión, también las cambiadas o quitadas: mientras no sea
  final se siguen leyendo las etiquetas de sus Repos, porque el Acuse que una de ellas dejó pasar se recalcula cada vez.
- Al salir de la espera, en `open`, `seen` o `accepted`, el núcleo da `unblocked`: instante y Repo del evento que la
  cumplió o la hizo caer (en la de versión, el primer Anuncio que la cumple; ninguno si solo la cumplen etiquetas o si
  ya hubo un Acuse, aceptación o Entrega antes de ese Anuncio: la etiqueta ya la había sacado de la espera). En
  la de mensaje es el evento que llevó al otro a ese estado: `delivered` y luego `closed` conserva el de la Entrega; una
  devuelta y entregada otra vez, el de la última.
- **Devolución (v0.5):** `return` deja la Petición en `accepted`, apunta `{repo, actor, at, reason}` en `returns` y
  borra la Entrega vigente y sus archivos (`delivery` y `files` vacíos); el evento queda en el historial. Un `deliver`
  posterior pone los dos de nuevo, y uno sin `files` deja los archivos vacíos. Tras ella, el Destino vuelve a ver la
  Petición con `action: deliver` y el Origen no tiene acción pendiente. Un evento ignorado no toca el mensaje.
- La Entrega de tipo `commit` se comprueba contra el remoto antes de escribir el evento (es de la CLI, H3); el núcleo
  solo guarda lo que llegó.

## Aviso y Anuncio

- Aviso: `created` → `open`; `ack` (Destino) → `seen` (final); `withdraw` (Origen) desde `open` → `withdrawn`.
- Anuncio: `created` y nada más; su estado es `published` y no tiene estado por Destino. Sus destinatarios son los
  Repos suscritos al Origen (`gvsd.repo/1`). Un Anuncio con `version` cumple las Esperas de versión de ese Repo.

## Propuesta al flujo (v0.7, `docs/design/v0.7.md`)

Canal `proposal`, de un Repo al Repo del flujo (`gvsd` transporta; el flujo decide). `created` lleva `title`, `to`,
`body` (obligatorio), `repos` (Repos afectados, sin repetir) y `commit` (hexadecimal de 7 a 64 cifras), ambos opcionales;
sin Piezas, Espera ni Entrega. Eventos: `ack`, `accept`, `reject`, `defer`, `apply`, `withdraw` y `reply`.

- `open` → `seen` (`ack`, Destino) → `accepted` | `rejected` | `deferred` (`accept`, `reject`, `defer`: solo persona, del
  Destino); `deferred` → `accepted` | `rejected`; `accepted` → `applied` (`apply` del Destino, con `version`, la del
  flujo). `reject` y `defer` llevan `reason` no en blanco (`bad_content` si falta). `withdraw` del Origen mientras no sea
  final; `reply` de Origen y Destino. Finales: `rejected`, `applied`, `withdrawn`.
- El mensaje guarda `repos`, `commit`, `reason` (el de la última decisión: `accept` lo borra) y `applied_version`.
- Los permisos (v0.4) la cubren como a Peticiones y Avisos: `sends` y `receives` por `to`.

## Cambio de contrato (v0.6)

`origin` es el Dueño y `to` está vacío. El mensaje está `open`, `published`, `closed` (final) o `withdrawn` (final), y
lleva `contract`, `draft`, `publication` (commit o versión, instante, `without`, `despite`, motivo) y `consumers`: cada
uno con `response` (`pending`, `seen`, `agreed`, `objected`), `reason`, `answered` y, aparte, `adapted`; `updated` es
el instante del último evento aplicado que lo tocó (los suyos y la respuesta del Dueño a su Objeción).

| Evento | Mensaje | Consumidor | Quién |
|---|---|---|---|
| `ack` | `open`, que rompe | `pending` → `seen` | Consumidor, cualquiera |
| `agree`, `object` | `open`, que rompe | cualquiera menos `pending` → `agreed`, `objected` | Consumidor, `person` |
| `reply` | cualquiera no final | con `objection`, la Objeción de ese Consumidor queda `answered` | Dueño o Consumidor; con `objection`, Dueño |
| `publish` | `open` → `published` | entran los de `consumers` que no estaban | Dueño; con `despite`, `person` |
| `adapt` | `published` (→ `closed` con el último) | sin adaptar → adaptado | Consumidor, cualquiera |
| `close` | `published` → `closed` | (igual: se ve quién faltó) | Dueño, `person`, con motivo |
| `withdraw` | `open` → `withdrawn` | (igual) | Dueño, cualquiera |

- Vale la última respuesta, y cada Objeción nueva necesita otra contestación.
- El núcleo no rechaza un `publish` por respuestas que faltan ni por una Objeción sin contestar: eso es de la CLI.
- **(por defecto)** `bad_content`: un Consumidor repetido, `next` que no vale (otro contrato, versión menor, la misma si
  rompe una versión estable, u otra si es compatible), una ruta de `draft.schema` que no es relativa, un nombre repetido
  en las listas de `publish`, contestar a quien no es Consumidor o un `close` sin motivo.

## Eventos contradictorios

- Se aplican en orden de `(at, id)`: el `id` (ULID) desempata dos eventos del mismo instante.
- Un evento que no es una transición válida desde el estado calculado (dos Aceptaciones, un Rechazo tras la
  Aceptación, un `ack` del Origen, un `accept` de un `agent`, un evento posterior a un estado final) **se ignora** y
  el núcleo lo devuelve en una lista de ignorados con su motivo, para que `gvsd check` lo informe.
- **Una publicación no se deshace** (v0.6): un `withdraw` de un Cambio de contrato se ignora (`invalid_transition`) si hay
  un `publish` válido, también uno posterior por instante, porque el reloj de quien retira puede ir atrasado. De dos
  `publish` cuenta el primero por instante.
- **Una respuesta con el reloj atrasado no se escribe** (v0.6): el núcleo aplicaría por instante un `agree`, un `object` o
  una respuesta a una Objeción anterior a lo último de ese Consumidor, y se perdería, o quedaría contestada una Objeción que
  nadie leyó, sin ningún ignorado que lo diga. Por eso la CLI, al escribir, rechaza con motivo `clock` el que no sea posterior al
  `updated` de ese Consumidor (para la respuesta del Dueño, el de quien objetó): también el del mismo instante, porque lo
  decidiría el ULID. El núcleo solo expone ese instante. La respuesta del Dueño recuerda además el `updated` de quien objetó
  en la primera lectura: si en otro intento es otro (una Objeción nueva), también `clock`, y se lee con `show`.
- Un evento sin `created` previo de su mensaje, o con un `created` repetido, también se ignora con su motivo.
- Un evento que no cumple `gvsd.event/1` no entra en el cálculo: se informa como inválido.
- **(por defecto)** Un segundo evento con el mismo `id` que otro ya leído se ignora (`duplicate_id`).
- **(por defecto)** Las comprobaciones van en este orden, y el motivo es el de la primera que falla: Canal permitido
  (`channel_not_allowed`), estado final (`after_final`), Repo del papel (`wrong_repo`), actor `person`
  (`not_person`), en espera (`waiting`), transición (`invalid_transition`), contenido (`bad_content`). Así, el `ack` del Origen da `wrong_repo`
  y el del Destino en espera, `waiting` (un `accept` desde `open` en espera, `invalid_transition`); un `reply` de un
  tercero, `wrong_repo`; un `reply` en un Aviso o cualquier
  evento tras el `created` de un Anuncio, `channel_not_allowed`; un `wait` fuera de `open`, `seen` y `accepted`,
  `invalid_transition`.
- **(por defecto)** La espera se evalúa al aplicar cada evento con lo ya aplicado en orden `(at, id)` (los Anuncios y el
  estado del mensaje esperado) y con las versiones que da quien llama (etiquetas del remoto, sin instante); la espera
  que se muestra, con todo lo publicado y el estado final de cada mensaje.

## Repo (`gvsd.repo/1`)

`kind` (`"gvsd.repo/1"`), `repo` (`owner/nombre`), `short` (nombre corto, único en el repo de datos), `added`
(instante), `subscriptions` (lista de `owner/nombre` cuyos Anuncios recibe).

## Buzón (`gvsd.inbox/1`)

Lo que `gvsd inbox --json` devuelve para un Repo: `kind` (`"gvsd.inbox/1"`), `repo`, `at` (cuándo se calculó) e
`items`, uno por mensaje que todavía pide algo de ese Repo:

| Mensaje | Papel del Repo | Estados | `action` |
|---|---|---|---|
| Petición | Destino | `open` | `ack` |
| Petición | Destino | `seen` | `decide` (Aceptación o Rechazo de la persona) |
| Petición | Destino | `accepted` | `deliver` |
| Petición | Origen | `delivered` | `close` |
| Aviso | Destino | `open` | `ack` |
| Propuesta | Destino | `open` | `ack` |
| Propuesta | Destino | `seen`, `deferred` | `decide` (Aceptación, Rechazo o Aplazamiento de la persona) |
| Propuesta | Destino | `accepted` | `apply` |
| Cambio de contrato | Consumidor | `open`, rompe y `pending` | `ack` |
| Cambio de contrato | Consumidor | `open`, rompe y `seen` | `decide` |
| Cambio de contrato | Consumidor | `published` y sin adaptar | `adapt` |
| Cambio de contrato | Dueño | una Objeción sin contestar | `answer` |
| Cambio de contrato | Dueño | `open` y compatible, o todos han contestado | `publish` |

- En un Cambio de contrato, `role` es `destination` para el Consumidor y `origin` para el Dueño, y `to` es el Repo del
  Buzón. Si es compatible, el Consumidor no tiene nada que hacer hasta que se publica.
- **(por defecto)** Una Petición en `waiting` no entra en el Buzón del Destino hasta que su Espera se cumple o cae; los
  Anuncios no entran (no piden nada); se listan aparte en H3.
- Cada item: `id`, `short`, `channel`, `request_type` (en Petición), `status`, `role` (`destination` u `origin`), `action`,
  `from`, `to`, `title`, `created`, `updated` (instante del último evento aplicado) y `last_by` (el Repo del último evento aplicado, v0.3: el Vigía no avisa de lo que la persona misma acaba de hacer; los dos son los del evento que cumplió la Espera o la hizo caer, si es posterior) y `replies` (cuántos mensajes
  tiene el Hilo). Orden: `created` ascendente.
- `wait_fell` (ESP-1), solo en una Petición cuya Espera de mensaje cayó y que no se ha movido después (ningún evento
  aplicado posterior al instante en que cayó, salvo el Acuse: el gancho de inicio lo da con `inbox --ack` y borraría el
  aviso sin enseñarlo): `{"message": "<ULID>", "short": "P-…", "status": "rejected" | "withdrawn"}`. El texto de
  `gvsd inbox` lo dice al final de la línea: `(wait fell: P-xxxxxx withdrawn)`.
- En `gvsd.message/1` (lo que da `show` y cada item de `list`), `wait` de versión es `{"repo", "version", "met"}` y el
  de mensaje, `{"message", "short", "status", "met"}` más `fell: true` si cayó; `short` y `status` (el que se muestra)
  son los del otro mensaje y faltan si quien lee no lo recibe. En espera (`status` `waiting`), y solo entonces,
  `back_to` (en el mensaje, no dentro de `wait`) dice el estado al que vuelve: `open`, `seen` o `accepted`.
- `late` (v0.8), solo si hay alguno: los mensajes en Retraso del Repo, le pidan algo o no. `items` no cambia. Cada uno:
  `id`, `short`, `channel`, `request_type`, `status` (el que se muestra, `waiting` incluido), `role`, `from`, `to`,
  `title`, `created`, `updated`, `deadline` y `late: [{"type", "since"}]`. Orden: `created` ascendente.

### Retraso (v0.8, RET-1)

Lo calcula `gvsd/late.py`, puro. `since` es el instante en que el mensaje entró en Retraso. `overdue` va antes que `idle`.

- **`overdue`:** desde las 00:00 UTC del día siguiente al Plazo, si la Petición no está entregada ni es final (en
  espera, también). Si la Entrega se devuelve, vuelve a contar.
- **`idle`:** desde el último evento más N días (N del Repo de datos, 7 por defecto), si el mensaje le pide algo a
  alguien (la tabla de arriba). No en espera, finales ni Anuncios. En una Petición que salió de la espera
  (`open`, `seen` o `accepted`), los días cuentan desde lo más tarde entre el último evento y el que cumplió la Espera o
  la hizo caer (las etiquetas no traen fecha: si solo la cumplen ellas, desde el último evento).
- **Quién lo ve:** Origen y Destino. En un Cambio de contrato, cada Consumidor solo lo suyo, desde el último evento que
  le concierne; el Dueño, lo suyo y lo de sus Consumidores, con el `since` más antiguo. `show` y `list` dan la vista del
  Origen o del Dueño, en el mismo `late` de `gvsd.message/1`.
