# Repaso de los repos de `Desarrollos/` (2026-12-05)

Insumo del DDD inicial: qué se piden hoy los repos entre ellos, por qué medio y dónde se atasca. Lectura con tres
subagentes (amplitud media: README, bitácora, pendientes, preguntas y `docs/records/` de cada repo; sin leer enteros
los DDD ni los ADR). Rutas relativas a la carpeta que contiene los repos (`Desarrollos/`). Lo «deducido» es interpretación, no visto.

## Generadores y librerías

### Qué es cada repo (visto)

- **galivelop-runtime** (`grun`): núcleo común de ejecución local: cola, worker, candado de máquina `grun.lock/1`,
  turno de Ollama, `grun.run/1`. Python ≥3.10 sin dependencias; 0.1.0 publicada, `main` hacia 0.4, va por R12.
- **galivelop-image-generator** (`gimg`, GVIG): imágenes locales con stable-diffusion.cpp. 0.8.0, F0-F4 hechas.
- **galivelop-voice-generator** (`gvoice`): voces con qwentts.cpp. 0.2.0 en `main`, 0.3.0 cerrándose.
- **galivelop-models** (`gmod`): catálogo versionado de modelos y máquinas. 0.3.2.
- **galivelop-forge** (`gforge`): fábrica de datos y ajuste fino. 0.1.0 con 2 tareas bloqueadas; 0.2.0 en curso.
- **galivelop-evaluator** (GVE, `gve`): evaluación de agentes y modelos, con vista web. 0.4.x/0.5.
- **galivelop-developer** (`gdev`/`gvc`): agente de programación con Aider sobre Ollama.
- **galivelop-worlds** (`gworld`): mundos, mapas, RAG y comprobador de canon. 0.4.
- **galivelop-marketplace**: carpeta vacía.

### Dependencias (visto)

- grun → gimg y gvoice: el candado nació en gvoice, gimg lo copió a mano; ahora grun se vendoriza con huella
  sha256 (`galivelop-runtime/grun/vendor.py`).
- grun → WMF: `grun.lock/1` mediante `flock(1)` en `ollamaQueue.ts`.
- GVE, gdev, gforge, gmod y worlds usan Ollama y deben pasar por el turno de grun
  (`galivelop-runtime/docs/design/ddd.md:116-122`). Las prioridades de la cola las decide forge.
- gart (validador de esquemas): de él dependen forge, gmod (vendorizado en `gmod/_vendor/gart`) y worlds.
- GVE ↔ gmod, gdev, worlds: gmod cita medidas de GVE; gdev pide contratos (`gve.failures/1`, `gdev.event/1`,
  `gdev.milestone/0`); worlds usa GVE como comprobador de canon.
- gmod inventaría a sus consumidores (`galivelop-models/docs/records/inventario-consumidores-2026-11-26.md`).

### Peticiones entre repos (visto)

| De → a | Qué pide | Dónde | Medio y estado |
|---|---|---|---|
| gmod → GVE | Informes `gve.*` con variante, máquina y motor (bloquea H6) | `galivelop-models/docs/records/peticion-gve-2026-11-27.md`; `galivelop-models/docs/questions.md:371` | Archivo de petición, luego issue galivelop-evaluator#17; abierto y sin respuesta |
| gmod → gart | Imports relativos en `__init__.py` | `galivelop-models/docs/records/pending.md:8` | Issue galivelop-artifacts#10 |
| gmod → gart | Validador (hitos 0.2 y 0.3) | `galivelop-models/docs/questions.md:82` | «Esperar» |
| forge → gart | Alta del espacio `gforge`, validador vendorizable, ADR 0002 | `galivelop-forge/docs/records/aviso-gart.md` | Aviso que debe llevar la persona; pendiente de llevar desde 2026-11-27 |
| worlds → runtime | Turno de embeddings bajo el candado (D7) | `galivelop-worlds/docs/records/pending.md:8` | Pendiente; usa `grun.lock/0` mientras |
| worlds → gmod | Alta como consumidor (`chat`, `embed`) | `galivelop-worlds/docs/records/pending.md:9` | Pendiente |
| worlds → GVE | Leer GVE (acceso denegado a la sesión); W2 y CHK-1 bloqueados | `galivelop-worlds/docs/records/pending.md:11` | Pendiente |
| runtime → GVE | `gve/grun.py` para leer `grun.run/1` (R6.2) | `galivelop-runtime/docs/records/pending.md` | Pendiente, «persona, en el repo de GVE» |
| runtime → WMF | Integrar `flock(1)` (R5); aviso de `-w` con decimales | `galivelop-runtime/docs/records/pending.md` | Pendiente; protocolo sin probar con cliente real |
| runtime → gvoice | Retirar el script de desalojo (D-7) | `galivelop-runtime/docs/records/pending.md` | Pendiente |
| gdev → GVE | Contratos A1/A2/A5/A13/L5 | `galivelop-developer/docs/records/peticion-gve-2026-11-21.md`, `respuesta-gve-a1-a13-2026-11-28.md` | Archivo-prompt «para pegar en la sesión de GVE»; GVE respondió, gdev lo implementó (N25): **el ciclo que se cerró** |
| gdev → workflow | D36 y clave `ciPullRequestBases` | `galivelop-developer/docs/records/peticion-workflow-2026-11-21.md` | Archivo-prompt y pendiente |
| gdev → watch | Roadmap por versiones | `galivelop-developer/docs/records/encargo-watch-versiones-2026-12-02.md` | Archivo-prompt para pegar |
| Portal → gimg; GVE → gimg | Cola del pedido del Portal; filas 34 y 36 de GVE | `galivelop-image-generator/docs/records/cola-portal-2026-12-04.md` | Lectura del repo origen e importación a mano |
| gvoice → gimg | Aviso sobre un `bash -n` | `galivelop-voice-generator/docs/records/pending.md:82` | «Para la persona» |

