# H3: la CLI `gvsd`

Especificación de H3 de la v0.1 ([`ddd.md`](ddd.md) §6): los subcomandos de la CLI sobre el núcleo de H1
([`h1-nucleo.md`](h1-nucleo.md)) y el Repo de datos de H2 ([`h2-repo-datos.md`](h2-repo-datos.md)). Usa los términos
de [`GLOSSARY.md`](../../GLOSSARY.md). Las decisiones marcadas **(por defecto)** las tomó el agente al empezar H3 y
son revisables hasta publicar la v0.1; las que decidió la persona, en Q-33 a Q-35 de
[`docs/questions.md`](../questions.md).

**Cierra cuando:** cada subcomando funciona con y sin `--json`, con tests sobre un remoto local (`--bare`) y sin red,
y una primera escritura real desde la nube en el Repo de datos (`gvsd repo add` de este repo) acaba en el remoto
(el pendiente de Q-26).

## Stack y límites

- Python ≥3.10, solo la biblioteca estándar; `argparse` como en `init`.
- La CLI decide **qué** evento escribir y lo comprueba contra el estado que calcula el núcleo; `DataRepo.write` lo
  escribe con su reintento. Toda operación de escritura es una `op(snapshot)` que vuelve a calcular el estado en cada
  intento: si el remoto avanzó y la transición ya no vale, se rechaza con `Refused`, sin escribir.
- La CLI solo toca, fuera del Repo de datos, el repo de la carpeta donde se ejecuta (para saber qué Repo actúa, para
  comprobar una Entrega y, con `fetch`, para escribir en el checkout los archivos que trae) y, en modo lectura, las
  etiquetas de los Repos esperados y el commit entregado del Destino, que `fetch` trae a una carpeta temporal.
- Todo lo que se imprime pasa por el `Redactor` de `init`, menos `path`, `to` e `into` en el resultado de un `fetch` que
  fue bien: tapar ahí un usuario del `origin` que también es una carpeta daría la ruta de otro archivo.

## Convenciones comunes

### Opciones de todos los subcomandos (por defecto)

| Opción | Qué |
|---|---|
| `--json` | salida para máquinas: un documento JSON en una línea en stdout |
| `--data <remoto>` | el Repo de datos (h2 §Dónde vive) |
| `--repo <owner/nombre o corto>` | el Repo que actúa; sin ella, el del `origin` de la carpeta actual (§El Repo que actúa) |
| `--no-refresh` | solo en lecturas: lee el clon local sin red (h2 §Leer) |
| `--via <texto>` | quién escribe, para `actor.via`; sin ella, la variable `GVSD_VIA` y, sin ella, `gvsd-cli` |

### Salida y errores

- Con `--json`: el documento en stdout y salida 0; un error, `{"error": {"code", "message"}}` en stdout y salida 1
  (como `init`). Sin `--json`: texto para personas en stdout, avisos y errores en stderr (`gvsd: error [<code>]: …`).
- **(por defecto)** Una lectura con el refresco fallido (`stale`) sigue: avisa en stderr y, con `--json`, lleva
  `"stale": true` y `"synced"` en el documento.
- Las escrituras devuelven `{"message": <id>, "short", "event", "event_id", "status" (el estado tras el evento),
  "commit", "attempts"}`.
- Códigos nuevos de H3, además de los de H2: `unknown_repo` (Repo sin alta o nombre corto desconocido),
  `unknown_message`, `ambiguous_id`, `not_allowed` (la transición no vale: lleva el motivo del núcleo, `wrong_repo`,
  `invalid_transition`…), `not_pushed` (Entrega que no está en el remoto), `not_in_repo` (sin `--repo` y fuera de un
  repo git con `origin`), `duplicate` (alta o Anuncio repetidos).
- Códigos de Equipos (v0.4): `not_permitted` (con permisos activos, el correo de git no puede escribir ese evento o
  cambiar Miembros; el mensaje dice quién y por qué), `no_email` (permisos activos y git sin `user.email`; el mensaje
  dice `git config --global user.email …` y de dónde lo lee gvsd), `unknown_member` (`members set|remove` de quien no es Miembro). `not_admin` es solo
  un código de `check`.
- Códigos de la v0.5 (`docs/design/v0.5.md`): `missing_piece` (una Entrega con archivos a la que le falta un archivo
  para alguna Pieza de la Petición; el mensaje lista las claves que faltan) y los de `fetch` (§Recibir):
  `not_available` (la Petición no tiene archivos que traer, o el commit, el repo o un archivo no se pueden traer),
  `checksum` (tamaño o `sha256` distinto del de la Entrega), `exists` (en su sitio hay otra cosa) y `unsafe_path` (una
  ruta entregada que no se puede escribir sin peligro en cualquier plataforma).

- Códigos de la v0.6 (`docs/design/v0.6.md`): `not_owner` (el contrato es de otro Repo; el mensaje lo nombra),
  `no_consumers` (nadie a quien avisar: no se crea), `wrong_schema` (el `$id` del borrador no es el que toca),
  `missing_response` (publicar sin la respuesta de alguien, que no se nombra con `--without`), `objection_open` (publicar
  con una Objeción sin contestar, o contestada y mantenida sin `--despite-objections`) y `still_declared` (`adapt
  --dropped` de un contrato que el Repo aún declara).

### El Repo que actúa (por defecto)

- Sin `--repo`: el `owner/nombre` del `origin` de la carpeta actual, en minúsculas (Q-28), sacado de la ruta de la
  URL igual que lo completa `home.complete_short` (los dos últimos componentes, sin `.git`). Sin `origin` o con uno
  local: `not_in_repo`, que dice que se pase `--repo`.
- `--repo` acepta `owner/nombre` o un nombre corto dado de alta; la app (H5) lo pasa siempre, porque no corre dentro
  de un repo.
