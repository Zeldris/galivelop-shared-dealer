# DDD de Galivelop Share Dealer (GVSDealer)

Documento de diseño inicial (fase 1, F1). Las palabras en negrita con mayúscula son términos de
[`GLOSSARY.md`](../../GLOSSARY.md); las decisiones salen de las rondas Q-1 a Q-18 de
[`docs/questions.md`](../questions.md) y de los ADR de [`docs/adr/`](../adr/). El punto de partida está en el
[repaso de los repos](repaso-repos-2026-12-05.md).

## 1. Para qué existe

Hoy los repos de Galivelop se piden cosas con archivos sueltos (`peticion-*.md`, `pedido-*.md`, `aviso-*.md`), filas
«to ask» o algún issue, y la persona hace de mensajero copiándolos de una sesión a otra. Las peticiones se pierden
porque el Destino nunca da acuse, la petición vive solo en el Origen, el agente pregunta cada vez cómo enviarla y
nadie avisa cuando sale la versión que se esperaba.

GVSDealer es el sitio común donde un Repo deja un mensaje para otro, el Destino lo encuentra al empezar su sesión y
el estado se sigue hasta cerrarlo. Copia el único ciclo que funcionó (gdev → GVE: petición, respuesta, entrega).

**Producto:** GVSDealer, nombre completo Galivelop Share Dealer. **Orden:** `gvsd`. **Skills:** `gvsd-<acción>`.
**Namespace de esquemas:** `gvsd`. **Repo de código:** `galivelop-shared-dealer` (no cambia de nombre).
**Idiomas:** español e inglés; documentación primero en español (Q-18).

## 2. Modelo del dominio

### Repos

- Un **Repo** se identifica por su remoto `owner/nombre`; sus copias y worktrees son el mismo Repo (Q-6). La CLI lo
  deduce de `git remote get-url origin` en la carpeta donde se ejecuta.
- Se da de alta en el repo de datos (§3) con su nombre corto (`gimg`, `gve`, `grun`…), que es como lo citan los
  demás.
- Entran los `galivelop-*`, Portal-Galivelop, World-Maker-Fantasy e Instalador-WMF-Tarkor. Quedan fuera VeriNews_AI,
  Labs-Log-Detective, Zeldris y GVW-Presentation. El alta es abierta: GVSDealer sirve a cualquier persona con sus
  repos, no solo a Galivelop (Q-16).

### Canales

Cada mensaje pertenece a un **Canal**, y los canales no se mezclan (Q-2):

| Canal | De → a | Espera | En la v0.1 |
|---|---|---|---|
| **Petición** | un Origen → un Destino | una **Entrega** | sí |
| **Aviso** | un Origen → un Destino | un **Acuse** | sí |
| **Anuncio** | un Origen → sus suscritos | nada | sí, solo de versión |
| **Cambio de contrato** | un Dueño → sus Consumidores | una respuesta y una adaptación de cada uno | no (v0.6) |
| **Propuesta al flujo** | un Repo → Galivelop-workflow | lo que decida el flujo | no (después; sustituirá a `harvest.py`) |

La coordinación de la máquina (candado, turno de Ollama) no es un Canal: es de galivelop-runtime.

### Ciclo de una Petición

```text
abierta ──acuse──▶ vista ──aceptación──▶ aceptada ──entrega──▶ entregada ──cierre──▶ cerrada
                       └──rechazo──▶ rechazada (final)
entregada ──devolución (Origen)──▶ aceptada   (la Entrega devuelta deja de ser la vigente)
abierta ⇄ en espera   (mientras una Espera de versión no se cumple)
abierta, vista o aceptada ⇄ en espera   (v0.8: Espera de versión o de mensaje, vuelve al estado del que salió)
cualquiera no final ──retirada (solo el Origen)──▶ retirada (final)
```