### Patrones (deducido)

- **Medio:** casi todo viaja como `peticion-*.md` / `aviso-*.md` en `docs/records/` del que pide, o una línea «para la
  persona» en `pending.md`; issues solo en dos casos. **La persona hace de mensajero.**
- **Tipos que se repiten:** cambio de contrato o formato en el vecino (GVE y gart los más pedidos); publicar una
  versión que desbloquea (el más frecuente); integrar un protocolo compartido en un cliente; coordinar la máquina
  (candado, turno de Ollama); alta de consumidor en un catálogo; pedidos al flujo.
- **Dónde se atasca:** sin acuse del destino (gmod → GVE #17); sin permiso para leer o tocar el destino (worlds → GVE,
  forge → Tarkor); el agente pregunta cada vez a la persona si abre issue o se lo pasa; la petición vive solo en el
  repo que pide; las que dependen de «la persona» se olvidan; «esperar» y reabrir a mano.

## Núcleo: ADE, flujo, GVTerm, watch, artifacts

### Qué es cada repo (visto)

- **galivelop-ade** (GVADE): ADE local-first en Rust (`crates/gvade` UI Freya, `crates/gvade-core`). Fase 0.1; T6
  (cliente ACP) en curso. `galivelop-ade-spike` es el worktree del spike T1.
- **Galivelop-workflow** 0.10.1: fuente de skills, ganchos, scripts y plantillas.
- **galivelop-terminal** (GVTerm 0.3.0): mod de Claude Code en TSX (`mod/hooks/register.tsx`) con instalador Tauri.
  Solo muestra el repo actual.
- **galivelop-watch** (`gvwatch`): lector de los registros de vigilancia de `gvc`; no coordina nada.
- **galivelop-artifacts** (`gart`): esquemas JSON versionados por namespace (`docs/namespaces.md`), canon y hash;
  se vendoriza con `VENDOR.json`. Coordina contratos de datos, no peticiones.

### Integrar una herramienta en el ADE (visto)

- Hoy no hay plugins ni API de herramientas; `GLOSSARY.md` del ADE prohíbe llamar «plugin» a un Panel.
- Previsto en 0.4 «Ecosystem» (`galivelop-ade/docs/roadmap.md`): T25 manifiesto del repo en el namespace `gvade`;
  T26 paneles declarativos (archivo o salida de un comando como tabla, lista o log, sin código del repo dentro del
  ADE); T27 servicios declarados. Principio: «integrar por contrato, no por código» con KindIds versionados
  (`galivelop-ade/docs/research/repos.md` ~255-275).
- ACP (`galivelop-ade/docs/adr/0001-acp-as-the-agent-model.md`) es el modelo de agentes, no de herramientas.
- Idea sin implementar: el ADE como servidor MCP para el flujo (`galivelop-ade/docs/research/agent-tools.md` §6).
- Precedente: el ADE ya escribe `docs/questions.md` con el mismo flock que `questions.py`
  (`crates/gvade-core/src/questions.rs`, T37).

### Mecanismos entre repos en el flujo (visto)

- Leer otro repo: gancho `other-repo-read.py` obliga a hacerlo con subagente; otro repo es de solo lectura.
- `questions.py`: preguntas a la persona, no entre repos. Bitácora y pendientes: cada repo solo escribe en lo suyo.
- Proyecto → flujo: `harvest.py` / `gw-harvest` recogen «For Galivelop-workflow» y «Propuesta para el flujo» en
  `docs/proposals/` del flujo. **Único canal estructurado que existe, de una sola dirección.**
- Flujo → proyecto: `apply.py` y `/gw-update`.
- `SendMessage` solo entre subagentes de una sesión. No existe canal repo a repo bidireccional ni persistente.

### Peticiones (visto)