- El Repo que actúa tiene que estar dado de alta para escribir (salvo `repo add`); para leer (`inbox`, `list`), no.

### Nombrar Repos y mensajes (por defecto)

- **Repo:** `owner/nombre` (en minúsculas al guardarlo y sin `.git`) o el nombre corto de su alta. Un nombre corto desconocido da
  `unknown_repo`.
- **Mensaje:** el ULID entero, el id corto (`P-7f3a2c`, la letra se comprueba; `C-7f3a2c` en un Cambio de contrato) o sus 6 caracteres solos, sin
  distinguir mayúsculas. Si dos mensajes casan, `ambiguous_id` con la lista de ids enteros; si ninguno,
  `unknown_message`.

### Actor

- `actor.kind` es `agent` en todo, salvo en `accept`, `reject`, `agree` y `object`, que solo vale la persona (h1 §Estado):
  la CLI escribe `person` solo con la opción explícita `--person` (Q-33); sin ella, los cuatro fallan con `usage` y el
  mensaje recuerda que esa decisión es de la persona. `close` también la admite: en un Cambio de contrato hace falta (sin
  ella, `not_allowed` con motivo `not_person`); en una Petición es opcional y solo cambia el `actor.kind` escrito.
  `actor.via` es lo de `--via`.

## Subcomandos

### Repos y Suscripciones

| Orden | Qué hace |
|---|---|
| `repo add [<owner/nombre>] [--short <corto>]` | da de alta el Repo (sin argumento, el que actúa; un argumento vacío, o argumento y `--repo` a la vez, `usage`); `--short` por defecto **(por defecto)** el nombre sin el prefijo `galivelop-` (`galivelop-grun` → `grun`), en minúsculas y ajustado al esquema (lo no admitido pasa a `-`, `foo.js` → `foo-js`; hasta 40; si no queda uno válido, `usage` pide `--short`). Ya dado de alta con el mismo corto: no escribe nada y lo dice; con otro corto, lo cambia. Corto usado por otro Repo: `duplicate` |
| `repo list` | los Repos dados de alta: `repo`, `short`, `added`, `subscriptions` |
| `subscribe <repo>` / `subscribe --remove <repo>` | añade o quita una Suscripción del Repo que actúa a los Anuncios de `<repo>` (dado de alta) |

- `--json` de `repo list`: `{"kind": "gvsd.repos/1", "repos": [<gvsd.repo/1>…]}` por `short`.
- Con permisos activos (v0.4), `repo add` y `subscribe` exigen ser Miembro con permisos sobre ese Repo: ver «Equipos».
- Las Suscripciones propuestas al dar de alta (ddd §Suscripciones) no entran en la v0.1: no hay de dónde deducirlas
  sin leer el repo Destino. **(por defecto)**

### Consumos (v0.6, `docs/design/v0.6.md`, ADR 0008)

| Orden | Qué hace |
|---|---|
| `consumes add <id>… [--where <ruta o nota>]` | el Repo que actúa declara que consume esos contratos; ya declarado con el mismo `where` (o sin él), no escribe nada; con otro, lo cambia |
| `consumes remove <id>…` | deja de declararlos; lo que no estaba no escribe nada |
| `consumes list [--contract <id>]` | lo declarado por cada Repo; con `--contract`, solo los Repos que lo declaran |
| `consumes scan` | solo lectura: lo que encuentra en el checkout y lo que falta por declarar |

- `<id>` es `<namespace>.<nombre>/<versión>` de galivelop-artifacts (`gart/kind_id.py`); mal formado, `usage`. Uno del
  propio Repo (su namespace en `gart/namespaces.json`, comparando solo el nombre del Repo) es `not_allowed`; un
  namespace que no está en la tabla se admite. El Repo que actúa tiene que estar dado de alta (`unknown_repo`).
- Permisos: `add` y `remove` piden lo mismo que `subscribe` (`authorize_repo`). La escritura se rehace sobre el estado
  nuevo si el remoto avanzó (ADR 0004): dos máquinas que declaran a la vez conservan las dos. Los contratos se guardan
  ordenados por identificador; `added` es el instante de la primera declaración.
- `--json` de `add` y `remove`: `{"repo", "action": "added"|"removed"|"unchanged", "changed", "unchanged", "contracts",
  "commit", "attempts"}`. `list`: `gvsd.consumes.list/1` (`{"consumes": [<gvsd.consumes/1>…]}` por Repo, con `stale` y
  `synced` si el refresco falló).
- **`scan`** corre en el checkout (la raíz del repo de git de la carpeta actual), con el Repo de datos para saber lo
  declarado. Lee los archivos con seguimiento de git (`git ls-files -s -z`: nombres con espacios, `ñ` o saltos de línea
  llegan enteros; en un conflicto de merge, cada archivo una vez), sin seguir enlaces, sin submódulos, sin `gart/`
  (copia ajena) y sin binarios (un NUL en los primeros 8 KiB); uno borrado del disco se salta, uno de más de 1 MiB se
  salta y se dice en `skipped`, y uno que no se pudo leer se dice en `unreadable` (`{path, reason}`). Busca los
  identificadores de los namespaces de la tabla que no son del propio Repo y los de los que el Repo ya declara (aunque
  la tabla no los conozca), enteros: ni dentro de otro nombre
  (`xgrun.lock/1`) ni con más versión (`grun.lock/1.5`, `gworld.pack/01`); `w3.org/2000` no sale porque `w3` no está en
  la tabla.
