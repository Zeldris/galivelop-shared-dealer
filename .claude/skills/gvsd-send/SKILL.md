---
name: gvsd-send
description: Cuándo y cómo crear una Petición o un Aviso para otro Repo con gvsd (send, notify), apuntarlo en la bitácora y cerrarlo tras comprobar la Entrega. Úsala cuando el trabajo necesita algo de otro repo, o cuando otro repo tiene que saber algo de este; en lugar de escribir peticion-*.md, pedido-*.md o aviso-*.md, o de preguntar si se abre un issue.
---
<!-- gvsd-skill: version=0.5.0 -->

# gvsd-send

Los repos se piden cosas con la CLI `gvsd`; los mensajes viven en el Repo de datos, nunca en el repo Destino.

## Qué crear

- **Petición** (`gvsd send`): otro Repo tiene que **hacer y entregar** algo (un cambio de contrato, publicar una
  versión, integrar un protocolo, un activo, un alta en un catálogo). Se cierra cuando llega su Entrega.
- **Aviso** (`gvsd notify`): otro Repo tiene que **saber** algo; basta con su Acuse.
- **Anuncio** (`gvsd announce <versión>`): este Repo publicó una versión; lo leen sus suscritos.

Se crea **sin preguntar a la persona**: es parte del trabajo. Lo que decide la persona es la Aceptación en el Destino.

## Cómo

1. Si falta el alta del Destino o de este Repo, la orden falla con `unknown_repo` y dice qué `gvsd repo add` la da;
   córrela y repite.
2. Petición:
   `gvsd send <destino> --type <tipo> --title "<qué>" --body-file - --json`, con el cuerpo por la entrada estándar.
   - `--type`: `contrato`, `version`, `integracion`, `activo`, `alta` u `otro`.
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
4. Apunta el id corto que devuelve (`P-…`, `A-…`) en la bitácora, junto a la tarea que lo necesita.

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
