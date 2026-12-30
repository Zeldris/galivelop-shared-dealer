# H2: repo de datos y sincronización

Especificación de H2 de la v0.1 ([`ddd.md`](ddd.md) §6): la capa que lee y escribe el **Repo de datos** y lo
sincroniza con su remoto, más `gvsd init`. Usa los términos de [`GLOSSARY.md`](../../GLOSSARY.md). Las decisiones
salen de Q-19 a Q-26 de [`docs/questions.md`](../questions.md) y del
[ADR 0004](../adr/0004-escritura-solo-en-el-remoto.md); las marcadas **(por defecto)** las tomó el agente y son
revisables hasta publicar la v0.1.

**Cierra cuando:** dos escrituras simultáneas en el mismo Repo de datos, desde dos clones, acaban las dos en el
remoto sin conflicto, en un test con remoto local (un repo `--bare` en una carpeta temporal).

## Stack y límites

- Python ≥3.10, solo la biblioteca estándar; llama al binario `git` con `subprocess` (y a `gh` solo en
  `init --create`).
- Esta capa es **la única que toca git y el disco**. El núcleo (`gvsd/core.py`) sigue puro: recibe los eventos que
  esta capa leyó.
- No decide transiciones: recibe de quien escribe (la CLI de H3) una operación que valida y produce los archivos.
- Las versiones publicadas por las etiquetas de otros Repos (para las Esperas de versión) se leen en H3, no aquí.

## Dónde vive (Q-25)

- **`GVSD_HOME`**: variable de entorno; sin ella, `~/.local/share/gvsd` en Linux y macOS, `%LOCALAPPDATA%\gvsd` en
  Windows. Dentro:
  - `config.json`: `{"data": "<remoto>"}`, lo escribe `init`. Un remoto con credenciales (`usuario:contraseña@` en
    cualquier URL, o cualquier `usuario@` en una URL http/https: un token) sacado del `origin` (paso 4) **no se
    escribe** (Q-27): se vuelve a derivar del `origin` en cada orden y no queda en disco fuera de la configuración de
    git. Uno dado a mano (`--data`, `GVSD_DATA`) se guarda tal cual, salvo un `owner/nombre` corto cuyas credenciales
    vienen del `origin` al completarlo: cuenta como sacado del `origin` (la resolución da fuente `origin`) y no se
    guarda.
  - `clones/<nombre>-<hash>/`: el clon del Repo de datos, una **caché de gvsd**: se resetea al remoto en cada
    sincronización y nadie lo edita a mano. `<nombre>` es el último componente del remoto sin `.git` y `<hash>` los 8
    primeros hexadecimales del sha256 del remoto, para que dos Repos de datos no compartan clon. **(por defecto)**
  - `clones/<nombre>-<hash>.lock`: el candado del clon (§Concurrencia en la misma máquina).
- **Qué Repo de datos**, en este orden:
  1. `--data <remoto>`;
  2. la variable `GVSD_DATA`;
  3. `data` del `config.json`;
  4. el `origin` del Repo donde se ejecuta (`git remote get-url origin`) con su último componente cambiado por
     `gvsd-data` (o `gvsd-data.git` si acababa en `.git`): `git@github.com:zeldris/grun.git` →
     `git@github.com:zeldris/gvsd-data.git`. Así conserva protocolo, host y proxy, y la nube funciona sin configurar.
     En una URL o scp con owner, el owner pasa a minúsculas (`.../Zeldris/grun` → `.../zeldris/gvsd-data`), en
     cualquier host, igual que al completar `owner/nombre`: los dos caminos dan el mismo remoto, clon y candado.