- `--json` de `scan`: `gvsd.consumes.scan/1`: `found` (`{id, paths, declared}`, en archivos que no son `.md`), `docs`
  (`{id, paths}`: solo en `.md`, sin proponer), `gone` (declarado y no visto en los archivos con seguimiento, con su `where`: puede
  que se lea de otra forma, sin nombrar el identificador, o en un archivo que no se leyó; `scan` no sugiere nunca
  `remove`), `skipped` y `unreadable`, con `stale` y `synced` si el refresco falló. Siempre salida 0. La orden que
  sugiere para declarar lo que falta lleva `--repo` y `--data` si se dieron, y el texto de `where` y de las rutas
  nunca imprime un salto de línea ni un carácter de control sin comillas.
- Un `consumes/` ilegible o inválido del propio Repo no se da por vacío: `add` y `remove` son `bad_write` (con la ruta
  y el motivo), y `scan` y `list` avisan por stderr sin tocar el `--json` de stdout.
- `check` informa de un `consumes/` ilegible o inválido y de uno cuyo Repo no está dado de alta (`unregistered_repo`).

### Crear

| Orden | Qué escribe |
|---|---|
| `send <destino> --type <tipo> --title <texto> [--body <texto> \| --body-file <ruta o ->] [--wait <repo>@<versión>] [--pieces-file <ruta o ->] [--path <ruta>]... [--commit <sha>] [--deadline <AAAA-MM-DD>]` | `created` de una Petición |
| `notify <destino> --title <texto> [--body …]` | `created` de un Aviso |
| `propose <destino> --title <texto> (--body <texto> \| --body-file <ruta o ->) [--repos <a,b>] [--commit <sha>]` | `created` de una Propuesta al flujo (v0.7); el cuerpo es obligatorio (`usage`); `--repos` acepta `owner/nombre` o cortos, dados de alta; `gvsd` no sabe cuál es el Repo del flujo: vale cualquier Repo dado de alta |
| `announce <versión> [--title <texto>] [--body …]` | `created` de un Anuncio de versión; título por defecto `<corto> <versión>` |

- `<destino>` tiene que estar dado de alta, como el Origen (Q-34); si falta uno, `unknown_repo` con la orden
  `gvsd repo add` que lo da de alta. Destino = Origen: `not_allowed`.
- `--type` es un Tipo de petición de h1; `--wait grun@0.4` es una Espera de versión sobre un Repo dado de alta.
- `--pieces-file` (v0.5) es un arreglo JSON de Piezas (`key`, `description`, y `format`, `width`, `height`, `path`
  opcionales: `docs/design/v0.5.md`), solo con `--type activo`; se lee como `--body-file` (UTF-8, `-` la entrada
  estándar; pedir la entrada estándar también el cuerpo es `usage`). Archivo ilegible, JSON mal formado (claves
  repetidas, `NaN`, anidado sin fin), no un arreglo, Pieza inválida o clave repetida: `usage`, con la posición y la
  clave de la Pieza, y nada escrito. Sin la opción, el evento es el de siempre.
- `--path` y `--commit` (v0.7) acotan una Consulta y solo valen con `--type consulta` (`usage` con otro
  tipo): `--path` repetible y relativa a la raíz del Destino, `--commit` hexadecimal de 4 a 64 (se guarda tal cual, sin
  comprobarlo en git). Una Consulta no admite `--pieces-file` ni `--wait`.
  Datos del `created`: `paths`, `commit`.
- `--deadline` (RET-1) es el Plazo de una Petición de cualquier tipo: una fecha real `AAAA-MM-DD` (`usage` si no). En una
  Consulta es el dato `deadline` del `created`; en las demás, un evento `deadline` del Origen en el mismo commit, para
  que un `gvsd` anterior, que no admite ahí la fecha, siga viendo la Petición.
- **(por defecto)** El DDD llama a todo `send`; el Aviso tiene su propia orden, `notify`, para que el Canal no
  dependa de una opción que se olvida.
- `announce` de una versión ya anunciada por ese Repo: `duplicate`. La versión cumple el patrón de h1 (`0.4`, sin `v`).

**Cambio de contrato (v0.6).** `change <contrato> [--to <contrato>] --title <texto> (--body … | --body-file …) --commit
<sha> --schema <ruta> [--also <repo>]... [--breaking]` escribe su `created` (`gvsd/change.py`):

- El Repo que actúa es el Dueño según `gart/namespaces.json` (`not_owner`); un namespace que no está en la tabla vale, con
  un aviso. `--to` es una versión mayor del mismo contrato. Sin `--to`, es compatible; `--breaking` sin `--to`, solo en
  una `/0`. El cuerpo es obligatorio, como en el esquema. `--commit` lleva 7 cifras como mínimo y un contrato, 200 caracteres como máximo (los del esquema). Todo lo demás es `usage`, antes de la red.
- **Consumidores:** los que declaran la versión de ahora en el momento de escribir, más los `--also` (dados de alta; repetir
  uno no es un error). El propio Dueño no entra (`--also` con él, `not_allowed`, `same_repo`). Quien lo declara sin estar
  dado de alta, o en un archivo que no se puede leer, queda fuera con un aviso. Ninguno: `no_consumers`.
- **Borrador:** se comprueba como el commit de una Entrega, en un checkout del Dueño (`not_in_repo`, `not_pushed`).
  `--schema` es un archivo de ese commit, desde la raíz: si falta, o es una carpeta, un enlace o un submódulo, `usage`. Si
  es JSON (se llama `.json` o contiene un objeto JSON), su `$id` es la versión nueva o, sin `--to`, la de ahora
  (`wrong_schema`); un `.json` que no se entiende es `usage`.
- Dos cambios abiertos del mismo contrato valen.

`publish <id> (--commit <sha> | --version <v>) [--without <repo>]... [--despite-objections --reason <texto> --person]`
escribe el `publish` del Dueño (`gvsd/change.py`):

