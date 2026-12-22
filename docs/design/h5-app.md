# H5: la app de escritorio

Especificación de H5 de la v0.1 ([`ddd.md`](ddd.md) §4 «App de escritorio» y §6): la app Rust sobre Freya
([ADR 0003](../adr/0003-app-en-freya-sin-tauri.md)) que pinta lo que devuelve `gvsd --json` y lanza sus
subcomandos. Usa los términos de [`GLOSSARY.md`](../../GLOSSARY.md). Las decisiones marcadas **(por defecto)** las
tomó el agente al empezar H5 y son revisables hasta publicar la v0.1; las de la persona, en Q-40 en adelante de
[`docs/questions.md`](../questions.md).

**Cierra cuando:** la persona la usa en la Deck con el Repo de datos real: ve el Buzón de un Repo, la lista con
filtros y el detalle, y da una Aceptación o un Rechazo que acaba en el remoto.

## Stack y límites (reglas del ADE, ADR 0006 de galivelop-ade)

- Rust fijado en `rust-toolchain.toml` (la misma versión que el ADE, `1.100.1`, con `rustfmt` y `clippy`); edition
  2024; `Cargo.lock` subido y toda orden con `--locked`.
- `freya = "=0.5.4"` (feature `engine`) y `freya-testing = "=0.5.4"`; nada en alfa. Subir de Freya es una tarea
  aparte. Sin `Size::flex` (falla en 0.5.4): los tamaños salen de un módulo de layout desde el tamaño de la ventana.
- **Sin lógica de dominio.** La app no lee el Repo de datos ni calcula estados: solo `gvsd … --json`. Lo que una
  acción puede hacer lo decide la CLI (`not_allowed` con su motivo, que la app enseña tal cual).
- Sin tokio: `std::process::Command` en un hilo y `blocking::unblock` desde la UI, como el ADE. Una llamada a `gvsd`
  puede tardar segundos (refresco con red): la vista enseña «cargando» y nunca bloquea.

## Estructura (por defecto)

```text
app/
  Cargo.toml            workspace (resolver 3), members = ["crates/*"]
  Cargo.lock
  rust-toolchain.toml
  crates/gvsd-client/   sin UI: tipos de los contratos (serde), lanzar gvsd, errores
  crates/gvsd-app/      Freya: vistas, modelo, textos
tools/cargo.sh          como el del ADE: cargo del host o, si no hay, dentro de la box
```

- La app vive en `app/` para no mezclar `Cargo.toml` con el paquete Python de la raíz; `ciRustDirs: ["app"]`.
- `gvsd-client` es la costura: si Freya se cambia, solo se rehace `gvsd-app`.

## Llamar a `gvsd` (por defecto)

- Binario: la variable `GVSD_BIN` o, sin ella, `gvsd` del PATH. Sin él, la app lo dice en una pantalla con cómo
  instalarlo (el primer arranque que lo resuelve es H6).
- Siempre con `--json` y `--via gvsd-app` (`GVSD_VIA` no se usa), y `--repo <owner/nombre>` cuando la orden actúa
  sobre un Repo (la app no corre dentro de uno, h3 §El Repo que actúa); `repo list`, `list` y `show` no lo llevan.
- Primero las opciones (las de valor libre como `--reason=<texto>`, en una sola palabra), luego `--` y los
  posicionales (`id`, el texto de `reply`): un texto que empieza por `-` (`--help`, `--text-file=…`) llega como texto
  y no como opción.
- La carpeta de trabajo de `gvsd` es la temporal del sistema, no la de donde se abrió la app: así el `origin` de esa
  carpeta no cambia el Repo de datos derivado ni las Esperas.
- Salida 0: el documento del esquema; salida 1: `{"error": {"code", "message", "reason"?}}`. Cualquier otra cosa
  (JSON roto, otro código, el proceso que no arranca) es un error de la app con la cola de stderr.
- Tope de 90 s por llamada; pasado, `SIGINT` al grupo de procesos de `gvsd` (su `KeyboardInterrupt` mata los git que
  lanzó en sesión propia, fuera del alcance de una señal al grupo), hasta 7 s de margen (`_REAP_SECONDS` de
  `gvsd/git.py` son 5) y luego `SIGKILL` al grupo; se enseña `timeout`.

## Contratos

| Vista | Orden | Esquema |
|---|---|---|
| Repos | `repo list --json` | `gvsd.repos/1` |
| Buzón | `inbox --json --all`; `inbox --json --repo R` si el Repo no viene o `gvsd` no conoce `--all` | `gvsd.inboxes/1`; `gvsd.inbox/1` |
| Mensajes | `list --json [--channel …] [--status …] [--from …] [--to …] [--all]` | `gvsd.list/1` |
| Detalle | `show <id> --json` | `gvsd.message/1` |
| Acciones | `ack`, `accept --person`, `reject --person [--reason]`, `close`, `withdraw`, `reply` | respuesta de escritura (h3 §Salida y errores) |

- **Fixtures compartidas (por defecto):** un test de Python genera documentos reales con la CLI sobre un remoto local
  y los guarda en `app/crates/gvsd-client/tests/fixtures/*.json`, validados contra los esquemas; los tests de Rust los
  deserializan. Un test de Python falla si las fixtures no coinciden con lo que da la CLI: un cambio de contrato
  rompe primero en Python.