| Transición | Quién | Cómo |
|---|---|---|
| crear | agente del Origen, sin preguntar a la persona (Q-4) | `gvsd send` |
| Acuse | agente del Destino, al empezar su sesión (Q-5) | `gvsd ack`, o solo con leer el Buzón en el gancho de inicio |
| Aceptación / Rechazo | la persona (Q-4) | la app, o un agente que apunta lo que la persona respondió a una pregunta numerada |
| Entrega | agente del Destino | `gvsd deliver` con commit, versión o archivo |
| Devolución | Origen, cualquier actor, con un motivo | `gvsd return` |
| cierre | agente del Origen, tras comprobar la Entrega | `gvsd close` |
| retirada | Origen | `gvsd withdraw` |
| mensaje del Hilo | cualquiera de los dos | `gvsd reply` |

- Cada **Petición** lleva un **Tipo de petición**: `contrato` (cambio de contrato o formato), `version` (publicar
  una versión), `integracion` (integrar un protocolo compartido), `activo` (imágenes, voces…), `alta` (en un
  catálogo), `otro`. La lista sale de los patrones del repaso y puede crecer.
- Una **Entrega** de tipo commit se comprueba contra el remoto (`git ls-remote` / `git branch -r --contains`) antes
  de darla por buena, la regla P2 de Tarkor: lo que no está subido no se entrega.
- Una **Espera de versión** («`grun` ≥ 0.4») pone la Petición en espera; vuelve sola a su estado cuando el Repo
  esperado publica esa versión, detectada por su Anuncio o por sus etiquetas en el remoto (Q-7).
- **v0.8** ([`v0.8.md`](v0.8.md)): una **Espera de mensaje** pone la Petición en espera hasta que otro mensaje esté
  entregado o cerrado; las dos Esperas se ponen desde abierta, vista o aceptada, por el Origen o el Destino. Toda
  Petición puede llevar **Plazo** (`gvsd send --deadline`, `gvsd deadline`, del Origen). El Buzón marca el
  **Retraso** (Plazo vencido o N días sin moverse) a Origen y Destino.
- Aviso: `abierto ──acuse──▶ visto`. Anuncio: se publica y no tiene estado por Destino.

### Ciclo de un Cambio de contrato (v0.6)

```text
mensaje:      abierto ──publicación──▶ publicado ──se adapta el último, o cierre del Dueño──▶ cerrado (final)
              abierto ──retirada──▶ retirado (final)
Consumidor:   pendiente ──acuse──▶ visto ──▶ conforme ⇄ objeción      (solo si rompe, y hasta publicar)
              sin adaptar ──▶ adaptado                                (desde que se publica)
```

- Un solo mensaje del Dueño, con un estado por Consumidor. La respuesta y la adaptación son dos datos aparte.
- Conformidad, Objeción, cierre y publicar con una Objeción mantenida los decide la persona; lo demás, el agente.
- Publicar es un hecho: ninguna Conformidad, Objeción o retirada con el reloj atrasado lo deshace. De dos
  publicaciones cuenta la primera por instante, y la CLI no escribe la segunda.
- El diseño entero, en [`v0.6.md`](v0.6.md); los eventos y sus reglas, en [`h1-nucleo.md`](h1-nucleo.md).

### Suscripciones

Un Repo se suscribe a los Anuncios de otro (`gvsd subscribe grun`). Por defecto, al dar de alta un Repo, se le
proponen las suscripciones a los Repos de los que depende (las que se puedan deducir; la persona confirma).

## 3. Almacén

- Los mensajes viven en un **repo git de datos aparte y privado**, uno por persona u organización, configurable, por
  defecto `<owner>/gvsd-data` ([ADR 0001](../adr/0001-almacen-en-repo-git-de-datos.md), Q-3, Q-16). GVSDealer nunca
  escribe en el repo Destino.
- Cada cambio es un **evento inmutable**, un archivo JSON nuevo; el estado se calcula leyéndolos en orden
  ([ADR 0002](../adr/0002-mensajes-como-eventos-inmutables.md), Q-17).

```text
gvsd-data/
  repos/<owner>__<nombre>.json            gvsd.repo/1: alta, nombre corto, suscripciones
  messages/<id>/<id del evento>-<evento>.json  gvsd.event/1: un archivo por evento (sin el instante: lleva «:»)
```