- Un mensaje retirado es `not_allowed` (`after_final`) antes que nada: el núcleo ignoraría la retirada y el motivo sería un
  `clock` falso. Después, el núcleo (Dueño, estado `open`, Canal) y el reloj, como en las demás transiciones.
- **Los que entran:** los Repos dados de alta que declaran el contrato de ahora y aún no son Consumidores, sea cuando sea
  que lo declararon (también antes del `created`, si se dieron de alta después); el Dueño no. Quien lo declara sin alta
  queda fuera con un aviso. Un `publish` que añade alguno con un instante no posterior al `updated` del mensaje es
  `not_allowed`, `clock`: contarían desde antes de lo ya escrito y `check` daría `not_permitted` a una respuesta
  legítima del Dueño.
- **Respuestas** (solo en un cambio que rompe): una Objeción sin contestar, `objection_open`, siempre; las que faltan
  (`pending` o `seen`), `missing_response` con la lista, salvo que `--without` (repetible) las nombre todas, y nombrar a
  otro es `usage`; una Objeción contestada y mantenida, `objection_open`, salvo `--despite-objections`, que pide `--reason`
  y `--person` (`usage`). El evento deja escrito `without`, `despite` y `reason`.
- `--commit` (7 cifras como mínimo) se comprueba en el remoto, en un checkout del Dueño (`not_in_repo`, `not_pushed`);
  `--version` sin Anuncio del Dueño solo avisa, como en una Entrega.

`adapt <id> (--commit <sha> | --version <v> | --dropped)` escribe el `adapt` de un Consumidor (`gvsd/change.py`):

- El núcleo decide si vale (Consumidor, publicado, sin adaptar); el último que se adapta cierra el mensaje.
- En la misma escritura, su `consumes/` pasa del contrato de ahora al nuevo, con su `where`; si no declaraba el de ahora,
  se añade el nuevo; un cambio compatible no lo toca. Un `consumes/` que no se puede leer es `bad_write`.
- `--dropped`: si aún declara el contrato de ahora o el nuevo, `still_declared` con la orden `consumes remove`.
- `--commit` se comprueba en un checkout del Consumidor, como en `publish`; `--version`, igual.

### Transiciones

| Orden | Evento | Extra |
|---|---|---|
| `ack <id>` | `ack` | |
| `accept <id> --person` / `reject <id> --person [--reason <texto>]` | `accept` / `reject` | actor `person` (Q-33) |
| `defer <id> --person --reason <texto>` / `apply <id> --version <v>` | `defer` / `apply` | Propuesta (v0.7): `defer` solo persona y con motivo; `apply` del Destino, con la versión del flujo (sin `v`). `reject --reason` es obligatorio en una Propuesta (`not_allowed`, `bad_content`) |
| `deliver <id> (--commit <sha> \| --version <v> \| --file <ruta> \| --answer <texto> \| --answer-file <ruta o ->) [--files <ruta>]... [--piece <clave>=<ruta>]... [--candidate <clave>=<ruta>]... [--without <clave>]...` | `deliver` | §Entrega; `--answer` (v0.7) es la Entrega de una Consulta: `delivery: {"answer": texto}`, sin git ni archivos, y excluye las demás opciones (`usage`); una Consulta con commit, versión o archivo, o `--answer` en otra Petición, `not_allowed` (`bad_content`) |
| `close <id> [--person] [--reason …]` / `withdraw <id> [--reason …]` | `close` / `withdraw` | |
| `return <id> --reason <texto>` | `return` | Devolución (v0.5): del Origen, de `delivered` a `accepted`; el motivo es obligatorio y no puede estar en blanco (`usage`). Con permisos activos exige `sends` del canal, como las demás acciones del Origen (`not_permitted`); desde el Destino o fuera de estado, `not_allowed` con su motivo |
| `agree <id> --person [--reason …]` / `object <id> --person --reason <texto>` | `agree` / `object` | un Consumidor de un Cambio de contrato, tras su Acuse y hasta que se publique |
| `reply <id> <texto>` (o `--text-file <ruta o ->`) | `reply` | `--objection <repo>`: el Dueño contesta la Objeción de ese Consumidor; en otro Canal, `usage` |
| `wait <id> <repo>@<versión>` | `wait` | |
| `deadline <id> <AAAA-MM-DD>` | `deadline` | pone o cambia el Plazo de una Petición; solo el Origen, desde cualquier estado no final; una fecha que no existe, `usage`; con permisos activos exige `sends` |

- Antes de escribir, la CLI aplica el evento con el núcleo sobre el estado del intento (`compute` con el evento nuevo
  añadido): si el núcleo lo ignoraría, `not_allowed` con su motivo y nada escrito. Así no hay dos tablas de
  transiciones.
  **(por defecto)** El motivo va entre paréntesis en el mensaje y, con `--json`, en `error.reason`
  (`{"error": {"code": "not_allowed", "message", "reason"}}`). Si el evento nuevo, por su `at`, haría que otro ya escrito
  dejara de aplicarse (el reloj de otra máquina iba adelantado), también es `not_allowed`, con motivo `clock`.
  Lo es igual un `deadline` o un `wait` que otro ya escrito con un `at` posterior pisaría.
- En un Cambio de contrato, `clock` es también una respuesta que no es posterior a lo último del Consumidor que toca (h1
  §Eventos contradictorios). Si aun con el reloj en hora no valdría, el motivo es ese otro.
- **Acuse en el Buzón:** `inbox --ack` da el Acuse a cada item con `action: ack`, en una sola escritura, y devuelve
  el Buzón ya con los estados nuevos. Es lo que llamará el gancho de inicio del flujo (H4). **(por defecto)**
  `stale` es el de lo que usó la escritura (que trae el remoto); sin nada que escribir, el de la lectura previa, con
  su aviso en stderr.