- `<remoto>` es una URL o ruta que `git` entienda y se usa tal cual. `owner/nombre` a secas se pasa a minúsculas
  (Q-28) y se completa poniéndolo en lugar de los dos últimos componentes de la ruta del `origin` del Repo actual,
  conservando protocolo, host, lo que haya antes (un proxy `http://proxy/git/z/grun` da `http://proxy/git/` +
  `owner/nombre`) y `.git` si el `origin` lo llevaba, como la derivación del paso 4 (Q-29). Si la ruta del `origin`
  tiene menos de dos componentes, solo su protocolo y host; sin `origin` (o con uno local o `file://`),
  `https://github.com/`. **(por defecto)** Como el `<hash>` del clon se calcula sobre el remoto completado, dos
  grafías de `owner/nombre` comparten clon; una URL completa no se toca, porque git y el servidor pueden distinguir
  mayúsculas en su ruta.
- Sin ninguno de los cuatro: error `no_data_repo`.

## El Repo de datos

```text
gvsd-data/
  gvsd-data.json                               gvsd.data/1: marca de Repo de datos
  README.md                                    qué es y que no se edita a mano
  repos/<owner>__<nombre>.json                 gvsd.repo/1
  consumes/<owner>__<nombre>.json              gvsd.consumes/1 (v0.6): los contratos que consume ese Repo
  gvsd-settings.json                           gvsd.settings/1 (v0.8): ajustes; puede no estar
  messages/<id del mensaje>/<id del evento>-<event>.json   gvsd.event/1
```