| De → a | Qué pide | Dónde | Estado |
|---|---|---|---|
| ade → developer | Modo ACP para `gvc` (T17); motor compatible OpenAI (T30) | `galivelop-ade/docs/roadmap.md`, tabla «External blockers» | «to ask», sin enviar |
| ade → runtime | `grun.lock/1` en Windows (T18) | ídem | «to ask» |
| ade → workflow | `--json` en los scripts y guardas invocables fuera de los ganchos (T5, T8) | ídem; `galivelop-ade/docs/research/workflow.md:134` | «to ask» |
| ade → terminal | Paleta ANSI como archivo de datos compartido (T10) | ídem | «to ask» |
| ade → image-generator; terminal → image-generator | Monogramas GVA y GVT | ídem; `galivelop-terminal/docs/questions.md:596` | A mano por la persona |
| terminal → workflow | Rama de destino en `pre-push` y en la caché de `check.sh` | `galivelop-terminal/docs/records/pending.md:27-28` | «Proponer a Galivelop-workflow» |
| artifacts → workflow | Propuestas de retro | `galivelop-artifacts/docs/records/retro-2026-12-01-h14.md:25,37` | Por `harvest.py` |

## Productos y otros

### Qué es cada repo (visto)

- **galivelop-client-catcher**: inteligencia comercial B2B (GW 0.8.1). **galivelop-client-center**: gestoría interna
  privada con datos de clientes (GW 0.10.1).
- **Portal-Galivelop**: web de la marca (React/Vite). Recoge contenido de los repos **solo leyendo**
  (`.claude/skills/gw-portal/fuentes.json`, `scripts/recoger.py`): destino por repo (ficha, próximamente, ignorar).
- **World-Maker-Fantasy** (Tarkor, privado, GW 0.9.0); `WMF-gve`, `WMF-imagenes`, `WMF-60cc6b6` parecen copias o
  worktrees del mismo repo (sin comprobar con `git worktree list`).
- **Instalador-WMF-Tarkor**: Tauri v2 (Rust + webview), elegido sobre Electron por peso
  (`docs/04-empaquetado-tauri.md:7`); `bundle.targets: ["nsis","appimage","deb"]` en
  `app/src-tauri/tauri.conf.json`; sidecars en 127.0.0.1 con `GET /health`; asistente de primer arranque; CI en
  `.github/workflows/app.yml`; publica con `SHA256SUMS`.
- Fuera del ecosistema: Labs-Log-Detective, VeriNews_AI (otra autora y otra cuenta), Zeldris (perfil),
  GVW-Presentation (presentaciones; consume `data/figures.json`).

### Peticiones (visto)

| De → a | Qué pide | Dónde | Medio |
|---|---|---|---|
| Portal → image-generator | Imágenes de marca y portadas; audios | `Portal-Galivelop/docs/records/pedido-generador-2026-11-{24,27,29}.md`, `-12-04`; `pedido-voces-*.md` | Archivo que la persona copia a la otra sesión; 6 pedidos en 2 semanas |
| image-generator → Portal | Hoja de marca; imágenes entregadas en `src/img/<slug>/` | `Portal-Galivelop/docs/marca.md:~265` | Copia a mano de archivos |
| Instalador → WMF | Puerto dinámico, 127.0.0.1, CORS de Tauri, `TARKOR_*`; contrato `window.__TARKOR__` | `Instalador-WMF-Tarkor/docs/05-plan-de-trabajo.md:141-146` | Issue #93 de WMF |
| Instalador ← WMF | Marca de Tarkor y build del juego | `Instalador-WMF-Tarkor/docs/05-plan-de-trabajo.md:225` | Esperar a que el juego fusione |
| Instalador → WMF | Un encargo que se perdió | `Instalador-WMF-Tarkor/docs/records/retro-2026-11-11-flu8.md:28-33` | Regla nueva: encargo con rama o issue y estado (`encargo escrito`, `lanzado`, `en rama X`), comprobado con `git ls-remote` |
| client-center → workflow | Avisar si «Siguiente paso» no casa con el último commit | `galivelop-client-center/docs/records/pending.md` | «Propuesta para Galivelop-workflow» |

## Conclusiones del repaso (deducido)

1. **No hay ningún canal entre repos**: la persona hace de mensajero copiando `peticion-*.md`, `pedido-*.md`,
   `aviso-*.md` o filas «to ask». Solo hay issues en tres casos y un canal estructurado de una dirección
   (`harvest.py`, proyecto → flujo).
2. **El ciclo que funcionó** (gdev → GVE: petición, respuesta, entrega e implementación) es el modelo a copiar.
3. **Fallos que repetir no:** sin acuse del destino; la petición vive solo en el que pide; el agente pregunta cada
   vez a la persona si abre issue o se lo pasa; peticiones «para la persona» que se olvidan; bloqueos que esperan una
   versión sin aviso cuando sale.
4. **Tipos de mensaje que se repiten:** cambio de contrato o formato; publicar una versión que desbloquea; integrar
   un protocolo compartido; pedido de activos (imágenes, voces); alta en un catálogo; propuesta al flujo; aviso sin
   respuesta.
5. **Reglas existentes que el diseño respeta o cambia a conciencia:** otro repo es de solo lectura (flujo y
   Portal); los contratos de datos van por `gart` con namespace propio; el ADE integra por contrato (manifiesto,
   panel declarativo, servicio), no por código; los instaladores del ecosistema usan Tauri v2.