### Entrega (por defecto)

Se comprueba en el repo de la carpeta actual, que tiene que ser el Destino (su `origin` casa con el Repo que actúa;
si no, `not_in_repo`, que dice que se ejecute desde un checkout del Destino):

- `--commit <sha>`: `git fetch origin` y `git branch -r --contains <sha>` no vacío; se guarda el sha entero
  (`git rev-parse`). Sin rama remota que lo contenga, o con el fetch fallido: `not_pushed` (la regla P2 del DDD); un
  fetch que no responde en 60 s, `network`. El núcleo valida la transición antes: una Entrega que no valdría no toca git.
- `--file <ruta>`: la ruta, relativa a la raíz del repo, existe en la rama por defecto remota (`git cat-file -e
  origin/HEAD:<ruta>` tras el fetch); si no, `not_pushed`.
- `--version <v>`: sin comprobación; si el Destino aún no la ha anunciado, un aviso lo recuerda.

**Archivos de la Entrega (v0.5).** `--files <ruta>`, `--piece <clave>=<ruta>` y `--candidate <clave>=<ruta>`
(repetibles; la clave es lo anterior al primer `=`) llevan `data.files` en el evento; `--without <clave>` entrega sin
una Pieza a sabiendas. Piden `--commit` (y `--without`, además, alguna de las tres): si no, `usage`. Sin ninguna de
las cuatro, `deliver` escribe lo de siempre, también con una Petición con Piezas.

- Las rutas son relativas a la raíz del repo, se corra donde se corra, y valen para un archivo o una carpeta (todos los
  archivos de debajo, recursivo). Se ordenan por ruta. Un archivo que sale por `--files` y por `--piece` o `--candidate`
  va una vez, con su Pieza; el mismo archivo en dos Piezas, o a la vez como `--piece` y `--candidate`, es `usage`. Solo
  `--candidate` lleva `candidate: true`. Más de 1000 archivos, o ninguno: `usage`.
- Todo se lee del commit que `Checker._commit` confirmó en el remoto (`not_pushed`), nunca del disco:
  `git --literal-pathspecs ls-tree -r -z --full-tree <sha> -- <rutas>` (rutas literales, no patrones; nombres en
  UTF-8 estricto; sin `-l`, que en un clon parcial traería los objetos uno a uno) y un solo `git cat-file --batch`
  para el tamaño y el `sha256` de los bytes del blob, sin filtros (`git.blob_digests`, por trozos). Una ruta que no está en el commit, un enlace simbólico (120000), un submódulo
  (160000), un puntero de Git LFS, un nombre que no es UTF-8 o una ruta que el núcleo rechazaría
  (`core._is_relative_path`): `usage`, con la ruta, también si estaba dentro de una carpeta.
- Lo que se entrega pasa además por la comprobación de rutas de `fetch` («Recibir», `paths.check_paths`): un nombre que
  no vale en todas las plataformas, o dos que chocan, es `usage` antes de escribir el evento.
- **Entrega completa:** si la Petición tiene Piezas, cada una necesita al menos un archivo con `--piece` o
  `--candidate`, o su `--without`; si no, `missing_piece`. Los de `--files` sin más no son de ninguna Pieza. Un
  `--without` de una clave que la Petición no tiene o que también lleva archivo es `usage`; una clave de `--piece` o
  `--candidate` que la Petición no tiene, `not_allowed` con `bad_content`.
- **Orden:** el núcleo valida la transición; luego lo que no necesita git (claves y Piezas); luego `confirm` hace su
  git una vez, fuera del candado; y el núcleo valida otra vez el evento ya con sus archivos. Nada se escribe si falla.

### Recibir (v0.5)

`gvsd fetch <id> --into <carpeta> [--piece <clave>]... [--force]` deja en el Origen los archivos de la Entrega vigente,
comprobados. No escribe ningún evento ni cierra la Petición; lee el Repo de datos como `show` (`--no-refresh` incluido).

- **Dónde se corre:** en un checkout del Origen de la Petición (su `origin`, sin alias `insteadOf`); si no, `not_in_repo`,
  también con `--repo`, que no lo sustituye: si nombra otro Repo, también es `not_in_repo`.
- **Qué vale:** una Petición `delivered` o `closed` cuya Entrega lleva archivos; si no, `not_available`. `--piece` trae
  solo esas Piezas y sus candidatas; una clave sin archivos en la Entrega, `usage`.
- **De dónde:** del `origin` del checkout con el dueño y el nombre del Destino (`home.complete_short`), con el git de la
  máquina y sus credenciales. Se trae solo el commit entregado (`fetch --depth=1 --no-tags`, por su sha entero) a repos
  `--bare` temporales, sin plantilla ni ganchos de la máquina y nombrados con `--git-dir` (vale con
  `safe.bareRepository=explicit`). Primero solo sus carpetas (`--filter=blob:none`) y luego, por su id, solo los blobs de
  los archivos pedidos; si el remoto o el git de la máquina no lo permiten, el commit con todos sus archivos. Las
  credenciales del remoto no se escriben en esos repos. Cualquier fallo es `not_available`; sin respuesta en 600 s entre
  todas las llamadas, `network`. La configuración de git propia del checkout (`.git/config`) no llega a ese repo temporal: un alias o unas
  credenciales tienen que estar en la global.
- **Dónde caen:** en `--into` (relativa a la carpeta actual; se crea), sin la carpeta común de **todas** las rutas de la
  Entrega, también con `--piece`: un archivo cae siempre en el mismo sitio. `--into` fuera del checkout o dentro de su
  carpeta de git, siguiendo enlaces, es `usage`. Un worktree dentro de su repo bare es un checkout como otro cualquiera.
