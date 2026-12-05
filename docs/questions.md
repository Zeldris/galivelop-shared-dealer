# Questions

Questions for the user, one entry each; `python3 .claude/gw/scripts/questions.py` reads and rewrites this
file (format: header of scripts/questions.py). Answer by number: `questions.py answer "5. a, 6. ok"`.

## Q-1
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Una Petición es la unidad del dominio, con este ciclo de vida?
- Recommendation: Sí: una Petición va de un repo a otro, tiene tipo, hilo de mensajes y ciclo abierta → vista (acuse) → aceptada/rechazada → entregada (con commit, versión o archivo) → cerrada; copia el ciclo gdev → GVE que funcionó
- Answer: ok
- Answered: 2026-12-05

## Q-2
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Los canales se separan por clase de mensaje (Petición, Aviso, Anuncio, Propuesta al flujo) y la coordinación de la máquina queda fuera?
- Recommendation: Sí: canales por clase de mensaje, nunca mezclados: Petición (pide algo y espera entrega), Aviso (informa, solo pide acuse), Anuncio (difusión a los suscritos: versión publicada, contrato cambiado), Propuesta al flujo (sustituye a harvest.py). La coordinación de la máquina queda fuera: es de galivelop-runtime
- Answer: ok
- Answered: 2026-12-05

## Q-3
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Dónde viven las peticiones: repo git de datos aparte, frente a issues de GitHub, archivos en cada repo o una base local?
- Recommendation: Sí: almacén propio en un repo git de datos aparte (privado), un archivo JSON por petición con esquema gart en namespace propio; la CLI hace commit y push. Funciona en local y en sesiones en la nube, deja historia y no escribe nunca en el repo destino
- Answer: ok
- Answered: 2026-12-05

## Q-4
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Quién envía, quién da el acuse y quién acepta?
- Recommendation: Sí: el agente del repo que pide crea y envía la petición sin preguntar (se acaba el «¿abro issue o te lo paso?»); el agente del destino da el acuse al empezar sesión; aceptar o rechazar lo decide la persona (vista o pregunta numerada)
- Answer: ok
- Answered: 2026-12-05

## Q-5
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿La entrega es por tirón (el buzón se enseña al empezar sesión) y sin lanzar sesiones en otros repos en la v0.1?
- Recommendation: Sí: entrega por tirón: el gancho de inicio de cada sesión enseña su buzón (peticiones y avisos nuevos); el dealer no lanza sesiones en otros repos en la v0.1 (queda como opción posterior)
- Answer: ok
- Answered: 2026-12-05

## Q-6
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Qué repos entran y cómo se identifica un repo?
- Recommendation: Sí: la identidad del repo es su remoto owner/nombre; copias y worktrees (WMF-gve, WMF-imagenes…) cuentan como el mismo repo. Entran los repos galivelop-*, Portal, WMF e Instalador; fuera VeriNews_AI, Labs-Log-Detective, Zeldris y GVW-Presentation
- Answer: ok
- Answered: 2026-12-05

## Q-7
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Qué entra en la v0.1 y qué funcionalidades de comunicación quedan para después?
- Recommendation: Sí: v0.1 = Petición + Aviso + Anuncio de versión con desbloqueo automático (una petición «espera a X ≥ v» se reabre sola al publicarse). Después: pedidos de activos con entrega de archivos (Portal → gimg), propuestas de cambio de contrato con consumidores afectados, propuestas al flujo, consultas
- Answer: ok
- Answered: 2026-12-05

## Q-8
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Nombre del producto, de la orden y del namespace?
- Recommendation: Sí: producto GVDeal (como GVTerm, GVADE), orden y paquete gdeal, namespace de esquemas gdeal; el repo sigue siendo galivelop-shared-dealer
- Answer: Producto GVSDealer (nombre completo Galivelop Share Dealer); órdenes y skills con prefijo gvsd-
- Answered: 2026-12-05