- **Nombre de evento (Q-21):** `<id del evento>-<event>.json`, con los dos ULID del evento; nunca el instante, que
  lleva `:` (Windows no lo admite) y repetiría nombre con dos eventos del mismo milisegundo. Ejemplo:
  `messages/01JE.../01JF...-accept.json`. Ningún nombre del Repo de datos lleva `: * ? " < > |` ni `\`.
- **Marca (por defecto):** `gvsd-data.json` cumple un esquema nuevo, `gvsd.data/1`: `kind` y `created` (instante).
  La versión del `kind` es la versión del formato del Repo de datos. gvsd se niega a leer o escribir un repo sin la
  marca (`not_a_data_repo`), salvo `init` en un repo vacío, que la crea.
- **Rama (por defecto):** la rama por defecto del remoto (`git ls-remote --symref <remoto> HEAD`); en un remoto vacío,
  `main`.

- **Ajustes (v0.8, RET-1):** `gvsd-settings.json` cumple `gvsd.settings/1`: `kind` y `idle_days` (1 a 365), los días sin
  moverse para el Retraso. `init` no lo crea. Sin el archivo, 7. Si no se entiende, 7 y un problema en `check`; lo demás
  se lee igual. No va en la marca: su esquema es cerrado y un `gvsd` anterior rechazaría el Repo de datos entero. Ese
  `gvsd` anterior lee y escribe como siempre; solo señala el archivo en `check` (`unknown_file`).

## Leer (Q-22)

`DataRepo.read(refresh=True) -> Snapshot`:

1. Toma el candado.
2. Con `refresh`, `git fetch` (con tiempo límite **(por defecto)** de 20 s) y reset del clon al remoto. Si falla, sigue
   con lo local y marca `stale`.
3. Lee `repos/*.json`, `consumes/*.json` y `messages/*/*.json` en orden de ruta.

`Snapshot`:

| Campo | Qué |
|---|---|
| `events` | los eventos (diccionarios) cuyo archivo es JSON y cuyo nombre casa con su contenido (`message` = carpeta, `id` y `event` = nombre); los valida el núcleo |
| `repos` | `owner/nombre` → documento `gvsd.repo/1` válido |
| `consumes` | `owner/nombre` → documento `gvsd.consumes/1` válido, sin identificadores repetidos y con instantes reales (vacío en un Repo de datos de antes de la v0.6) |
| `problems` | `(ruta, motivo)` de lo que no entra: `bad_json`, `misplaced` (nombre o carpeta que no casa), `invalid` (Repo o Consumo que no cumple su esquema, o con un identificador repetido), `unknown_file` |
| `idle_days`, `idle_default` | los días de `gvsd-settings.json`; 7 y `True` sin el archivo o si no se entiende |
| `synced` | instante de la última sincronización con éxito (guardado en `.git/gvsd-synced` del clon), o `None` |
| `stale` | `True` si esta lectura pidió refresco y no lo consiguió |
| `head` | commit leído |

- `--no-refresh` (en H3) llama con `refresh=False`: lee lo local sin red y sin marcar `stale`.

## Escribir (Q-19, Q-20; ADR 0004)

`DataRepo.write(op, attempts=5) -> WriteResult`, con `op(snapshot) -> Write`:

- `Write`: `files` (ruta relativa → documento) y `message` (mensaje del commit). `op` lanza `Refused(code, mensaje)`
  si la operación no vale sobre ese estado (transición no válida, nombre corto repetido…): no se escribe nada y el
  error llega a quien llamó.
- Cada **intento**, con el candado tomado:
  1. `git fetch` y reset del clon al remoto (sin fetch posible: error `network`, nada escrito);
  2. lee el `Snapshot` y llama a `op`;
  3. comprueba lo que devuelve (abajo); escribe los archivos; `git add` de esas rutas; `git commit`;
  4. `git push --porcelain origin HEAD:<rama>`.
- Push **rechazado por no ser fast-forward** (el remoto avanzó): espera y repite el intento entero desde el paso 1, con
  `op` otra vez sobre el estado nuevo. Esperas **(por defecto)**: 0,2 · 2ⁿ s con hasta un 50 % aleatorio añadido.
- Push que falla por otra causa (red, credenciales): reset al remoto y error `network`.
- Agotados los intentos: reset al remoto y error `push_rejected`.
- **Éxito solo con el push confirmado:** tras cualquier error, el clon queda igual que el remoto y no hay commits
  locales sin subir. No hay cola local.
- `WriteResult`: `commit`, `paths`, `attempts`.

**Lo que `op` puede escribir** (si no, error `bad_write` y nada escrito):

- `messages/<m>/<e>-<event>.json`: solo **crear**; el documento cumple `gvsd.event/1` y casa con su ruta. Un evento ya
  existente nunca se reescribe.
- `repos/<owner>__<nombre>.json`: crear o reemplazar; cumple `gvsd.repo/1` y su `repo` casa con el nombre. `repo_path` pasa
  `owner/nombre` a minúsculas (Q-28, `h1-nucleo.md` §Repo): dos grafías del mismo Repo dan el mismo archivo, y un
  documento con mayúsculas no cumple el esquema.
- `consumes/<owner>__<nombre>.json` (v0.6, CTR-1): crear o reemplazar; cumple `gvsd.consumes/1`, sin identificador
  repetido, y su `repo` casa con el nombre (el mismo que el de `repos/`). Un `consumes/` que no se entiende solo se
  informa en `check`: no cierra los permisos (eso es `members/`) ni impide leer lo demás, y no se reescribe.
- `gvsd-settings.json`: crear o reemplazar; cumple `gvsd.settings/1`.
- `gvsd-data.json` y `README.md`: solo `init`.
- Una ruta que la lectura no entendió (en `Snapshot.problems`: un Miembro, un Repo o un `consumes/` ilegible) no se reescribe
  (`bad_write`): se arregla o se borra a mano. Salvo `gvsd-settings.json`, que no
  guarda historial: se rehace entero.
- Un `Write` sin archivos es un error de quien llama (`bad_write`).

**Commits (por defecto):** el autor es la identidad de git configurada; si no hay, `gvsd <gvsd@invalid>`. Se pasan
`-c commit.gpgsign=false` y `-c core.hooksPath=<GVSD_HOME>/no-hooks` (carpeta vacía): el clon es una caché, ningún
gancho ni firma interactiva lo para. Todo git corre con `GIT_TERMINAL_PROMPT=0`, para que nunca espere credenciales.

## Concurrencia en la misma máquina

Dos sesiones en la misma máquina comparten clon. **(por defecto)** Cada lectura, escritura e `init` toma un candado
exclusivo del clon (`fcntl.flock` en POSIX, `msvcrt.locking` en Windows) sobre `clones/<nombre>-<hash>.lock`, con
espera de hasta 30 s; si no llega, error `locked`. Entre máquinas, el push serializa.

## Privacidad (Q-23)

- Solo para remotos de `github.com` (`https://github.com/…`, `git@github.com:…`, `ssh://git@github.com/…`); los demás
  (rutas locales, proxies) no se comprueban.