- **Rutas (`unsafe_path`), igual en todas las plataformas y para toda la Entrega, también con `--piece`:** absolutas, con
  `..`, `\`, `<>:"|?*` o caracteres de control, nombres reservados de Windows (también con extensión), un segmento
  acabado en punto o espacio, un segmento `.git` (o `git~1`), y dos rutas que son la misma, o una el archivo y otra la
  carpeta, al ignorar mayúsculas y forma Unicode. También si en su sitio, o en una carpeta de camino, hay un enlace
  simbólico o una junction, o si el archivo caería en la carpeta de git del checkout, se llame como se llame
  (`--separate-git-dir`). `deliver` ya rechaza las rutas malas; `fetch` las mira otra vez porque el evento puede venir
  de otro cliente.
- **Contenido:** cada ruta tiene que ser en el commit un archivo normal (`not_available`, con la ruta) con el tamaño y el
  `sha256` de la Entrega (`checksum`, con la ruta); el tamaño se mira antes de copiar un solo byte. Se escriben los bytes
  del blob, sin filtros; el permiso ejecutable del commit no se conserva, y un archivo sustituido con `--force` mantiene
  los permisos que tenía.
- **Lo que ya está:** con los mismos bytes, se salta; distinto, `exists` con la lista, salvo con `--force`. Una carpeta
  donde va un archivo, o al revés, es `exists` también con `--force`.
- **Todo o nada:** primero se comprueba todo; luego cada archivo se copia a un temporal a su lado y, con todos copiados,
  se ponen en su sitio. Un fallo o un Ctrl-C a mitad lo deshace: se borra lo nuevo y lo sustituido recupera su contenido.
  Un Ctrl-C con todos ya en su sitio los deja y termina la limpieza; en ningún caso quedan temporales.
  Si algo no se puede deshacer, el error dice dónde quedó la copia. Un fallo del disco es `git`, como en las demás órdenes.
- **`--json`:** `{"id", "commit", "into", "files": [{"path", "to", "status", "piece"?, "candidate"?}]}`; `status` es
  `written`, `replaced` o `same`; `into` y `to`, relativas a la raíz del checkout, con `/`. Con `stale` y `synced` como las
  demás lecturas.

### Leer

| Orden | Qué devuelve |
|---|---|
| `inbox [--ack]` | el Buzón del Repo que actúa (`gvsd.inbox/1`), más los Anuncios de sus Suscripciones de los últimos 30 días **(por defecto)** en texto; con `--json`, solo el documento del esquema |
| `inbox --all` | el Buzón de cada Repo de `repo list`, en su orden (`gvsd.inboxes/1`: `kind`, `at` e `inboxes`, un `gvsd.inbox/1` por Repo); solo lectura y sin Repo que actúa: ver abajo (v0.8, Q-135) |
| `list [--channel request|notice|proposal|announcement|change …] [--status …] [--from <repo>] [--to <repo>] [--all]` | los mensajes (sin `--all`, los no finales y los Anuncios de 30 días), por `created` |
| `show <id>` | un mensaje con su Hilo, su Entrega, su Espera y la lista de eventos aplicados e ignorados |
| `check` | §`gvsd check` |

- **`inbox --all`:** un solo proceso y un solo fetch del Repo de datos; cada elemento es lo que da
  `inbox --repo <él> --json`, con el mismo `at` en todos, permisos incluidos, y sin `ack`. Si el refresco falla,
  `stale` y `synced` van arriba y en cada Buzón. Sin Repos, `inboxes` vacía. En texto, lo de `inbox` para cada Repo,
  con sus Anuncios. No mira el Repo que actúa (funciona fuera de un checkout) y admite `--no-refresh`; con `--ack`
  (solo lee) o con `--repo` (ya los cubre todos) es `usage`.
- **Esquemas nuevos (por defecto):** `gvsd.message/1` (lo que da `show --json` y cada item de `list --json`) y
  `gvsd.list/1` (`kind`, `at`, `stale`, `items`), para que la app (H5) lea un contrato y no la salida de turno.
  `gvsd.repos/1` para `repo list`. Los cuatro, con el formato de gart y validados en los tests.
- **Cambio de contrato (v0.6):** el documento lleva `contract`, `draft`, `consumers` y, publicado, `published`, y no `to`;
  `answered` solo va con `response: objected`; `published` lleva además `without`, `despite` y `reason` si los tiene, `closed` (`{at, reason}`) el `close` aplicado y cada respuesta `objection` si contesta una Objeción. `list --to <repo>` da los que tienen a ese Repo de Consumidor. `show` da en
  texto el identificador de ahora y el nuevo, el borrador, la publicación y una línea por Consumidor. Sus textos libres
  (título, cuerpo, motivos, Hilo, `via`) salen escapados si llevan caracteres de control, y los de varias líneas, con
  sangría: no pueden imitar otra línea.
- **Propuesta (v0.7):** el documento lleva `to`, y `repos`, `commit`, `reason` (el de la última decisión) y
  `applied_version` solo si los tiene; `show` los da en texto y `list --status` admite `deferred` y `applied`.
  Con permisos activos, `propose`, `ack`, `accept`, `reject`, `defer`, `apply`, `withdraw` y `reply` piden `sends` del
  Origen al Destino o `receives` del Destino, como las demás acciones (`not_permitted`).
- Las lecturas calculan con `core.compute(events, versions)`, con `versions` de §Versiones publicadas.
- **Retraso (v0.8, RET-1):** `inbox` (también `--all` y `--ack`), `show` y `list` lo enseñan, con los días del Repo de
  datos (ver `h1-nucleo.md`, «Retraso»). En texto, `inbox` añade «, N late» a su primera línea y, tras `late:`, una
  línea por mensaje: corto, título y motivo (`overdue since …`, `idle since …`). `list` lo añade al final de la línea y
  `show` da una línea `late:`.