## Q-9
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Cómo se engancha al flujo Galivelop-workflow?
- Recommendation: Sí: el cambio que necesita el flujo (clave opcional en .claude/gw.json y que session-start enseñe el buzón si gdeal está instalado) será la primera petición enviada por el propio dealer
- Answer: ok
- Answered: 2026-12-05

## Q-10
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Con qué se hace el núcleo y la CLI gvsd?
- Recommendation: Sí: Python ≥3.10 sin dependencias, como grun, gart y gmod: corre en los contenedores de la nube sin instalar nada y los agentes lo llaman igual en cualquier repo
- Answer: ok
- Answered: 2026-12-05

## Q-11
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿La app de escritorio lee y escribe solo a través de la CLI?
- Recommendation: Sí: la CLI es la única que lee y escribe mensajes; la app de escritorio solo llama a la CLI con --json (integrar por contrato, el principio del ADE), así el dominio no se escribe dos veces
- Answer: ok
- Answered: 2026-12-05

## Q-12
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Instalador y vista: app Tauri v2 con el patrón del instalador de Tarkor, y qué hace el primer arranque?
- Recommendation: Sí: app Tauri v2 con instalador NSIS, AppImage y .deb, reutilizando el patrón y el CI de Instalador-WMF-Tarkor; el asistente de primer arranque comprueba Python, pone gvsd en el PATH, clona o crea el repo de datos y da de alta los Repos de una carpeta
- Note: 2026-12-05, la persona duda entre Tauri y algo más ligero (el ADE usa Freya); se compara con las medidas del spike T1 del ADE antes de cerrarla
- Answer: Freya (como el ADE) para la app, empaquetada con cargo-packager (NSIS, AppImage, .deb); Tauri descartado por RAM y por WebKitGTK en SteamOS
- Answered: 2026-12-05

## Q-13
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Forma de las órdenes y las skills: una orden gvsd con subcomandos y skills gvsd-<acción>?
- Recommendation: Sí: una sola orden gvsd con subcomandos en inglés (gvsd send, gvsd inbox, gvsd ack, gvsd accept, gvsd deliver, gvsd announce) y skills gvsd-<acción> (gvsd-send, gvsd-inbox) para los agentes
- Answer: ok
- Answered: 2026-12-05

## Q-14
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Encaje en el ADE y en GVTerm en la v0.1: solo el contrato, y los paneles como Peticiones después?
- Recommendation: Sí: la v0.1 solo ofrece el contrato (gvsd inbox --json con esquema gvsd.inbox/1) para el panel declarativo del ADE (T26); los paneles en el ADE y en GVTerm se piden como Peticiones cuando la v0.1 funcione
- Answer: ok
- Answered: 2026-12-05

## Q-15
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Los esquemas van a gart con namespace gvsd?
- Recommendation: Sí: namespace gvsd dado de alta en gart (Petición a galivelop-artifacts) y su validador vendorizado; mientras llega, esquemas locales con el mismo formato
- Answer: ok
- Answered: 2026-12-05

## Q-16
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Un repo de datos por persona u organización, configurable, por defecto <owner>/gvsd-data?
- Recommendation: Sí: un repo de datos por persona u organización, configurable, por defecto <owner>/gvsd-data privado; así GVSDealer sirve a cualquiera, no solo a Galivelop
- Answer: ok
- Answered: 2026-12-05

## Q-17
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Los mensajes se guardan como eventos inmutables, uno por archivo, y el estado se calcula?
- Recommendation: Sí: cada cambio es un archivo nuevo e inmutable (un evento: creada, acuse, aceptada, entregada…) y el estado se calcula a partir de ellos: dos sesiones que escriben a la vez nunca chocan al hacer merge
- Answer: ok
- Answered: 2026-12-05

## Q-18
- Refs: F1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Idiomas del producto?
- Recommendation: Sí: español e inglés, como GVTerm y gimg; la documentación primero en español
- Answer: ok
- Answered: 2026-12-05