- Consulta `GET https://api.github.com/repos/<owner>/<nombre>` (gvsd no pone token; `User-Agent: gvsd`), con tiempo
  límite de 10 s. Un proxy puede añadir credenciales (el de las sesiones en la nube lo hace), así que un `200` no basta:
  - `200`: se lee `private` del JSON: `false`, **público** → error `public_repo`, gvsd no lo usa; `true`, privado →
    sigue; sin ese campo, desconocido;
  - `404`: privado (o inexistente: el clon lo distingue) → sigue;
  - otra respuesta o sin red: **desconocido**.
- `init` falla con `privacy_unknown` si es desconocido. Un clon nuevo hecho sin `init` (la primera orden en un
  contenedor) avisa y sigue si es desconocido, y falla si es público.
- **El push va solo adonde se comprobó** (LEV-1). Antes de cada push, cada URL de push de `origin`
  (`git remote get-url --push --all`) tiene que ser el mismo repositorio (`privacy.same_repo`: mismo host, puerto y
  ruta, sea cual sea el protocolo; en ssh, también el mismo usuario, y solo `git` o ninguno casa con https) que el
  remoto con sus alias `insteadOf` aplicados en el clon, no la URL de fetch de `origin`. Un `url.<x>.pushInsteadOf`,
  un `remote.origin.pushurl` o un `remote.origin.url` de otra configuración de git (global, del sistema,
  `GIT_CONFIG_*`) que lleve a otro sitio da `privacy_unknown` y nada sale. El clon apunta (`gvsd.checkedTarget`)
  adónde llevaba el remoto al comprobar su privacidad; si un `insteadOf` posterior lo lleva a otro repositorio, da
  `privacy_unknown`, nada sale y no se apunta, sea cual sea el host y aunque sea privado: se deshace el alias o se
  cambia el Repo de datos con `gvsd init --data`. Un clon de antes de esa clave apunta su destino sin consultar si es
  el remoto configurado, y si no, lo comprueba estricto (`public_repo` o `privacy_unknown`).
- En los tests, la consulta se inyecta: ningún test sale a la red.

## `gvsd init` (Q-24)

`python3 -m gvsd init [--data <remoto>] [--create] [--json]` (en H2 solo existe este subcomando; ponerlo en el PATH
es de H6):

1. Resuelve el remoto (§Dónde vive).
2. Si el remoto no responde a `git ls-remote`: con `--create` y un remoto de `github.com`, lo crea con
   `gh repo create <owner>/<nombre> --private`; sin `--create`, o sin `gh`, falla con `no_remote` y dice cómo
   crearlo. Nunca se crea un repo en GitHub sin `--create`.
3. Comprueba la privacidad (falla si es público o desconocido).
4. Clona en `GVSD_HOME` o, si ya hay clon, lo sincroniza.
5. Sin marca: si el repo está vacío (sin commits, o sin más archivos que un `README.md` o `.gitignore`, como deja
   `gh repo create`), escribe `gvsd-data.json` y `README.md` con el mecanismo de escritura; con otros archivos, falla
   con `not_a_data_repo`.
6. Guarda el remoto en `config.json`, salvo uno con credenciales sacado del `origin` (§Dónde vive, Q-27).

Salida con `--json` **(por defecto)**: `{"data", "clone", "branch", "created" (si creó la marca), "private" (true,
o null si no se comprobó), "stored" (si se guardó en `config.json`)}`; sin `--json`, una línea más avisa cuando no
se guardó. Errores con `--json`: `{"error": {"code", "message"}}` y salida 1; sin `--json`, el
mensaje en stderr. H3 fija el resto de convenciones de la CLI.