### Equipos (v0.4, `docs/design/v0.4.md`)

| Orden | Qué hace |
|---|---|
| `members add <correo> [--admin] [--receives REPO…] [--sends DESDE:A…]` | alta de un Miembro (`REPO` es `owner/nombre` o `owner/*`) |
| `members set <correo> [--admin\|--no-admin] [--receives …] [--sends …]` | cambia solo lo dado; las listas se reemplazan |
| `members remove <correo>` | entrada `removed: true` en su historial |
| `members list` | `{"active", "members": [{email, admin, receives, sends}]}` con lo vigente ahora |

- **`active`** de `members list`: los permisos cuentan; puede ir con `members` vacía cuando están cerrados por un
  Miembro ilegible o sin entrada válida (LEV-2, `docs/design/v0.4.md` §Por defecto).

- **Un solo patrón de correo** (`members.EMAIL_PATTERN`, el de los esquemas `gvsd.event/1`, `gvsd.member/1` y
  `gvsd.message/1`): minúsculas, sin espacios ni `/ \ : * ? " < > |` (el correo da nombre a `members/<correo>.json`, que
  tiene que valer en Windows: sin nombres reservados como `con.x@…`). Un `user.email` de git que no lo cumple da
  `usage` («not a valid email»), no se descarta en silencio; un correo de Miembro inválido, `usage`. Dos correos que
  dan el mismo archivo (`x@y__at__z` y `x__at__y@z`) no pueden ser Miembros a la vez: el segundo `add` da `duplicate`.
- Cada cambio añade una entrada a `history` (`at`, `by` = `user.email` de git). Solo un admin cambia Miembros
  (`not_permitted`); no se deja un Repo de datos sin admin (`not_allowed`).
- **El primer `members add`** de un Repo de datos sin `members/` escribe antes (un ms) al autor como admin
  (`receives` y `sends` = `owner/*` de cada dueño de los Repos dados de alta) y luego el alta pedida, en un solo commit:
  `replay` acepta primero al autor.
- **De dónde sale el correo** (Q-96): dentro de una carpeta de trabajo de git, su `git config user.email` (local o
  global), como hasta ahora; fuera de una (la app y el Vigía lanzan la CLI desde cualquier sitio), el del clon del
  Repo de datos (`git -C <clon> config user.email`), que cae al global si el clon no tiene uno propio. Se lee una vez
  por orden, y las lecturas no lo piden si el Repo de datos no tiene `members/`.
- **Escribir:** todo evento lleva `actor.email` (`user.email` de git, en minúsculas) si hay. Con permisos activos, la
  `op` rechaza con `members.denied` (la misma regla de `check`): sin correo, `no_email`; no Miembro o fuera de
  permisos, `not_permitted`. Sin `members/`, nada cambia.
- **Cambio de contrato (v0.6):** crear, publicar, cerrar, retirar y responder como Dueño piden `sends` del Dueño a todos
  los Consumidores (al publicar, también a los que entran); `ack`, `agree`, `object`, `adapt` y responder como Consumidor,
  `receives` en él. Un Repo que no es ninguno de los dos, `not_permitted`. `check` usa los Consumidores que el mensaje tenía
  en el instante de cada evento: los que entran al publicar cuentan desde la publicación, y un `created` o un `publish` que
  el núcleo ignora no cambia quiénes son. **(por defecto)** Si el Dueño es también Consumidor, sus acciones de
  Consumidor piden `receives`, y una respuesta que no contesta una Objeción vale con cualquiera de los dos permisos.
- **`repo add` y `subscribe`** (Q-97): con permisos activos, solo un Miembro admin o con `receives` o `sends` sobre ese
  Repo; si no, `not_permitted` (o `no_email`). `repo add` (alta o cambio de nombre corto) acepta `sends` con el Repo de
  origen o de destino (quien envía a un Repo lo da de alta para poder enviarle); `subscribe`, solo de origen o
  `receives` sobre el Repo que actúa (cambia lo que le llega). Sin `members/`, ni se pide el correo.
- **Leer (`inbox`, `list`, `show`, `inbox --ack`; `check` no se filtra):** con permisos activos solo se ven los mensajes
  que `members.can_see` permite al correo: Petición o Aviso, si recibe en su Destino (`receives`) o puede enviar del
  Origen a ese Destino (`sends`); Anuncio, si puede enviar desde el Origen o recibir en un Repo suscrito al Origen; Cambio de contrato,
  si recibe en algún Consumidor o puede enviar del Dueño a alguno. Lo demás se calcula
  como si no existiera (salvo las versiones publicadas: cuentan todos los Anuncios, también los ocultos, para que una
  Espera dé el mismo estado a todos) (`show` da `unknown_message`). No Miembro: nada. Sin correo: `no_email`. `inbox --ack` solo
  acusa lo visible y rechaza con `not_permitted` lo que no puede acusar.

### Ajustes (v0.8, RET-1)

| Orden | Qué hace |
|---|---|
| `settings` | `{"idle_days", "default"}`: los días sin moverse para el Retraso; `default` si no los fija un archivo válido |
| `settings --idle-days N` | los cambia; añade `action` (`changed` o `unchanged`), `commit` y `attempts` |

- `N` es un entero de 1 a 365; si no, `usage`.
- Con permisos activos solo cambia un admin (`not_permitted`, o `no_email`). Leer no pide nada.
- El valor ya escrito no hace commit. Sin archivo, `--idle-days 7` sí lo escribe. Uno ilegible se reescribe.
- No exige que el Repo actual esté dado de alta. `--no-refresh` no va con `--idle-days`.

### Versiones publicadas (Q-35)