- **Id de mensaje:** ordenable por tiempo y sin contador compartido (tipo ULID), para que dos sesiones nunca
  generen el mismo; se muestra abreviado (`P-7f3a2c`, `A-…`, `N-…`, `C-…`).
- **Evento** (`gvsd.event/1`): id, mensaje, tipo de evento, instante, Repo que actúa, actor (`agent` o `person`,
  con la sesión o la herramienta), datos del evento (texto, Entrega, Espera de versión…).
- **Eventos contradictorios** (dos Aceptaciones, una Aceptación y un Rechazo): se aplican en orden de instante; un
  evento que no es una transición válida desde el estado calculado se ignora y `gvsd check` lo informa.
- **Sincronizar:** una escritura solo cuenta cuando está en el remoto; si el push se rechaza porque el remoto avanzó,
  se rehace entera sobre el estado nuevo ([ADR 0004](../adr/0004-escritura-solo-en-el-remoto.md)). La lectura
  refresca el clon local y, sin red, lo lee marcado como no actualizado. Detalle en
  [`h2-repo-datos.md`](h2-repo-datos.md).
- **Esquemas:** namespace `gvsd` en galivelop-artifacts (Q-15; dado de alta con la Petición P-d0qbrn), con su
  validador vendorizado; los esquemas están en `gvsd/schemas/`.

## 4. Piezas

```text
agentes (skills gvsd-*) ─┐
gancho de inicio del flujo ─┼─▶ CLI gvsd (Python, único dueño del dominio) ─▶ repo de datos (git)
app de escritorio (Freya) ─┤          ▲
panel del ADE (T26)  ──────┘   todo por --json
```

### Núcleo y CLI `gvsd` (Q-10, Q-11, Q-13)

- Python ≥3.10 sin dependencias, como grun, gart y gmod: corre en los contenedores de la nube sin instalar nada.
- Es **el único que lee y escribe** el repo de datos; todo lo demás lo llama con `--json`.
- Subcomandos de la v0.1: `init` (configura o crea el repo de datos), `repo add|list`, `send`, `inbox`, `show`,
  `list`, `ack`, `reply`, `accept`, `reject`, `deliver`, `close`, `withdraw`, `announce`, `subscribe`, `check`.
  Todos aceptan `--json`; `inbox --json` cumple `gvsd.inbox/1`, el contrato que leen la app, el ADE y el gancho.

### Skills para los agentes

- `gvsd-send`: cuándo y cómo crear una Petición o un Aviso (en lugar de escribir `peticion-*.md` o preguntar a la
  persona si abre un issue).
- `gvsd-inbox`: qué hacer con el Buzón al empezar: dar Acuse, convertir lo aceptado en tareas del repo, entregar y
  apuntar en la bitácora.

### Enganche con Galivelop-workflow (Q-9)

- Clave opcional en `.claude/gw.json` del proyecto; con ella y `gvsd` instalado, `session-start` enseña el Buzón
  del Repo (lo nuevo, en una línea por mensaje).
- Ese cambio en el flujo será **la primera Petición enviada con GVSDealer**.

### App de escritorio (Q-11, Q-12, [ADR 0003](../adr/0003-app-en-freya-sin-tauri.md))

- Rust sobre Freya, con las reglas del ADE (versión fijada, `--locked`, box `gvade-build`, CI en Ubuntu 24.04).
  Sin lógica de dominio: pinta lo que devuelve `gvsd --json` y lanza sus subcomandos.
- Vistas: Buzón por Repo; todos los mensajes con filtros por Canal, estado y Repo; detalle con Hilo y eventos;
  acciones de la persona (Aceptación, Rechazo, cierre, retirada); Repos y Suscripciones.
- **Primer arranque:** comprueba Python, pone `gvsd` en el PATH, clona o crea el repo de datos y da de alta los
  Repos de una carpeta.
- **Instalador:** `cargo-packager` en el CI: NSIS (Windows, por usuario sin admin), AppImage y `.deb` (Linux), con
  `SHA256SUMS`.

### ADE y GVTerm (Q-14)

- En la v0.1 solo el contrato: `gvsd inbox --json` (`gvsd.inbox/1`), que el panel declarativo del ADE (T26, hito 0.4)
  podrá mostrar sin código de GVSDealer dentro.