- **Piezas, archivos y Devoluciones (v0.5):** `gvsd.message/1` puede llevar `pieces`, `files` (los de la Entrega
  vigente) y `returns`, y los eventos el nombre `return`. El cliente los lee como listas con valor por defecto vacío:
  un documento de la 0.4, sin ellos, se lee igual. `size`, `width` y `height` son enteros del esquema, que acepta
  `1.0`: se leen también así y se rechazan `1.5`, los negativos y el texto. La fixture `show-files.json` sale de la CLI
  real (`send --pieces-file`, `deliver --commit --piece/--candidate`, `return`).
- `stale: true` se enseña como «sin actualizar» en la cabecera de la vista, sin bloquear nada.

## Vistas

- **Repos:** los de `repo list`; elegir uno fija el Repo que actúa para Buzón y acciones. El último elegido se
  recuerda en el archivo de configuración de la app (`dirs::config_dir()/gvsd-app/state.json`).
- **Buzón** del Repo elegido: un item por línea (corto, Canal, Origen, título, estado, acción pendiente).
- **Mensajes:** `list` con filtros por Canal, estado y Repo, y «ver también los cerrados» (`--all`).
- **Detalle:** cabecera, cuerpo, Piezas, Entrega, Devoluciones, Espera, Hilo y eventos (aplicados e ignorados con su
  motivo). Una sección sin nada que enseñar no aparece: un mensaje sin los campos de la 0.5 se ve como antes. Solo
  lectura (devolver, traer o elegir archivos no se hace desde la app).
  - *Piezas:* clave y descripción; debajo, en pequeño, formato, medidas (`ancho × alto px`; con una sola, «ancho» o
    «alto») y ruta, lo que tenga.
  - *Entrega:* la línea de la vigente y «N archivos»; cada archivo con su ruta y, debajo, tamaño en KB/MB/GB, su Pieza
    y «Candidata». Las rutas largas se parten en líneas; con muchos archivos el Detalle se desplaza.
  - *Devoluciones:* quién y cuándo, como una respuesta del Hilo, y su motivo. El evento `return` sale en la lista de
    eventos como los demás (sin el motivo, que no va en el evento).
  - *Canal `change` (Cambio de contrato, v0.6):* «Contrato» con los dos identificadores y si rompe
    (`grun.lock/1 → grun.lock/2 · rompe`), el commit y el esquema del borrador, la publicación (commit o versión, quién no
    había respondido y quién objetó al publicar, su motivo) y el cierre a mano, solo los que haya. «Consumidores»: uno por
    bloque con su Repo y su respuesta (`pending`, `seen`, `agreed`, `objected`) con icono y color (○ y ◐ `--tinta-2`, ✓ `--ok-texto`,
    ✗ `--peligro`; un valor desconocido sale tal cual con ·), debajo su motivo, si el Dueño contestó su Objeción y cómo
    adaptó (commit, versión o «dejó de usarlo»). Vale con uno y con veinte Consumidores, en los dos temas y a 960 px; el
    texto largo se parte en líneas. Crear, publicar, declarar la adaptación y cerrar un cambio se hacen con la CLI.
- **Acciones de la persona**, en el detalle, solo las que tienen sentido por estado y papel (Destino: Acuse,
  Aceptación, Rechazo con motivo; Origen: cierre, retirada; los dos: respuesta). La CLI tiene la última palabra.
  En un Cambio de contrato que rompe y sigue abierto, el Consumidor ve (por su respuesta en `consumers`, o por la acción
  pendiente del Buzón): **Dar Acuse** mientras está `pending`; **Conforme** y **Objetar** tras el Acuse (`seen`); solo
  **Objetar** si ya está conforme; solo **Conforme** si ya objetó (hasta publicar, una respuesta se puede cambiar).
  **Objetar** exige motivo: el campo «Motivo (obligatorio para Objetar)» vacío no llama a la CLI y lo dice; **Conforme**
  siempre va sin motivo, aunque el campo tenga texto escrito (`agree <id>` sin `--reason`).
- Recargar a mano y tras cada acción; sin sondeo en segundo plano en la v0.1.

## Compilar y comprobar

Cómo compilar y probar: [`docs/build.md`](../build.md).

- En la Deck, en la box `gvade-build` del ADE (Q-40): mismas dependencias de sistema. Los binarios de la box no
  arrancan en SteamOS (glibc): los del host salen del CI.
- Check del proyecto, además del de Python: `bash tools/cargo.sh fmt --all --check`,
  `bash tools/cargo.sh clippy --workspace --all-targets --locked -- -D warnings`,
  `bash tools/cargo.sh test --workspace --locked` (desde `app/`). `ciInstall` con los paquetes apt del ADE.
- **Lo que no se prueba aquí:** el uso real en la Deck con el Repo de datos real (lo hace la persona, es el cierre de
  H5); Windows (H6).

## Tests

- `gvsd-client`: deserializar cada fixture; lanzar un `gvsd` falso (un script de prueba) para salida 0, error con
  código y motivo, JSON roto, proceso que no existe y tope.
- `gvsd-app`: con `freya-testing`, cada vista pinta una fixture, enseña «sin actualizar» con `stale` y un error de
  la CLI con su código; una acción lanza la orden esperada (con un cliente falso detrás de un trait).

## Orden de trabajo

1. Esqueleto: `app/`, toolchain, `tools/cargo.sh`, check y CI con Rust en verde (una ventana vacía).
2. `gvsd-client`: tipos, fixtures generadas desde Python y lanzador con sus tests.
3. Vistas de lectura: Repos, Buzón, Mensajes, Detalle.
4. Acciones de la persona.
5. Binario del CI en la Deck con el Repo de datos real (cierre).