- Para cada Repo con una Espera de versión pendiente (en una Petición no final), la CLI lee sus etiquetas con
  `git ls-remote --tags <remoto>`, con el remoto completado como `home.complete_short` y tiempo límite de 10 s
  **(por defecto)**; las que no responden se dejan fuera con un aviso. Solo los Anuncios cuentan con `--no-refresh`.
- Las etiquetas de los Repos esperados se leen a la vez (hasta 8), cada uno con su tiempo límite, en todas las
  órdenes; los avisos salen en el mismo orden siempre.
- Se leen solo los Repos esperados, no todos: una Espera es rara y cada consulta cuesta red. Las órdenes que escriben
  leen siempre (no tienen `--no-refresh`) y solo las que pueden cambiar una Espera (`send`, `wait` y las transiciones,
  `deliver` incluida); un Repo sin alta no se consulta. **(por defecto)**

### `gvsd check`

Informa de lo que no entra en el estado: `problems` del Snapshot (h2, también los de `consumes/` y `gvsd-settings.json`), eventos ignorados del núcleo con su motivo
(h1), eventos inválidos y Repos de `to`, `wait`, `consumers` o `subscriptions` sin alta. `--json`, sin esquema propio
**(por defecto)**: `{"ok", "problems": [{"path" o "event", "code", "message"}], "stale"}`.
Salida 0 si `ok`, 1 si hay problemas (para usarlo en el CI o en un gancho). **(por defecto)**

## Módulos (por defecto)

| Módulo | Qué |
|---|---|
| `gvsd/cli.py` | `main`, el parser, salida y errores (lo de `init` sigue aquí) |
| `gvsd/context.py` | el Repo que actúa, nombrar Repos y mensajes, `actor` |
| `gvsd/ops.py` | las `op` de escritura: crear, transiciones, alta, Suscripción y Consumos; comprobación con el núcleo |
| `gvsd/change.py` | crear un Cambio de contrato: qué cambia, sus Consumidores y su borrador |
| `gvsd/consumes.py` | los Consumos: identificadores, nombre del archivo y `scan` |
| `gvsd/delivery.py` | comprobar una Entrega en el repo de la carpeta actual |
| `gvsd/paths.py` | qué rutas puede llevar una Entrega en cualquier plataforma; la usan `deliver` y `fetch` |
| `gvsd/fetch.py` | `fetch`: traer los archivos de una Entrega, comprobarlos y escribirlos, todo o nada |
| `gvsd/versions.py` | versiones publicadas por las etiquetas del remoto (consulta inyectable) |
| `gvsd/views.py` | documentos de `list`, `show`, `repo list`, `check` y sus textos |
| `gvsd/schemas/` | `gvsd.message.1`, `gvsd.list.1`, `gvsd.repos.1`, `gvsd.inboxes.1`, `gvsd.consumes.1`, `gvsd.consumes.list.1`, `gvsd.consumes.scan.1` |

## Tests

Con `git` real, remoto `--bare` temporal y `GVSD_HOME` temporal, como en H2; sin red (privacidad, etiquetas y `gh`
inyectados).

- Cada subcomando con y sin `--json`; cada `--json` valida contra su esquema cuando lo tiene.
- El ciclo entero de una Petición entre dos Repos (dos carpetas con `origin` distinto sobre el mismo Repo de datos):
  `send` → `inbox` → `ack` → `accept` → `deliver --commit` → `close`, y `reject`, `withdraw`, `reply`, `wait`.
- Cada transición no válida da `not_allowed` con el motivo del núcleo y no deja commit.
- Carrera: dos `accept` a la vez desde dos clones: uno entra, el otro acaba en `not_allowed` tras el reintento.
- Ids: entero, corto, sufijo, mayúsculas, ambiguo, desconocido.
- Entrega: commit subido, commit solo local (`not_pushed`), archivo en la rama remota y fuera de ella.
- Rutas de una Entrega (`tests/test_paths.py`): cada nombre inseguro y cada choque, con su motivo.
- `fetch` (`tests/test_fetch.py`): bytes exactos, cada motivo de rechazo sin nada escrito, un fallo en cada paso de la
  escritura y un Ctrl-C en cada una de sus líneas.
- Espera: `send --wait` deja la Petición en `waiting` y fuera del Buzón; un `announce` o una etiqueta inyectada la
  devuelve a `open`.
- `inbox --ack` da el Acuse a todo en un solo commit; `check` informa un evento ignorado y sale con 1.
- Ningún secreto de un remoto con credenciales sale en ninguna salida.

## Lo que no se prueba aquí

- **Nube (Q-26, resto):** la primera escritura real en `Zeldris/gvsd-data` desde una sesión en la nube. **Hecha el
  2026-12-06:** `python3 -m gvsd repo add --json` en este repo dio `added` (`shared-dealer`, commit `96ae349`, un
  intento) y el commit está en `origin/HEAD` del Repo de datos; repetirla no escribe nada.
- **Acceso desde la nube (cómo llega cada Repo al Repo de datos):** gvsd no necesita configuración, porque deriva el
  remoto del `origin` (h2 §Dónde vive, paso 4: `…/zeldris/<repo>` → `…/zeldris/gvsd-data`) y usa el mismo proxy de
  git de la sesión. Lo que sí hace falta es que la sesión tenga permiso de escritura sobre `zeldris/gvsd-data`: una
  sesión en la nube solo llega a los repos que tiene enlazados. Se consigue añadiendo `gvsd-data` a los repositorios
  del entorno de la nube que usan los Repos, o enlazándolo en la sesión (en Claude Code, `add_repo` con acceso de
  escritura). Sin eso, la primera orden falla al clonar o al subir (no comprobado qué código da). Que el agente de cada
  Repo se entere de su Buzón sin pedirlo es H4 (el gancho de inicio del flujo).
- **Windows:** sigue siendo de H6.