- Los paneles en el ADE y en GVTerm se piden a esos Repos como Peticiones cuando la v0.1 funcione.

## 5. Alcance

### v0.1

Petición, Aviso y Anuncio de versión con Espera de versión; CLI completa con `--json`; skills `gvsd-send` y
`gvsd-inbox`; enganche al flujo; app Freya con primer arranque; instalador Linux y Windows.

### Después (Q-7)

- Pedido de activos con entrega de archivos (Portal → gimg, el tipo más repetido).
- Propuesta de cambio de contrato que avisa a los consumidores afectados (con los namespaces de gart).
- Canal Propuesta al flujo, sustituyendo a `harvest.py`.
- Lanzar una sesión en el Destino al llegar una Petición, como opción (Q-5).
- Paneles en el ADE y en GVTerm.

### Fuera

- Coordinar la máquina (galivelop-runtime).
- Escribir en los repos Destino.
- Sustituir los issues de GitHub para terceros: GVSDealer coordina los repos de una persona u organización.

## 6. Roadmap de la v0.1

| Hito | Qué | Cierra cuando |
|---|---|---|
| H1 | Esquemas locales `gvsd.repo/1`, `gvsd.event/1`, `gvsd.inbox/1`; núcleo: leer eventos y calcular estado | tests de todas las transiciones y de eventos contradictorios |
| H2 | Repo de datos y sincronización (`init`, escribir con pull/push y reintento) | dos escrituras simultáneas sin conflicto, en test con remoto local |
| H3 | CLI: Repos, Petición, Aviso, Anuncio, Espera de versión, `check` | cada subcomando con `--json` y tests |
| H4 | Skills `gvsd-send`, `gvsd-inbox`; Petición al flujo para el gancho de inicio; Petición a gart por el namespace | las dos Peticiones enviadas con `gvsd` |
| H5 | App Freya: Buzón, lista, detalle, acciones de la persona | se usa en la Deck con el repo de datos real |
| H6 | Primer arranque e instalador `cargo-packager` en el CI | AppImage instalada en la Deck; Windows probado por la persona |

Antes de H1, fijar el check del proyecto (tests de Python y, desde H5, de Rust) en `AGENTS.md` y en el CI.

H1 se detalla en [`h1-nucleo.md`](h1-nucleo.md): formato de los esquemas, eventos, transiciones y Buzón.
H2, en [`h2-repo-datos.md`](h2-repo-datos.md): dónde vive el Repo de datos, leer, escribir con reintento e `init`.
H3, en [`h3-cli.md`](h3-cli.md): convenciones de la CLI, subcomandos, Entrega, versiones publicadas y `check`.
H5, en [`h5-app.md`](h5-app.md): stack de Rust y Freya, llamada a `gvsd`, contratos, vistas y tests de la app.
H6, en [`h6-instalador.md`](h6-instalador.md): la CLI dentro del instalador, qué `gvsd` usa la app, PATH, vista
Preparación, `release.yml` y versión compartida.

De la v0.2 a la 1.0.0 (fin de la beta): [`roadmap-1.0.md`](roadmap-1.0.md).

## 7. Riesgos y puntos abiertos

- **Windows sin medir** (Freya y Python); lo comprueba la persona en otra máquina, como en el ADE.
- **Freya:** API inestable y pocos mantenedores; acotado porque la app es delgada.
- **Python en Windows:** el primer arranque debe detectarlo y guiar la instalación.
- **Actor `person`:** la CLI no puede saber si quien llama es la persona; se apunta quién dice ser y desde dónde
  (app o agente). Si se abusa, se restringe la Aceptación a la app.
- **Repo de datos privado:** los mensajes pueden citar repos privados (WMF, client-center); el repo de datos debe
  ser privado siempre y `gvsd init` lo comprueba.
- **Decisiones tomadas por defecto en este DDD** (revisables): formato de id tipo ULID, lista inicial de Tipos de
  petición, resolución de eventos contradictorios por orden de instante, detección de versiones por Anuncio y por
  etiquetas del remoto, suscripciones propuestas al dar de alta.
