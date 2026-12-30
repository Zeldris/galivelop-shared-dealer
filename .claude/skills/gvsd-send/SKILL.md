---
name: gvsd-send
description: Cuándo y cómo crear una Petición, un Aviso, una Propuesta al flujo o un Cambio de contrato con gvsd (send, notify, propose, change, consumes), apuntarlo en la bitácora y cerrarlo tras comprobar la Entrega. Úsala cuando el trabajo necesita algo de otro repo, o cuando otro repo tiene que saber algo de este; en lugar de escribir peticion-*.md, pedido-*.md o aviso-*.md, o de preguntar si se abre un issue; también cuando la retro concluye que el flujo debería cambiar.
---
<!-- gvsd-skill: version=0.7.0 -->

# gvsd-send

Los repos se piden cosas con la CLI `gvsd`; los mensajes viven en el Repo de datos, nunca en el repo Destino.

## Qué crear

- **Petición** (`gvsd send`): otro Repo tiene que **hacer y entregar** algo (un cambio de contrato, publicar una
  versión, integrar un protocolo, un activo, un alta en un catálogo). Se cierra cuando llega su Entrega.
- **Aviso** (`gvsd notify`): otro Repo tiene que **saber** algo; basta con su Acuse.
- **Propuesta** (`gvsd propose`): lo que **el flujo** (el repo del flujo de trabajo) debería cambiar, visto desde
  este Repo; ver «Propuesta al flujo».
- **Anuncio** (`gvsd announce <versión>`): este Repo publicó una versión; lo leen sus suscritos.
- **Cambio de contrato** (`gvsd change`): este Repo es el Dueño de un contrato con identificador y va a cambiarlo; ver
  «Cambio de contrato». No es la Petición `contrato`, con la que se pide un cambio al Dueño.

Se crea **sin preguntar a la persona**: es parte del trabajo. Lo que decide la persona es la Aceptación en el Destino.

## Cómo

1. Si falta el alta del Destino o de este Repo, la orden falla con `unknown_repo` y dice qué `gvsd repo add` la da;
   córrela y repite.
2. Petición:
   `gvsd send <destino> --type <tipo> --title "<qué>" --body-file - --json`, con el cuerpo por la entrada estándar.
   - `--type`: `contrato`, `version`, `integracion`, `activo`, `consulta`, `alta` u `otro`.
   - `consulta` («¿cómo funciona X?» en otro repo): una sola pregunta, sin archivos ni `--pieces-file` ni `--wait`; la
     acotan `--path <ruta>` (repetible, desde la raíz del Destino) y `--commit <sha>`, y `--deadline AAAA-MM-DD` es el
     plazo, opcionales. El Destino la contesta con texto (`gvsd deliver --answer`), que llega en `delivery.answer` de
     `gvsd show <id>`.
   - El cuerpo dice qué se necesita, por qué, cómo se reconocerá la Entrega (commit, versión o archivo) y rutas
     concretas. El agente del Destino no conoce este repo.
   - Si depende de una versión de otro Repo: `--wait <repo>@<versión>` (Espera de versión).
   - `activo` con varios archivos concretos (iconos, imágenes, audios): añade `--pieces-file <ruta>` con un array JSON
     de Piezas, una por archivo pedido; así la Entrega se comprueba pieza a pieza. Para un solo archivo no hace falta.
     ```json
     [{"key": "73", "description": "icono de la espada, trazo limpio a 32 px", "format": "svg"}]
     ```
     Obligatorios: `key` (minúsculas, cifras, `.`, `_`, `-`; hasta 64; sin repetir) y `description`. Opcionales:
     `format`, `width`, `height` y `path` (solo informativa: dónde acabará en este repo). De 1 a 1000 Piezas; un JSON
     mal formado o una clave repetida da `usage`, sin escribir nada.
3. Aviso: `gvsd notify <destino> --title "<qué>" --body-file - --json`.
4. Si la Petición se necesita para una fecha, dale Plazo: `gvsd send … --deadline AAAA-MM-DD` (cualquier tipo), o
   `gvsd deadline <id> <fecha>` si la fecha llega o cambia después (solo el Origen).
5. Apunta el id corto que devuelve (`P-…`, `A-…`) en la bitácora, junto a la tarea que lo necesita.

## Después

- Las respuestas llegan al Buzón de este Repo (`gvsd inbox`): Acuse, Aceptación o Rechazo, mensajes del Hilo y la
  Entrega. Para contestar en el Hilo: `gvsd reply <id> "<texto>"`.
- Con la Entrega hecha, **compruébala** (el commit en el remoto, la versión publicada, el archivo) y cierra con
  `gvsd close <id>`. Si ya no hace falta: `gvsd withdraw <id> --reason "<por qué>"`.
- Si la Entrega trae archivos, tráelos desde un checkout de este repo:
  `gvsd fetch <id> --into <carpeta>` (dentro del checkout) los escribe ya comprobados (tamaño y `sha256`).
  `--piece <clave>` (repetible) trae solo esas Piezas; `--force` reemplaza los archivos que ya están y difieren.
  Todo o nada: si algo falla, no se escribe nada. No cierra la Petición ni escribe eventos.