## Errores

`GvsdError(code, message)`, con `code` de esta lista: `no_data_repo`, `no_remote`, `not_a_data_repo`, `public_repo`,
`privacy_unknown`, `network`, `push_rejected`, `locked`, `bad_write`, `git` (cualquier otro fallo de git, con su
stderr) y, solo de la CLI, `usage` (argumentos mal dados) e `internal` (fallo no previsto). `Refused` es la subclase
que lanza `op`, con su propio `code`.

## Módulos (por defecto)

| Módulo | Qué |
|---|---|
| `gvsd/errors.py` | `GvsdError`, `Refused` |
| `gvsd/git.py` | ejecutar git con el entorno fijo y tiempo límite; `GitError` con stderr |
| `gvsd/lock.py` | candado de archivo multiplataforma con espera |
| `gvsd/home.py` | `GVSD_HOME`, `config.json`, resolver el remoto, carpeta del clon |
| `gvsd/privacy.py` | comprobar la privacidad (consulta inyectable) |
| `gvsd/datarepo.py` | `DataRepo` (`open`, `read`, `write`), `Snapshot`, `Write`, `WriteResult`, rutas de evento y de Repo |
| `gvsd/cli.py`, `gvsd/__main__.py` | `init` |
| `gvsd/schemas/gvsd.data.1.schema.json` | la marca |

## Tests

Con `git` real, remoto `--bare` en una carpeta temporal y `GVSD_HOME` temporal por clon; sin red.

- **Cierre de H2:** dos `DataRepo` sobre el mismo remoto (dos `GVSD_HOME`) escriben a la vez desde dos hilos o
  procesos, varias escrituras cada uno: todas acaban en el remoto, sin commits perdidos ni conflictos.
- **Reintento determinista:** una `op` que, en su primera llamada, hace que el otro clon escriba primero: el primer
  push se rechaza, `op` se llama dos veces y `attempts == 2`.
- **Revalidación:** dos altas con el mismo nombre corto a la vez: una entra y la otra acaba en `Refused`.
- **Sin red:** con el remoto movido, `read` devuelve `stale` y el `synced` anterior; `write` falla con `network` y el
  clon queda sin commits locales.
- **Intentos agotados** (`push_rejected`) con un remoto que siempre avanza (inyectado).
- **Reglas de escritura:** reescribir un evento, un documento inválido, una ruta que no casa o fuera de lo permitido →
  `bad_write`, nada escrito.
- **Lectura:** JSON roto, evento mal colocado, archivo desconocido y Repo inválido acaban en `problems`.
- **Marca:** repo sin marca → `not_a_data_repo`; `init` en un repo vacío la crea; en uno con otros archivos, falla.
- **Candado:** dos procesos sobre el mismo `GVSD_HOME` se turnan; el que espera de más da `locked`.
- **Privacidad:** consulta inyectada `200` con `private: false` → `public_repo`, con `private: true` → privado; desconocida → `init` falla y el clon nuevo avisa; remoto
  local, sin consulta.
- **Resolución del remoto:** el orden de los cuatro orígenes y la derivación desde `origin` (ssh, https, con `.git`).
- **Nombres:** ningún archivo escrito lleva caracteres que Windows no admite.

## Lo que no se prueba aquí

- **Nube (Q-26):** que una sesión en la nube clone el Repo de datos privado y escriba en él. Lo comprueba la persona
  al cerrar H2 con `python3 -m gvsd init` en una sesión en la nube de este repo; si no tiene credenciales para un
  segundo repo privado, se replantea el [ADR 0001](../adr/0001-almacen-en-repo-git-de-datos.md) antes de H3.
- **Windows:** el candado con `msvcrt` y los nombres de archivo; lo comprueba la persona en H6, con el instalador.
- **`gh repo create`** real: lo comprueba la persona al crear su Repo de datos con `init --create`.