- Con Candidatas (varios archivos para una misma Pieza), **elegir cuál vale es decisión de la persona**: preséntaselas.
- Revisa lo traído. Si vale, `gvsd close <id>`. Si la Entrega no vale: `gvsd return <id> --reason "<por qué>"`,
  nombrando la Pieza que falla (`73: el trazo no se lee a 32 px`). La Petición vuelve a `accepted` y el Destino entrega
  de nuevo; no uses `gvsd reply` para eso.
- Ambos repos necesitan `gvsd` 0.5 o posterior: uno anterior toma los eventos nuevos por inválidos.
- `gvsd show <id> --json` da el estado, el Hilo y los eventos de un mensaje.

## Propuesta al flujo

El agente la crea desde su retro con lo que el flujo debería cambiar, sin preguntar a la persona. No lleva Entrega.

- `gvsd propose <destino> --title "<qué>" --body-file - [--repos a,b] [--commit <sha>] --json`: `<destino>` es el
  repo del flujo; `--repos` los repos que afecta y `--commit` uno que lo muestra. El cuerpo dice qué cambiar y por qué.
- Ciclo: abierta, y la persona del flujo la acepta, rechaza o aplaza; aceptada pasa a aplicada cuando el flujo la
  aplica en una versión. `gvsd` solo transporta: el flujo decide.
- Seguirla: `gvsd show <id>`, `gvsd reply <id> "<texto>"` en el Hilo, `gvsd withdraw <id> --reason "<por qué>"` si ya
  no hace falta. El Rechazo o el aplazamiento traen su motivo en el Hilo. Apunta el id corto en la bitácora.

## Consumos

Para que el Dueño de un contrato te avise de sus cambios, este Repo declara qué contratos consume.

- `gvsd consumes scan` (en el checkout; solo lee): enseña los identificadores de otros Repos que encuentra, con sus
  rutas, los que faltan por declarar y los declarados que ya no encuentra. Córrelo al empezar a usar un contrato de
  otro Repo y al dejar de usarlo.
- `gvsd consumes add <contrato>... [--where <ruta o nota>]` declara (varios a la vez; `where` dice dónde se lee, y es
  lo que leerá quien prepare una Conformidad). `gvsd consumes remove <contrato>...` lo quita.
  `gvsd consumes list [--contract <id>]` da lo que declara cada Repo.
- Declarar lo que `scan` propone es parte del trabajo; no hace falta preguntar.

## Cambio de contrato (el Dueño)

1. Sube el borrador del esquema a una rama del remoto y, en un checkout de este repo:
   `gvsd change <contrato> --title "<qué>" --commit <sha> --schema <ruta> --body-file - --json`.
   `--to <contrato/N>` si rompe con versión nueva; `--breaking` si rompe sin ella (solo en una `/0`); sin ninguno es
   compatible. `--also <repo>` (repetible) suma un Consumidor sin declarar. Va a todos los que declaran el contrato;
   sin ninguno, `no_consumers`.
2. Las respuestas llegan al Buzón. Una Objeción se contesta con `gvsd reply <id> --objection <repo> "<texto>"`; si el
   Consumidor vuelve a objetar, otra vez.
3. `gvsd publish <id> --commit <sha>` o `--version <v>` (sin `v`). Con respuestas que faltan, `missing_response` lista
   quién; seguir sin ellas es `--without <repo>` por cada una, **tras decirlo a la persona**. Con una Objeción sin
   contestar, `objection_open`. Con una contestada y mantenida, `--despite-objections --reason "<por qué>" --person`,
   **solo con decisión de la persona**.
4. Se cierra solo cuando se adapta el último. Antes: `gvsd close <id> --person --reason "<por qué>"` (decide la
   persona); `gvsd withdraw <id> --reason "<por qué>"` si ya no se hace.

## Errores

Con `--json`, el error es `{"error": {"code", "message"}}`. `not_allowed` trae `error.reason`: la transición no vale
desde el estado actual; no se reintenta igual (`return` solo vale con la Petición entregada). `network` o sin acceso
al Repo de datos: dilo a la persona y sigue con el resto del trabajo; la Petición queda pendiente en la bitácora.

Los de `fetch`:
- `not_available`: aún no hay Entrega con archivos, o no se llega al commit en el repo del Destino (no está en el
  remoto o falta acceso); si es que no está, pídele por el Hilo que lo suba.
- `exists`: hay archivos distintos en su sitio; mira qué son y usa `--force` solo si se pueden reemplazar.
- `checksum`: la Entrega está mal; `gvsd return`.
- `unsafe_path`: el mensaje dice la ruta. Si es un enlace de tu carpeta, usa otro `--into`; si es una ruta de la
  Entrega, `gvsd return`.
- `not_in_repo`: córrelo en un checkout de este repo.

Los de `change` y `publish`: `not_owner` (el mensaje dice quién es el Dueño), `not_pushed` (sube el commit),
`wrong_schema` (el `$id` del archivo no es el contrato nuevo).
