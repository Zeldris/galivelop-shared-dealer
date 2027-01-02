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

## Q-19
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Una escritura en el repo de datos solo tiene éxito si queda subida al remoto, sin cola local para escribir sin conexión?
- Recommendation: Sí: una escritura solo cuenta si llegó al remoto; si no se puede subir, no queda nada en local y gvsd sale con error. Sin cola de escrituras sin conexión: en un contenedor temporal se perderían sin aviso (regla P2: lo que no está subido no existe)
- Answer: ok
- Answered: 2026-12-05

## Q-20
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿El reintento rehace la operación entera sobre el estado recién traído del remoto, en lugar de rebasar el commit ya hecho?
- Recommendation: Sí: cada escritura es una operación que se rehace entera sobre el estado recién traído del remoto (fetch, reset al remoto, validar, escribir, commit, push) hasta 5 intentos con espera creciente; así una segunda Aceptación se rechaza al escribir en vez de guardarse y quedar ignorada, el nombre corto de un Repo sigue siendo único y el archivo del Repo (que cambia con las Suscripciones) no da conflictos. El núcleo sigue ignorando contradictorios por si acaso
- Answer: ok
- Answered: 2026-12-05

## Q-21
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Los archivos de evento se nombran con el ULID del evento en lugar del instante?
- Recommendation: Sí: los eventos se guardan como messages/<id del mensaje>/<id del evento>-<tipo>.json (ULID, sin el instante): el instante lleva «:», que Windows no admite en nombres de archivo, y dos eventos del mismo milisegundo y tipo chocarían. Se corrige ddd.md §3
- Answer: ok
- Answered: 2026-12-05

## Q-22
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Cada lectura refresca el clon con fetch y, sin red, lee lo local marcándolo como no actualizado?
- Recommendation: Sí: cada lectura hace fetch del repo de datos; sin red, lee el clon local y lo marca como no actualizado con el instante de la última sincronización; --no-refresh para la app cuando sondea a menudo
- Answer: ok
- Answered: 2026-12-05

## Q-23
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Cómo comprueba gvsd que el repo de datos es privado?
- Recommendation: Sí: la privacidad se comprueba con una consulta anónima a la API de GitHub (sin gh ni token): si responde que el repo existe, es público y gvsd se niega; init falla si no puede comprobarlo; un clon nuevo sin init (contenedor en la nube) avisa y sigue. Los remotos que no son de github.com (rutas locales de los tests) no se comprueban
- Answer: ok
- Answered: 2026-12-05

## Q-24
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿gvsd init crea el repo de datos en GitHub cuando no existe?
- Recommendation: Sí: gvsd init --create crea el repo de datos privado con gh repo create --private si no existe; sin --create, o sin gh, init no crea nada y explica cómo crearlo. Nunca se crea un repo en GitHub sin pedirlo
- Answer: ok
- Answered: 2026-12-05

## Q-25
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Dónde vive la configuración y el clon, y cómo se elige el repo de datos?
- Recommendation: Sí: el repo de datos se elige por --data, luego GVSD_DATA, luego el config.json de GVSD_HOME y, sin nada, <owner>/gvsd-data con el owner del origin del Repo actual (así la nube funciona sin configurar); GVSD_HOME es ~/.local/share/gvsd en Linux y %LOCALAPPDATA%\gvsd en Windows, con config.json y el clon, que es una caché de gvsd y nadie edita a mano
- Answer: ok
- Answered: 2026-12-05

## Q-26
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Quién y cuándo comprueba que una sesión en la nube puede clonar y escribir en el repo de datos privado?
- Recommendation: Sí: lo comprueba la persona al cerrar H2, abriendo una sesión en la nube en este repo y clonando el repo de datos privado con python3 -m gvsd; si la nube no tiene credenciales para un segundo repo privado, se replantea el ADR 0001 antes de H3. Se apunta como pendiente
- Answer: ok
- Answered: 2026-12-05

## Q-27
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: Si el remoto lleva un token, gvsd init lo guarda en config.json: ¿se guarda cuando sale del origin?
- Recommendation: No guardar en config.json un remoto con credenciales sacado del origin; se vuelve a calcular en cada orden
- Answer: ok
- Answered: 2026-12-05

## Q-28
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Pasamos owner/nombre a minúsculas?
- Recommendation: Normalizar owner/nombre a minúsculas
- Answer: ok
- Answered: 2026-12-05

## Q-29
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: Con un proxy …/git/o/r, completar owner/nombre pierde /git/: ¿se conserva?
- Recommendation: Conservar /git/: al completar owner/nombre se sustituyen los dos últimos componentes del origin
- Answer: ok
- Answered: 2026-12-05

## Q-30
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: Un config.json roto da no_data_repo y a/b se lee como owner/nombre: ¿se deja así?
- Recommendation: Dejarlo así
- Answer: ok
- Answered: 2026-12-05

## Q-31
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Borrar de GitHub las ramas ya fusionadas agent/H2-base, agent/H2-datarepo y agent/H2-init?
- Recommendation: Borrarlas
- Answer: ok
- Answered: 2026-12-05

## Q-32
- Refs: H2
- Status: answered
- Asked: 2026-12-05
- Question: ¿Cuándo se abre el PR de claude/h2-repo-datos a version/0.1.0?
- Recommendation: Después de la comprobación en la nube (Q-26)
- Answer: ok
- Answered: 2026-12-05

## Q-33
- Refs: H3
- Status: answered
- Asked: 2026-12-05
- Question: accept/reject: ¿cómo marca la CLI que lo decidió la persona (actor person) cuando lo apunta un agente?
- Recommendation: Opción explícita --person en accept y reject; sin ella, error usage que recuerda que decide la persona
- Answer: ok
- Answered: 2026-12-05

## Q-34
- Refs: H3
- Status: answered
- Asked: 2026-12-05
- Question: send/notify: ¿Origen y Destino tienen que estar dados de alta antes de enviar?
- Recommendation: Los dos dados de alta; el error dice la orden gvsd repo add que falta
- Answer: ok
- Answered: 2026-12-05

## Q-35
- Refs: H3
- Status: answered
- Asked: 2026-12-05
- Question: Esperas de versión: ¿cada lectura consulta las etiquetas del remoto de los Repos esperados?
- Recommendation: Sí: leer las etiquetas solo de los Repos con una Espera pendiente, 10 s cada uno, y nada con --no-refresh
- Answer: ok
- Answered: 2026-12-05

## Q-36
- Refs: H4
- Status: answered
- Asked: 2026-12-06
- Question: H4: ¿dónde viven las skills gvsd-send y gvsd-inbox y cómo llegan a los demás Repos? a) en este repo + 'gvsd skills install'; b) las reparte el flujo con gw-update; c) copia a mano
- Recommendation: a) fuente en este repo, skills/gvsd-send/ y skills/gvsd-inbox/, y una orden 'gvsd skills install' que las copia (idempotente, con su versión) a .claude/skills/ del Repo; el flujo solo la invoca
- Answer: a
- Answered: 2026-12-06

## Q-37
- Refs: H4
- Status: answered
- Asked: 2026-12-06
- Question: H4: ¿cómo tiene un Repo la orden gvsd (sobre todo en la nube)? a) pip install desde el repo de código con etiqueta; b) clave en gw.json con la ruta a un clon (python3 -m gvsd); c) solo tras el instalador de H6
- Recommendation: a) pip install desde el repo de código con la etiqueta de versión, en el script de preparación del entorno de la nube; en local, el instalador de H6. Sin gvsd en el PATH, el gancho calla y da una línea de pista
- Answer: a
- Answered: 2026-12-06

## Q-38
- Refs: H4
- Status: answered
- Asked: 2026-12-06
- Question: H4: el gancho de inicio del flujo, ¿solo enseña el Buzón o además da Acuse? a) enseña y da Acuse con tope de tiempo; b) solo enseña, el Acuse lo da el agente con la skill gvsd-inbox
- Recommendation: a) muestra el Buzón y da Acuse (gvsd inbox --ack --json) con un tope de 15 s; sin red o sin acceso, una línea de aviso y la sesión sigue. Incluye en H4 el arreglo del pendiente H3 B4 (ack_all exige el alta solo si hay Acuses que escribir)
- Answer: a
- Answered: 2026-12-06

## Q-39
- Refs: H4
- Status: answered
- Asked: 2026-12-06
- Question: H4: Destinos y Tipos de las dos Peticiones: ¿son zeldris/galivelop-workflow ('integracion') y zeldris/galivelop-artifacts ('alta')? a) sí; b) otros nombres u owner (dilos)
- Recommendation: a) alta con gvsd repo add de zeldris/galivelop-workflow y zeldris/galivelop-artifacts; Petición 'integracion' al flujo (clave en gw.json + gancho, texto de ddd §Enganche) y Petición 'alta' a gart (namespace gvsd con los esquemas de gvsd/schemas/)
- Answer: a
- Answered: 2026-12-06

## Q-40
- Refs: H5
- Status: answered
- Asked: 2026-12-07
- Question: H5: ¿compilo la app en la Deck dentro de la box gvade-build del ADE? a) sí, la misma; b) una box propia gvsd-build
- Recommendation: a) reutilizar gvade-build (mismas dependencias de Freya; nada nuevo que crear)
- Answer: a
- Answered: 2026-12-07

## Q-41
- Refs: H5
- Status: answered
- Asked: 2026-12-07
- Question: H5: ¿idioma de la interfaz de la app? a) solo español en la v0.1; b) español e inglés desde ya
- Recommendation: a) español, con los textos en un módulo strings.rs para traducir después
- Answer: a
- Answered: 2026-12-07

## Q-42
- Refs: H5
- Status: answered
- Asked: 2026-12-07
- Question: H5: Aceptación y Rechazo desde la app: ¿las marca como decisión de la persona (actor person) sin confirmar nada más que el botón? a) sí; b) con un diálogo de confirmación antes
- Recommendation: a) sí: la app las escribe con --person --via gvsd-app; es la vía prevista en ddd §7 para la persona
- Answer: a
- Answered: 2026-12-07

## Q-43
- Refs: H5
- Status: answered
- Asked: 2026-12-07
- Question: ¿Traducir en la app los valores de Canal, estado, acción y evento que da la CLI (p. ej. seen → «visto»)? a) no, tal cual en la v0.1; b) sí, con una tabla de textos en strings.rs
- Recommendation: a) dejarlos como los da la CLI en la v0.1: traducirlos es empezar a interpretar sus valores
- Answer: a
- Answered: 2026-12-07

## Q-44
- Refs: H5
- Status: answered
- Asked: 2026-12-07
- Question: ¿Retirar, Rechazar y Cerrar piden confirmación en la app? a) un segundo clic «¿Seguro?» en las tres; b) un solo clic en la v0.1, la CLI ya rechaza lo que no vale
- Recommendation: a: las tres son irreversibles y se suben al Repo de datos compartido; en la Deck un toque sin querer es fácil
- Answer: a
- Answered: 2026-12-07

## Q-45
- Refs: H5
- Status: answered
- Asked: 2026-12-07
- Question: Acento de GVSD (el Portal le puso el celeste de la casa, #1aa6df, pendiente de confirmar): a) tono propio en un hueco libre de la familia; b) confirmar #1aa6df
- Recommendation: a: el celeste #1aa6df es el del Portal y GVSD no se distinguiría; un tono propio en un hueco libre del matiz, como el petróleo del ADE
- Answer: a
- Answered: 2026-12-07

## Q-46
- Refs: H5
- Status: answered
- Asked: 2026-12-07
- Question: ¿Cuándo se aplica la marca (docs/marca.md y tokens) a la app? a) ahora, en H5, antes del PR; b) pendiente para la v0.2
- Recommendation: a: ahora, en H5 antes del PR, con el arreglo de las columnas recortadas de Mensajes
- Answer: a
- Answered: 2026-12-07

## Q-47
- Refs: H5
- Status: answered
- Asked: 2026-12-07
- Question: Tono del acento de GVSD (Q-45 a; los dos cumplen 4,5:1 en todos los fondos): a) azul acero, matiz 248, vivo #4391d7, hondo #2577bb (entre el celeste del Portal 233 y Workflow 263); b) jade, matiz 174, vivo #0ca387, hondo #08836c (entre Client Catcher 156 y Developer 189)
- Recommendation: a: azul del hueco Portal–Workflow; queda lejos de los verdes de estado (hecho, ok-texto) y del teal de Developer, con el que el jade casi se confunde (#0E9A93 frente a #0ca387)
- Answer: a
- Answered: 2026-12-07

## Q-48
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: H6: ¿cómo llega la CLI con la app? a) el instalador lleva el paquete Python (pip install --target en el CI) y el primer arranque lo copia a GVSD_HOME/cli/<versión>; la app lo lanza con el Python del sistema (≥3.10), python -m gvsd y PYTHONPATH; b) el primer arranque hace pip install --user desde el repo con la etiqueta; c) como a, pero llevando también un Python propio (python-build-standalone)
- Recommendation: a: no depende de pip (SteamOS no lo trae) ni de la red, y la CLI es siempre la de la versión de la app; un Python propio pesa 30-40 MB y solo hace falta si Windows lo pide
- Answer: a
- Answered: 2026-12-08

## Q-49
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: H6: ¿qué gvsd usa la app? a) GVSD_BIN si está (desarrollo, tools/start.sh); si no, su propia copia; sin copia (el binario suelto del CI), el gvsd del PATH; b) primero el del PATH y luego su copia
- Recommendation: a: app y CLI de la misma versión por construcción; el gvsd del PATH puede ser otra versión (un pip install de un Repo). La app no lanza nunca un .cmd en Windows: con texto libre (reply), escapar argumentos de cmd falla
- Answer: a
- Answered: 2026-12-08

## Q-50
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: H6: ¿gvsd en el PATH para los agentes en local? a) el primer arranque pone un lanzador (Linux: ~/.local/bin/gvsd; Windows: %LOCALAPPDATA%\gvsd\bin\gvsd.cmd y esa carpeta en el PATH del usuario) hacia la copia de la app, solo si no hay otro gvsd que no sea suyo; si lo hay, lo dice y no lo toca; b) no tocar el PATH: la pantalla da la línea para hacerlo a mano; c) siempre, pisando el que haya
- Recommendation: a: los agentes en local necesitan gvsd en el PATH (gancho y skills de H4) y así no se pisa un gvsd que puso otro
- Answer: a
- Answered: 2026-12-08

## Q-51
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: H6: ¿qué hace el primer arranque? a) una vista Preparación con comprobaciones (Python ≥3.10, git, CLI copiada, gvsd en el PATH, Repo de datos), cada una con ✓/✗ y cómo arreglarla, más un formulario para el Repo de datos (remoto y «crearlo si no existe» → gvsd init --data … [--create]); la app abre en ella mientras falte algo y luego se llega desde la barra; en Linux, si corre como AppImage, un botón «Añadir al menú» escribe el .desktop; b) a más dar de alta los Repos de una carpeta; c) solo las comprobaciones, sin formulario (gvsd init a mano)
- Recommendation: a: lo mínimo para que la app funcione sola; dar de alta Repos ya lo hacen los agentes con gvsd repo add y la skill de H4; b queda para la v0.2
- Answer: a
- Answered: 2026-12-08

## Q-52
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: H6: ¿cómo se publica? a) release.yml: con una etiqueta v* corre el check (workflow_call) y cargo-packager en ubuntu-24.04 (AppImage y .deb) y windows-latest (NSIS por usuario, en %LOCALAPPDATA%\Programs, sin admin), y sube todo a una GitHub Release marcada prerelease si la versión lleva a/b/rc; con workflow_dispatch en cualquier rama, solo artefactos, para probar sin etiqueta; Windows sin firmar; b) igual sin .deb (la Deck usa AppImage; se corrige el ADR 0003); c) firmar ya en Windows
- Recommendation: a: el .deb casi no cuesta con cargo-packager y el ADR 0003 lo nombra; la firma de Windows cuesta dinero y se apunta en docs como aviso de SmartScreen
- Answer: a
- Answered: 2026-12-08

## Q-53
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: H6: ¿versión y etiqueta? a) app y gvsd comparten versión: app/Cargo.toml pasa de 0.0.0 a 0.1.0-alpha.2 y gvsd.__version__ a 0.1.0a2; un test comprueba que casan y release.yml, que la etiqueta casa con ellas; H6 se cierra probando la etiqueta v0.1.0-a2 (la creo yo tras tu confirmación, al fusionar en version/0.1.0); b) versiones separadas para la app y la CLI
- Recommendation: a: una sola versión evita una app que habla con una CLI de otro contrato; v0.1.0-a2 deja la v0.1.0 para el cierre de la versión
- Answer: a
- Answered: 2026-12-08

## Q-54
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: H6: la AppImage no se construye sin un icono cuadrado y docs/marca.md deja la app sin icono hasta R2. a) icono provisional generado por un script (cuadrado #4391d7 con el chaflán de 10 px a escala, sin letras, PNG 256 y 512 y .ico) solo para empaquetar, sustituido por R2 cuando llegue; se corrige docs/marca.md:98; b) esperar a R2 (pedirlo al Portal) y publicar solo .deb y NSIS mientras tanto; c) sin AppImage en la v0.1
- Recommendation: a: H6 no se bloquea por R2 y no se inventa una marca: el provisional es un cuadrado del acento con el chaflán de los botones, sin letras; R2 lo sustituye sin tocar nada más
- Answer: a
- Answered: 2026-12-08

## Q-55
- Refs:
- Status: answered
- Asked: 2026-12-08
- Question: Actualización 0.10.1 → 0.10.2: ¿aplico la actualización de los archivos del flujo (apply.py --update), que también toca .claude/settings.json y .githooks/? a) sí; b) no
- Recommendation: a) Sí: --update ahora (111 archivos del flujo, 2 nuevos —changelog.py y gvsd.py—, merge de .claude/gw.json y .claude/settings.json)
- Answer: a
- Answered: 2026-12-08

## Q-56
- Refs:
- Status: answered
- Asked: 2026-12-08
- Question: AGENTS.md y CLAUDE.md (.gw-new): ¿tomo el cambio de la plantilla (línea de branchCheck en «Comprobar») y subo la marca a v0.10.2? a) sí; b) solo la marca
- Recommendation: a) Tomar la línea de la plantilla: hoy AGENTS.md dice «solo los tests relacionados» pero .claude/gw.json tiene branchCheck: full, así que la línea nueva lo corrige; CLAUDE.md solo sube la marca
- Answer: a
- Answered: 2026-12-08

## Q-57
- Refs:
- Status: answered
- Asked: 2026-12-08
- Question: settings.json: tras el merge quedan dos entradas PreToolUse con review-before-main.sh (la antigua ^mcp__github__(...)$|^Bash$ y la nueva de la plantilla). ¿Quito la antigua? a) sí; b) dejar las dos
- Recommendation: a) Quitar la entrada antigua: la nueva (^mcp__.*github.*__|^Bash$) ya cubre todo lo que cubría y, con las dos, review-before-main.sh correría dos veces en cada Bash
- Answer: a
- Answered: 2026-12-08

## Q-58
- Refs:
- Status: answered
- Asked: 2026-12-08
- Question: core.hooksPath está con ruta absoluta; ¿lo dejo relativo (git config core.hooksPath .githooks)? a) sí; b) no
- Recommendation: a) Sí: es configuración local de git, no del repo, y con la ruta absoluta un worktree corre los ganchos de otra rama
- Answer: a
- Answered: 2026-12-08

## Q-59
- Refs:
- Status: answered
- Asked: 2026-12-08
- Question: La 0.10.2 trae la integración opcional con GVSDealer (petición P-xva4sd): clave gvsd en .claude/gw.json, apagada por defecto, que muestra el Buzón al empezar la sesión. ¿La enciendo aquí? a) sí; b) dejarla apagada
- Recommendation: b) Dejarla apagada por ahora: la CLI gvsd aún no se instala fuera del repo (H6 en curso); se enciende cuando el instalador la ponga en el PATH
- Answer: b
- Answered: 2026-12-08

## Q-60
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: tools/cargo.sh usa el cargo del sistema si está en el PATH, pero el sistema (SteamOS) no tiene enlazador cc: solo funcionaba reutilizando lo que compiló la caja gvade-build (glibc 2.44, el sistema tiene 2.43), y el pre-push del 2026-12-08 falló primero con un binario de test que no arranca y, tras limpiar, con «linker cc not found». ¿Hago que tools/cargo.sh use el cargo del sistema solo si también hay cc, y si no, la caja? a) sí; b) no, se sube quitando ~/.cargo/bin del PATH
- Recommendation: a) Sí: una comprobación de cc en tools/cargo.sh; todo se compila siempre en el mismo sitio y no se mezclan binarios de dos glibc
- Answer: a
- Answered: 2026-12-08

## Q-61
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: Anonimización: a) solo archivos (LICENSE y LICENSE-content.md con 'Galivelop and Zeldris', sin email; quitar el email personal de allowEmails en gw.json) y commits futuros con el email noreply de GitHub; b) además reescribir el historial con git filter-repo y force-push de todas las ramas (rompe PR abiertos, choca con 'merge, nunca rebase' y GitHub conserva refs/pull/* hasta que lo purgue soporte); c) nada
- Recommendation: a
- Answer: a
- Answered: 2026-12-08

## Q-62
- Refs: H6
- Status: answered
- Asked: 2026-12-08
- Question: H6 paso 5: workflow_dispatch solo funciona si release.yml ya está en main (GitHub da 404), así que no se puede probar en la rama. a) añadir a release.yml un disparador push fuera de main con filtro de rutas (release.yml, Cargo.toml de app/, tools/icono.py, tools/version.py, gvsd/ no): construye y prueba los paquetes sin publicar; b) disparador pull_request hacia version/* con ese filtro; c) no probarlo hasta que release.yml llegue a main
- Recommendation: a: los paquetes se prueban antes de llegar a main, que es justo lo que pedía «probarlo con workflow_dispatch»; el filtro de rutas evita gastar minutos de Windows en cada push
- Answer: a
- Answered: 2026-12-08

## Q-63
- Refs: PUB
- Status: answered
- Asked: 2026-12-09
- Question: Commits, PR y releases también se ven en GitHub. ¿En qué idioma van? a) PR y releases en inglés, commits en español; b) todo en inglés, también commits y bitácora (docs.primary en); c) solo README y descripción
- Recommendation: a) en ellos también inglés: títulos y descripciones de PR y notas de release desde ya; los commits siguen en español (cambiarlos obliga a cambiar el idioma de la bitácora y el trailer Siguiente:)
- Answer: a
- Answered: 2026-12-09

## Q-64
- Refs: PUB
- Status: answered
- Asked: 2026-12-09
- Question: README y documentación pública: a) solo inglés; b) inglés primero con sección o archivo en español (public.others es)
- Recommendation: a) solo inglés (public.primary en, sin others): una sola versión que mantener
- Answer: a
- Answered: 2026-12-09

## Q-65
- Refs: PUB
- Status: answered
- Asked: 2026-12-09
- Question: Lo ya publicado: a) solo las notas de la release v0.1.0-a1; b) también los títulos de los PR #1 a #7; c) nada
- Recommendation: a) traducir las notas de la release v0.1.0-a1 al inglés; los títulos de PR ya cerrados se dejan
- Answer: a
- Answered: 2026-12-09

## Q-66
- Refs: PUB
- Status: answered
- Asked: 2026-12-09
- Question: Documentación interna e interfaz de la app: a) siguen en español; b) también pasan a inglés (otra tarea)
- Recommendation: a) la documentación interna (docs/, GLOSSARY.md, AGENTS.md) y la interfaz de la app siguen en español
- Answer: a
- Answered: 2026-12-09

## Q-67
- Refs: H6
- Status: answered
- Asked: 2026-12-10
- Question: Retro H6, P1: ¿la prueba de humo del paquete Linux lanza un hijo a través de AppRun ahora (a) o en la v0.2 (b)?
- Recommendation: ahora: la a2 salió con los hijos rotos y es una tarea corta
- Answer: a
- Answered: 2026-12-10

## Q-68
- Refs: H6
- Status: answered
- Asked: 2026-12-10
- Question: Retro H6, P2: ¿se apunta APP-2 (leves de gvsd-setup y setup.rs) como pendiente de la v0.2?
- Recommendation: sí, a la v0.2
- Answer: sí
- Answered: 2026-12-10

## Q-69
- Refs: PLAN-1.0
- Status: answered
- Asked: 2026-12-10
- Question: Plan 1.0, orden: ¿v0.2 de pulido corta y después funcionalidad (a) o adelantar el pedido de activos a la v0.2 (b)?
- Recommendation: a: v0.2 de pulido corta y después funcionalidad
- Answer: a
- Answered: 2026-12-10

## Q-70
- Refs: PLAN-1.0
- Status: answered
- Asked: 2026-12-10
- Question: Plan 1.0: ¿lanzar una sesión en el repo de destino al llegar una petición (Q-5) se deja para después de la 1.0?
- Recommendation: sí, después de la 1.0
- Answer: ok
- Answered: 2026-12-10

## Q-71
- Refs: PLAN-1.0
- Status: answered
- Asked: 2026-12-10
- Question: Plan 1.0: ¿macOS fuera hasta después de la 1.0?
- Recommendation: sí, fuera hasta después de la 1.0
- Answer: ok
- Answered: 2026-12-10

## Q-72
- Refs: PLAN-1.0
- Status: answered
- Asked: 2026-12-10
- Question: Plan 1.0: ¿se firma el instalador de Windows para la 1.0?
- Recommendation: no firmar para la 1.0: SHA256SUMS y explicar el aviso en la guía
- Answer: ok
- Answered: 2026-12-10

## Q-73
- Refs: PLAN-1.0
- Status: answered
- Asked: 2026-12-10
- Question: Plan 1.0: ¿compromiso de la 1.0 de no romper nunca un repo de datos y migrar siempre los esquemas?
- Recommendation: sí
- Answer: ok
- Answered: 2026-12-10

## Q-74
- Refs: PLAN-1.0
- Status: answered
- Asked: 2026-12-10
- Question: Plan 1.0: ¿falta algo que la persona quiera ver antes de la 1.0 (búsqueda, más usuarios, otra cosa)?
- Recommendation: ninguna recomendación: lo dice la persona
- Answer: listo
- Answered: 2026-12-11

## Q-75
- Refs: SKL-1
- Status: answered
- Asked: 2026-12-10
- Question: Si una skill de gvsd instalada se ha editado a mano, ¿gvsd la actualiza guardando tu versión como SKILL.md.bak (hecho por defecto), o no la toca y da un estado propio?
- Recommendation: sí, guardar copia SKILL.md.bak
- Answer: ok
- Answered: 2026-12-11

## Q-76
- Refs: MARCA-1
- Status: answered
- Asked: 2026-12-11
- Question: En Linux winit no da el tema del sistema, así que la app sale oscura en la Deck. ¿Cómo lo leemos? a) activar mundy como dependencia directa (lee el portal XDG); b) llamar al portal con busctl o gdbus; c) dejar Linux en oscuro
- Recommendation: a) mundy 0.2.3 como dependencia directa (ya está en Cargo.lock por Freya)
- Answer: a
- Answered: 2026-12-11

## Q-77
- Refs: P-wffbca
- Status: answered
- Asked: 2026-12-11
- Question: ¿Aceptas la Petición P-wffbca de galivelop-marketplace (galivelop-product.json en la raíz, dentro de una release estable)? a) sí, con la v0.3.0; b) sí, con una v0.2.1 solo para esto; c) rechazarla
- Recommendation: a) aceptarla y entregarla con la release v0.3.0 (manifiesto propuesto, validado contra su esquema; SHA256SUMS ya se publica)
- Answer: a
- Answered: 2026-12-11

## Q-78
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: Nombre en el glosario: «Aviso» ya es un Canal. ¿La ventana del sistema se llama «Notificación» y el proceso en segundo plano «Vigía»? a) sí; b) otros nombres
- Recommendation: a) «Notificación» (ventana del sistema que enseña la app) y «Vigía» (el proceso sin ventana que vigila el Buzón), al glosario; «aviso de escritorio» deja de usarse
- Answer: a
- Answered: 2026-12-11

## Q-79
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: ¿Quién vigila el Buzón con la app cerrada? a) solo la app abierta; b) la app sigue viva en la bandeja al cerrar la ventana; c) un Vigía sin ventana que arranca al iniciar sesión
- Recommendation: c) un Vigía sin ventana (el mismo binario con --vigia) que arranca al iniciar sesión, sin icono en la bandeja; la ventana solo refresca su vista
- Answer: c
- Answered: 2026-12-11

## Q-80
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: ¿Cada cuánto mira el Vigía el remoto? (5 min por defecto, ajustable, con opción de apagarlo)
- Recommendation: cada 5 min por defecto (ls-remote; fetch solo si cambió), ajustable de 1 a 60 o apagado en Ajustes
- Answer: ok (5 min, ajustable 1-60 o apagado)
- Answered: 2026-12-11

## Q-81
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: ¿Qué provoca una Notificación? (entradas y cambios de acción en el Buzón, agrupadas; sin Acuse automático)
- Recommendation: cada entrada o cambio de acción en el Buzón de cualquier Repo del Repo de datos; varias juntas en una sola Notificación; nunca da Acuse; lo ya notificado, en un archivo local de gvsd home
- Answer: ok
- Answered: 2026-12-11

## Q-82
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: Versión nueva: ¿de dónde se saca y qué hace la app? a) solo avisar con enlace a la Release; b) avisar y, con un botón, descargar, verificar e instalar; c) actualizarse sola
- Recommendation: b) git ls-remote --tags del repo público una vez al día, solo etiquetas estables; Notificación y aviso en la app con botón que descarga el instalador, comprueba SHA256SUMS y lo abre (AppImage: se sustituye y reinicia)
- Answer: b
- Answered: 2026-12-11

## Q-83
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: ¿El Vigía viene encendido al actualizar a la 0.3? a) sí, con interruptor en Ajustes; b) apagado hasta que la persona lo active
- Recommendation: a) encendido por defecto al abrir la 0.3 por primera vez, con interruptor en Ajustes
- Answer: a
- Answered: 2026-12-11

## Q-84
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: Modo Juego de la Deck: las Notificaciones del escritorio no se ven ahí (lo que se comprobará en la Deck). ¿Lo aceptamos como límite de la v0.3?
- Recommendation: sí: en modo Juego no se ven; al volver al Escritorio o abrir la app se ven las novedades; se comprueba en la Deck
- Answer: ok
- Answered: 2026-12-11

## Q-85
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: ¿Qué dice la Notificación? a) Origen y título de cada mensaje (hasta 3, «y N más»); b) solo el número de novedades, sin títulos (por si se ve con la pantalla bloqueada)
- Recommendation: a) Origen y título de cada mensaje, hasta 3, y «y N más»
- Answer: a
- Answered: 2026-12-11

## Q-86
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: Con la ventana abierta: ¿se refresca sola al recibir el foco y cada vuelta, sin hablar con el Vigía, y el Vigía notifica igual?
- Recommendation: sí: la ventana se refresca al recibir el foco y con la misma frecuencia mientras está abierta; el Vigía notifica aunque esté abierta
- Answer: ok
- Answered: 2026-12-11

## Q-87
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: ¿Tareas y orden: APP-3 → VIG-1 → VER-1 → MKT-1, y las comprobaciones a mano de la v0.2 (tema claro, fuentes en Windows) antes de cerrar?
- Recommendation: sí: APP-3 (leves de lanzadores) → VIG-1 (Vigía y Notificación) → VER-1 (versión nueva y botón) → MKT-1 (manifiesto, en el cierre), con las comprobaciones a mano pendientes de la v0.2 antes de cerrar
- Answer: ok
- Answered: 2026-12-11

## Q-88
- Refs: APP-3
- Status: answered
- Asked: 2026-12-11
- Question: Dos dependencias de Rust nuevas: notify-rust (Notificaciones) y ureq con rustls (descargar la Release). ¿Las metemos? La alternativa a ureq es llamar al curl del sistema (lo traen la Deck y Windows 10+)
- Recommendation: sí, ureq + rustls y notify-rust, con versión fijada
- Answer: ok (notify-rust y ureq con rustls)
- Answered: 2026-12-11

## Q-89
- Refs: V0.4
- Status: answered
- Asked: 2026-12-13
- Question: ¿Dónde viven los miembros y sus permisos?
- Recommendation: En el Repo de datos, un archivo versionado (p. ej. members/<correo-normalizado>.json, gvsd.member/1) que se cambia con eventos como todo lo demás; sin servidor ni cuentas propias
- Answer: ok según la recomendación
- Answered: 2026-12-13

## Q-90
- Refs: V0.4
- Status: answered
- Asked: 2026-12-13
- Question: ¿Cómo se identifica la persona que actúa en cada evento?
- Recommendation: El correo de git (user.email) de quien escribe el evento; se guarda en actor.email. Se apunta lo que dice git, igual que con actor.person: no es identidad verificada
- Answer: ok según la recomendación
- Answered: 2026-12-13

## Q-91
- Refs: V0.4
- Status: answered
- Asked: 2026-12-13
- Question: ¿Qué forma tienen los permisos por correo?
- Recommendation: Dos listas por correo: receives (Repos cuyas Peticiones y Avisos ve) y sends (pares «desde Repo → a Repo» que puede enviar); un comodín «org/*» para los miembros de la organización
- Answer: ok según la recomendación
- Answered: 2026-12-13

## Q-92
- Refs: V0.4
- Status: answered
- Asked: 2026-12-13
- Question: ¿Qué pasa con lo que un correo no puede ver o hacer?
- Recommendation: Lo que no se permite se oculta en lectura (inbox, app) y se rechaza en escritura con un código claro (not_permitted); gvsd check informa del evento ajeno a los permisos; sin cifrado, según lo aceptado
- Answer: ok según la recomendación
- Answered: 2026-12-13

## Q-93
- Refs: V0.4
- Status: answered
- Asked: 2026-12-13
- Question: ¿Quién puede cambiar los permisos?
- Recommendation: Quien administra el equipo es el correo con permiso admin en members; solo ese puede cambiar permisos; el primero es quien hace gvsd init
- Answer: ok según la recomendación
- Answered: 2026-12-13

## Q-94
- Refs: V0.4
- Status: answered
- Asked: 2026-12-13
- Question: ¿Qué cambia en la app y en el aviso sin abrir sesión?
- Recommendation: Sin cambio en la app de escritorio salvo mostrar la persona en cada evento y filtrar por permisos; el aviso sin abrir sesión ya lo da el Vigía de la v0.3
- Answer: ok según la recomendación
- Answered: 2026-12-13

## Q-95
- Refs: V0.4
- Status: answered
- Asked: 2026-12-13
- Question: ¿Entran MARCA-3 y VIG-2 en la v0.4?
- Recommendation: Sí, entran MARCA-3 y VIG-2 como tareas aparte, antes de las de Equipos, para cerrar lo ya pedido
- Answer: ok según la recomendación
- Answered: 2026-12-13

## Q-96
- Refs:
- Status: answered
- Asked: 2026-12-13
- Question: Revisión EQP-1..3, medio 2: la app y el Vigía lanzan la CLI fuera del checkout y solo leen el user.email global (con correo solo local: no_email en cada ronda). ¿Cómo se arregla? a) la CLI lee el correo del clon del Repo de datos con git -C (cae al global) y NO_EMAIL_HELP dice --global [recomendado]; b) solo cambiar el texto de ayuda a --global; c) la app pasa el correo explícito.
- Answer: a
- Answered: 2026-12-13

## Q-97
- Refs:
- Status: answered
- Asked: 2026-12-13
- Question: Revisión EQP-1..3, medio 6: con permisos activos, repo add, nombres cortos y subscribe no exigen ser Miembro (repos/ no lleva actor). ¿Qué hacemos? a) exigir Miembro (admin, o receives/sends sobre ese Repo) y dar not_permitted/no_email [recomendado]; b) dejar repos/ fuera de los permisos en v0.4 y escribirlo en v0.4.md.
- Answer: a
- Answered: 2026-12-13

## Q-98
- Refs:
- Status: answered
- Asked: 2026-12-14
- Question: P-r0td7b sigue bloqueada (gart no ha cambiado la descripción de grun; tarea gart-H21). ¿Qué hago mientras? a) barrido de leves (pushInsteadOf en el Repo de datos, unlink de candados, rutas /tmp predecibles en tests, leves de EQP-4); b) cerrar y publicar ya la v0.5.0; c) parar hasta que gart entregue
- Recommendation: a: barrido de leves; es trabajo útil sin depender de gart y engorda la v0.5, que hoy solo lleva EQP-4 y GART-1
- Answer: a
- Answered: 2026-12-14

## Q-99
- Refs:
- Status: answered
- Asked: 2026-12-15
- Question: v0.5, dónde viven los archivos de una Entrega de activos: a) en el Repo Destino, en el commit entregado, y el Repo de datos guarda solo ruta, tamaño y sha256; b) copiados dentro del Repo de datos; c) en una release de GitHub del Destino
- Recommendation: a: hoy ya están ahí; el Repo de datos lo clona todo el mundo entero y git no olvida los binarios
- Answer: a
- Answered: 2026-12-15

## Q-100
- Refs:
- Status: answered
- Asked: 2026-12-15
- Question: v0.5, Canal o tipo: a) seguir con la Petición de tipo activo y ampliarla; b) un Canal nuevo con su propio ciclo
- Recommendation: a: ya se usa así en Peticiones reales; un Canal nuevo repetiría el mismo ciclo
- Answer: a
- Answered: 2026-12-15

## Q-101
- Refs:
- Status: answered
- Asked: 2026-12-15
- Question: v0.5, piezas: a) la Petición puede llevar una lista opcional de piezas (clave, descripción, formato, medidas, ruta final) y cada archivo entregado dice de qué pieza es y si es candidata; b) solo la Entrega lleva lista de archivos y la Petición sigue siendo texto libre
- Recommendation: a: la lista es opcional y permite comprobar que no falta ninguna pieza; el texto libre sigue valiendo
- Answer: a
- Answered: 2026-12-15

## Q-102
- Refs:
- Status: answered
- Asked: 2026-12-15
- Question: v0.5, parciales y repeticiones: a) una sola Entrega completa, el avance se cuenta en el Hilo, y el Origen puede devolverla con un motivo (vuelve a aceptada); b) lo mismo y además Entregas parciales por pieza; c) sin devolución, se abre otra Petición
- Recommendation: a: cubre las repeticiones, que hoy no tienen salida, sin complicar los estados con entregas a medias
- Answer: a
- Answered: 2026-12-15

## Q-103
- Refs:
- Status: answered
- Asked: 2026-12-15
- Question: v0.5, recibir los archivos: a) orden gvsd fetch, que los trae al checkout del Origen y comprueba el sha256, y la app solo enseña la lista; b) además un botón de descarga en la app; c) solo la lista, y se copian a mano
- Recommendation: a: basta una orden para que el agente del Origen reciba los archivos comprobados; el botón puede venir después
- Answer: a
- Answered: 2026-12-15

## Q-104
- Refs:
- Status: answered
- Asked: 2026-12-16
- Question: v0.6, forma: a) un Canal nuevo, un solo mensaje del dueño del contrato a todos sus consumidores, con un estado por consumidor; b) una Petición por consumidor, creadas de golpe y enlazadas entre sí; c) ampliar el Anuncio, sin respuesta de nadie
- Recommendation: a: es un solo mensaje con una sola discusión, y se ve de un vistazo quién falta; con b hay que repetir el texto y reunir las respuestas a mano
- Answer: a
- Answered: 2026-12-17

## Q-105
- Refs:
- Status: answered
- Asked: 2026-12-16
- Question: v0.6, quién consume: a) cada Repo declara en el Repo de datos los contratos que consume, y una orden los busca en su checkout y propone la lista para confirmarla; b) solo la búsqueda automática, sin declarar nada; c) el dueño escribe los destinatarios a mano en cada Propuesta
- Recommendation: a: es lo único que cubre las constantes en el código y las lecturas de --json; la búsqueda evita depender de la memoria
- Answer: a
- Answered: 2026-12-17

## Q-106
- Refs:
- Status: answered
- Asked: 2026-12-16
- Question: v0.6, qué se espera de cada consumidor: a) dos respuestas: antes del cambio, conforme u objeción con motivo, y después de publicarlo, adaptado; b) solo la de antes; c) solo la de después
- Recommendation: a: son los dos fallos vistos: avisar tarde y copias que se quedan atrás sin que nadie lo note
- Answer: a
- Answered: 2026-12-17

## Q-107
- Refs:
- Status: answered
- Asked: 2026-12-16
- Question: v0.6, qué contratos: a) solo los que tienen identificador de gart (grun.lock/1, gvsd.inbox/1), y lo demás sigue como Petición de tipo contrato; b) también contratos con nombre libre (una variable de entorno, una orden de la CLI)
- Recommendation: a: un identificador exacto permite saber quién es el dueño y quién consume; lo demás ya funciona como Petición
- Answer: a
- Answered: 2026-12-17

## Q-108
- Refs:
- Status: answered
- Asked: 2026-12-17
- Question: v0.6, nombre del Canal nuevo: a) Cambio de contrato; b) Propuesta de contrato; c) otro
- Recommendation: a: Cambio de contrato; «Propuesta» ya es del canal del flujo, y el Tipo de petición contrato (un consumidor pide al dueño que cambie algo) sigue igual
- Answer: a
- Answered: 2026-12-17

## Q-109
- Refs:
- Status: answered
- Asked: 2026-12-17
- Question: v0.6, qué lleva el mensaje: a) el identificador de ahora y el nuevo (grun.lock/1 a grun.lock/2, o el mismo si es compatible), qué cambia y el commit del remoto del dueño con el borrador del esquema; b) además, una copia del esquema dentro del Repo de datos; c) solo texto
- Recommendation: a: cada repo tiene el esquema en su remoto y el Repo de datos sigue llevando solo mensajes (ADR 0007)
- Answer: a
- Answered: 2026-12-17

## Q-110
- Refs:
- Status: answered
- Asked: 2026-12-17
- Question: v0.6, cambios compatibles (un campo opcional nuevo): a) solo piden adaptado después de publicar; los que rompen piden las dos respuestas; b) todos piden las dos; c) los compatibles no piden nada
- Recommendation: a: si es compatible nadie tiene que opinar antes, pero una copia vieja sigue siendo una copia vieja
- Answer: a
- Answered: 2026-12-17

## Q-111
- Refs:
- Status: answered
- Asked: 2026-12-17
- Question: v0.6, quién responde en el consumidor: a) conforme u objeción lo decide la persona, con lo que el agente haya mirado en el código; adaptado lo apunta el agente con un commit comprobado en el remoto; b) todo el agente; c) todo la persona
- Recommendation: a: como las Peticiones (Q-4): la persona decide, el agente prepara; adaptado es un hecho comprobable
- Answer: a
- Answered: 2026-12-17

## Q-112
- Refs:
- Status: answered
- Asked: 2026-12-17
- Question: v0.6, una objeción: a) no bloquea, pero gvsd no deja marcar el cambio como publicado hasta que el dueño la conteste, y seguir adelante con ella lo decide la persona con un motivo; b) bloquea hasta que el consumidor la retire; c) es solo informativa
- Recommendation: a: no para al dueño por un consumidor olvidado, y no deja pasar una objeción sin contestar
- Answer: a
- Answered: 2026-12-17

## Q-113
- Refs:
- Status: answered
- Asked: 2026-12-17
- Question: v0.6, un consumidor que no contesta: a) sin plazo; al publicar, gvsd enseña quién falta y pide confirmarlo; b) con una fecha límite en el mensaje; c) bloquea hasta que conteste
- Recommendation: a: la lista de quién falta ya avisa; un plazo solo añade fechas que vigilar
- Answer: a
- Answered: 2026-12-17

## Q-114
- Refs:
- Status: answered
- Asked: 2026-12-17
- Question: v0.6, la app: a) el cambio sale en el Buzón con Conforme y Objetar, y su detalle enseña el estado de cada consumidor; crear y declarar, solo con la CLI; b) además crear cambios y declarar consumos desde la app; c) nada en la app
- Recommendation: a: es donde ya decides las Peticiones; crear un cambio pide leer código y lo hace el agente
- Answer: a
- Answered: 2026-12-17

## Q-115
- Refs:
- Status: answered
- Asked: 2026-12-17
- Question: v0.6, caso real que cierra la versión: a) un cambio de grun.lock/1 (dueño galivelop-runtime; lo usan hoy voice-generator y worlds), con la versión para Windows como candidato si runtime la confirma; b) un cambio de gvsd.inbox/1, que es nuestro y solo lo lee el flujo; c) una prueba declarada
- Recommendation: a: son consumidores de dos clases (copia en voice-generator, constante propia en worlds), justo lo que hoy no se ve
- Answer: a
- Answered: 2026-12-17

## Q-116
- Refs: CTR-3
- Status: answered
- Asked: 2026-12-19
- Question: Retro v0.6, G1: ¿partir los encargos a gw-worker de más de ~50 llamadas o más de un módulo?
- Recommendation: a) sí: nota en .claude/gw/gw-orchestrate-dealer.md
- Answer: a
- Answered: 2026-12-19

## Q-117
- Refs: CTR-3
- Status: answered
- Asked: 2026-12-19
- Question: Retro v0.6, G2: ¿orquestar la implementación de un diseño cerrado desde sonnet medium, opus solo para diseño?
- Recommendation: a) sí: la v0.7 se implementa con la sesión en sonnet medium
- Answer: a
- Answered: 2026-12-19

## Q-118
- Refs: CTR-3
- Status: answered
- Asked: 2026-12-19
- Question: Retro v0.6, G3: ¿apuntar en Costes conocidos esperar procesos con Monitor o notificación, no sondeando?
- Recommendation: a) sí: nota en .claude/gw/gw-opt-tokens.md
- Answer: a
- Answered: 2026-12-19

## Q-119
- Refs: CTR-3
- Status: answered
- Asked: 2026-12-19
- Question: Retro v0.6, R1: ¿tarea CTR-4 para la v0.7 que barra los leves de views.rs?
- Recommendation: a) sí, con los diez leves; b) solo los de tests (16, 20, 23, 94, 125); c) no
- Answer: a
- Answered: 2026-12-19

## Q-120
- Refs: CTR-3
- Status: answered
- Asked: 2026-12-19
- Question: Retro v0.6, R2: ¿llevar al flujo el fallo del guardia de alcance con comodines y palabras sueltas?
- Recommendation: a) sí: queda en «For Galivelop-workflow» para gw-harvest
- Answer: a
- Answered: 2026-12-19

## Q-121
- Refs: V07
- Status: answered
- Asked: 2026-12-20
- Question: V0.7, 1: ¿cómo es el Canal Propuesta al flujo?
- Recommendation: a) Un Canal propio, de un Repo al Repo del flujo; gvsd solo lo transporta y el flujo decide. Lo que harvest.py detecta a mano (skills y scripts editados, retros) se sigue leyendo, pero la idea llega como Propuesta; b) solo un Tipo de petición; c) no hacerlo
- Answer: a
- Answered: 2026-12-20

## Q-122
- Refs: V07
- Status: answered
- Asked: 2026-12-20
- Question: V0.7, 2: ¿qué ciclo sigue una Propuesta?
- Recommendation: a) Respuesta del flujo: aceptada, rechazada o aplazada, con motivo, y después «aplicada» con la versión del flujo que la trae; la Propuesta no pide Entrega
- Answer: a
- Answered: 2026-12-20

## Q-123
- Refs: V07
- Status: answered
- Asked: 2026-12-20
- Question: V0.7, 3: ¿quién la escribe y cuándo?
- Recommendation: a) Sí: la escribe el agente del Repo con gvsd propose (texto, Repos afectados y, si hay, commit con el cambio) desde su retro; nunca sale sola
- Answer: a
- Answered: 2026-12-20

## Q-124
- Refs: V07
- Status: answered
- Asked: 2026-12-20
- Question: V0.7, 4: ¿cómo se modela la Consulta a otro Repo?
- Recommendation: a) Tipo de petición nuevo «consulta» de la Petición (sin Canal nuevo): el Destino responde con texto en la Entrega, sin archivos; la responde el agente de la sesión de ese Repo, no una sesión lanzada (Q-5)
- Answer: a
- Answered: 2026-12-20

## Q-125
- Refs: V07
- Status: answered
- Asked: 2026-12-20
- Question: V0.7, 5: ¿qué lleva una Consulta y cómo se contesta?
- Recommendation: a) Sí: la Consulta lleva la pregunta, rutas o commit que la acotan y un plazo opcional; la respuesta cita rutas del Destino, solo lectura
- Answer: a
- Answered: 2026-12-20

## Q-126
- Refs: V07
- Status: answered
- Asked: 2026-12-20
- Question: V0.7, 6: ¿cómo se retira harvest.py y qué hace la app?
- Recommendation: a) Retirar harvest.py es trabajo del repo del flujo: se le pide con una Petición desde aquí y la v0.7 cierra al entregarla; la app muestra ambos en el Buzón y crear solo con la CLI
- Answer: a
- Answered: 2026-12-20

## Q-127
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Petición P-91m9e7 (de galivelop-social-manage): los AppImage de todas las apps en ~/Desktop/galivelop-apps/, con el logo o monograma como icono. ¿a) la acepto, b) la rechazo?
- Recommendation: a) Aceptar: tarea corta, anotar la regla de ~/Desktop/galivelop-apps/ en la documentación del instalador y comprobar que el AppImage lleva el monograma GVSD
- Answer: a
- Answered: 2026-12-21

## Q-128
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Roadmap 1.0: ¿cuántas versiones? a) 0.8, 0.9, 0.10, 0.11, 1.0.0-rc y 1.0.0 (borrador), b) todo en 0.8 y 0.9, c) otra
- Recommendation: a) Versiones pequeñas con su «cierra cuando»: 0.8 Nada se queda parado, 0.9 La app escribe, 0.10 Integraciones, 0.11 Solidez, 1.0.0-rc, 1.0.0
- Answer: a
- Answered: 2026-12-21

## Q-129
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Roadmap 1.0: ¿qué ideas nuevas entran antes de la 1.0? (varias) a) inbox --all, b) plazos vencidos y mensajes parados, c) «bloqueada por» entre mensajes, d) gvsd doctor, e) crear mensajes desde la app, f) búsqueda y filtros en el Buzón, g) plantillas de Petición, h) panel de métricas entre Repos
- Recommendation: a, b, c, d, e, f: g (plantillas) y h (métricas) después de la 1.0
- Answer: a b c d e f (g y h después de la 1.0)
- Answered: 2026-12-21

## Q-130
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Roadmap 1.0: paneles del ADE y GVTerm: a) antes de la 1.0, b) después; antes solo se congela gvsd.inbox/1
- Recommendation: b) Antes de la 1.0 solo se congela gvsd.inbox/1; los paneles dependen de otros repos y no deben retrasar el cierre
- Answer: b
- Answered: 2026-12-21

## Q-131
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Roadmap 1.0: los ~70 leves de docs/records/pending.md: a) barrido dedicado en la 0.11, b) cada versión cierra los de los módulos que toca y la 0.11 el resto
- Recommendation: b) Cada versión cierra los leves de los módulos que toca; la 0.11 barre el resto
- Answer: b
- Answered: 2026-12-21

## Q-132
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Roadmap 1.0: ¿candidata 1.0.0-rc para el mes de uso? a) sí, cada fallo da otra rc, b) no, el mes de uso sobre la 0.11
- Recommendation: a) Sí: el mes de uso sobre 1.0.0-rc.N; cada fallo da otra rc; la 1.0.0 = la última rc sin cambios de código
- Answer: a
- Answered: 2026-12-21

## Q-133
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Roadmap 1.0: lanzar sesión en el Repo Destino al llegar una Petición (Q-5): a) después de la 1.0, b) antes, mínima (la app prepara el encargo y abre la terminal en el Repo)
- Recommendation: a) Después de la 1.0: es lo más arriesgado y no hace falta para cerrar la beta
- Answer: a
- Answered: 2026-12-21

## Q-134
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Roadmap 1.0: ¿falta algo? Lo que más moleste hoy al usar GVSDealer
- Recommendation: Lo que más moleste hoy al usar GVSDealer, aunque no esté en la lista
- Answer: nada más por ahora
- Answered: 2026-12-21

## Q-135
- Refs:
- Status: answered
- Asked: 2026-12-22
- Question: v0.8, inbox --all: ¿qué devuelve? a) documento nuevo gvsd.inboxes/1 con un gvsd.inbox/1 por Repo del Repo de datos, solo lectura (sin --ack), b) gvsd.inbox/1 ampliado con una lista de Repos, c) otra
- Recommendation: a) Un solo proceso y un fetch del Repo de datos; las etiquetas de los Repos esperados, en paralelo; gvsd.inbox/1 no cambia y el Vigía y la app pasan a gvsd.inboxes/1
- Answer: a
- Answered: 2026-12-22

## Q-136
- Refs:
- Status: answered
- Asked: 2026-12-22
- Question: v0.8, plazo: a) --deadline en toda Petición y gvsd deadline <id> <fecha> del Origen para cambiarlo, b) solo al crear, sin cambiarlo, c) también lo propone el Destino
- Recommendation: a) Plazo opcional en toda Petición (hoy solo en Consultas); lo pone y lo cambia el Origen con un evento; vence el día siguiente a la fecha si la Petición no está entregada ni es final
- Answer: a
- Answered: 2026-12-22

## Q-137
- Refs:
- Status: answered
- Asked: 2026-12-22
- Question: v0.8, mensaje sin moverse: ¿cuántos días y dónde se ajusta? a) 7 por defecto, uno por Repo de datos, b) 7 fijo, c) en los ajustes de cada máquina
- Recommendation: a) 7 días por defecto, un valor por Repo de datos (lo comparte el equipo); cuenta desde el último evento que le concierne y solo en estados donde alguien tiene que actuar (no en espera ni finales)
- Answer: a
- Answered: 2026-12-22

## Q-138
- Refs:
- Status: answered
- Asked: 2026-12-22
- Question: v0.8, nombre en el glosario para «plazo vencido o N días sin moverse»: a) Retraso, b) Atasco, c) otro
- Recommendation: a) Retraso: plazo vencido o sin moverse; Aviso ya es un Canal y Notificación es la ventana del sistema, así que hace falta otra palabra
- Answer: a
- Answered: 2026-12-22

## Q-139
- Refs:
- Status: answered
- Asked: 2026-12-22
- Question: v0.8, «bloqueada por»: a) Espera de mensaje (gvsd wait P-x P-y pone P-x en espera hasta que P-y esté entregada), b) solo un enlace informativo sin cambiar el estado, c) otra
- Recommendation: a) Espera de mensaje, hermana de la Espera de versión: reutiliza el estado en espera y la orden wait; se cumple cuando el otro mensaje está entregado o cerrado; si se retira o se rechaza, la Petición sale de la espera con el motivo en el Buzón
- Answer: a
- Answered: 2026-12-22

## Q-140
- Refs:
- Status: answered
- Asked: 2026-12-22
- Question: v0.8, ¿desde qué estados se puede poner una Espera? a) abierta, vista y aceptada, las dos Esperas, b) solo abierta, como hoy, c) otra
- Recommendation: a) Desde abierta, vista y aceptada (el caso real, P-r0td7b, ya estaba aceptada), también la Espera de versión; la pone el Destino o el Origen
- Answer: a
- Answered: 2026-12-22

## Q-141
- Refs:
- Status: answered
- Asked: 2026-12-22
- Question: v0.8, gvsd doctor: a) CLI con --json y la app lo enseña, b) solo texto en la CLI, c) otra
- Recommendation: a) gvsd doctor con --json (gvsd.doctor/1): Python, la CLI en el PATH y cuál, la copia de la CLI de la app, el Repo de datos y su remoto, permiso de subida (push --dry-run), la persona en members/, el Repo que actúa y las skills; cada fallo con la orden que lo arregla; la app lo enseña en Ajustes
- Answer: a
- Answered: 2026-12-22

## Q-142
- Refs:
- Status: answered
- Asked: 2026-12-22
- Question: v0.8, el Vigía y los Retrasos: a) Notificación al entrar en Retraso, una vez por mensaje y tipo, b) ninguna, solo en el Buzón, c) otra
- Recommendation: a) Una Notificación cuando un mensaje entra en Retraso, una sola vez por mensaje y tipo, agrupada con las demás de la ronda
- Answer: a
- Answered: 2026-12-22

## Q-143
- Refs: ALL-1
- Status: answered
- Asked: 2026-12-22
- Question: ¿Debe GVSD_HOME mover también el cerrojo, el estado y el registro del Vigía? a) no, siguen en la carpeta de configuración de la app, b) sí, van con GVSD_HOME
- Recommendation: a) Dejarlos en la carpeta de configuración de la app, como se decidió en la v0.3
- Answer: a
- Answered: 2026-12-30

## Q-144
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: Mensajes con contexto (tipos, prioridad, referencias): ¿en qué versión? a) una 0.9 propia, tras la 0.8 y antes de «La app escribe», que pasa a 0.10 (las siguientes se corren una), b) dentro de la 0.8, c) después de «La app escribe»
- Recommendation: a) El formulario de la app nace ya con estos campos y gvsd.inbox/1 se congela después; la 0.8 no crece
- Answer: a
- Answered: 2026-12-30

## Q-145
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: ¿Qué Tipos de petición se añaden? a) error, cambio y contenido, b) solo error, c) ninguno: basta con actualizar gvsd, d) otra lista
- Recommendation: a) error, cambio (código o configuración) y contenido (textos, documentación, web): cubren casi todo lo que hoy va como otro y no es del flujo
- Answer: a
- Answered: 2026-12-30

## Q-146
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: ¿Los Avisos llevan tipo? a) sí, obligatorio: norma, reparto, material, version, info, b) sí, opcional, c) no
- Recommendation: a) Hoy 254 Avisos se leen todos iguales; así se distingue una norma que hay que cumplir de una simple información
- Answer: a
- Answered: 2026-12-30

## Q-147
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: ¿Cada Repo declara sus propias Áreas, con lo que debe traer un pedido? a) sí, opcionales, y gvsd send enseña lo que pide el Destino, b) Áreas sin ese texto, c) solo tipos comunes
- Recommendation: a) Es lo que adapta los mensajes a cada Repo; recupera una versión mínima de las plantillas que Q-129 dejó para después de la 1.0
- Answer: a
- Answered: 2026-12-30

## Q-148
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: Prioridad: a) alta, normal y baja, la pone y la cambia el Origen, y alta exige un motivo, b) igual sin motivo, c) cuatro niveles con urgente, d) un número de orden
- Recommendation: a) Tres niveles; el motivo evita que todo acabe en alta; la fecha ya la da el Plazo de la 0.8
- Answer: a
- Answered: 2026-12-30

## Q-149
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: Contenido relacionado (Referencias): a) mensaje, archivo de un Repo en un commit, enlace web y ruta de una máquina, con para qué sirve, sin copiar archivos, b) lo mismo y además adjuntar archivos pequeños al Repo de datos, c) solo enlaces web y mensajes
- Recommendation: a) Cubre lo que ya se cita en prosa y respeta el ADR 0007; la ruta de una máquina se marca como no accesible desde otras
- Answer: a
- Answered: 2026-12-30

## Q-150
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: Mandar lo mismo a varios Repos (Tanda): a) una orden para varios Destinos, un mensaje por Destino con su estado, agrupados en listas y app, b) un solo mensaje con muchos Destinos, c) dejarlo fuera
- Recommendation: a) 14 títulos suman 161 de los 254 Avisos; agruparlos no cambia el ciclo de ningún mensaje
- Answer: a
- Answered: 2026-12-30

## Q-151
- Refs: mensajes-con-contexto
- Status: answered
- Asked: 2026-12-30
- Question: Responder a un Aviso: a) sí, con Hilo como una Petición, y un Aviso puede sustituir a otro anterior, que queda retirado, b) solo sustituir, sin Hilo, c) dejarlo como está
- Recommendation: a) hoy un Aviso solo admite Acuse y retirada, y por eso las respuestas salen como Avisos nuevos
- Answer: a
- Answered: 2026-12-30

## Q-152
- Refs: mensajes-con-contexto
- Status: answered
- Asked: 2026-12-30
- Question: Preguntas dentro de un Hilo: a) una respuesta puede marcarse como pregunta, sale en el Buzón de quien debe contestar y no se puede cerrar la Petición hasta que se conteste o se retire la pregunta, b) igual, pero al cerrar solo avisa, c) nada
- Recommendation: a) se perdieron preguntas en al menos ocho hilos, y varias Peticiones se cerraron con alguna abierta
- Answer: a
- Answered: 2026-12-30

## Q-153
- Refs: mensajes-con-contexto
- Status: answered
- Asked: 2026-12-30
- Question: Cambiar un pedido ya enviado (título, texto, fecha, qué se entrega): a) el Origen lo modifica, gvsd enseña la versión vigente y lo anterior, y el Destino da otro Acuse; la Aceptación sigue y el Destino te pregunta solo si el trabajo crece, b) igual, pero toda modificación pide tu Aceptación otra vez, c) retirar y volver a pedir
- Recommendation: a) conserva la Aceptación y evita reconstruir el pedido leyendo el Hilo
- Answer: a
- Answered: 2026-12-30

## Q-154
- Refs: mensajes-con-contexto
- Status: answered
- Asked: 2026-12-30
- Question: Mensajes parados: a) avisar al Origen y a ti, en la app y con el Vigía, tras 3 días sin Acuse, 7 días aceptada sin movimiento o 3 días entregada sin cerrar, y tras 1 día si es de prioridad alta, b) solo enseñarlos en la app, sin notificación, c) nada
- Recommendation: a) hay Peticiones de 22 días sin que nadie las haya visto
- Answer: a
- Answered: 2026-12-30

## Q-155
- Refs: mensajes-con-contexto
- Status: answered
- Asked: 2026-12-30
- Question: Avisos de tipo norma: a) lista de normas vigentes que un Repo nuevo recibe al darse de alta, y cada Repo contesta «aplicada» o «no me toca», b) la lista, con el Acuse de siempre, c) un Aviso más
- Recommendation: a) las tres reglas para todos siguen sin ver en la mayoría de los Repos, y un Repo nuevo no recibe las anteriores
- Answer: a
- Answered: 2026-12-30

## Q-156
- Refs: mensajes-con-contexto
- Status: answered
- Asked: 2026-12-30
- Question: Texto al entregar y cerrar: a) obligatorio, al entregar qué se hizo y qué falta, y al cerrar qué se comprobó, b) obligatorio solo al entregar, c) opcional como hoy
- Recommendation: a) habría evitado que la AppImage se diera por entregada sin estar en su carpeta
- Answer: a
- Answered: 2026-12-30

## Q-157
- Refs: mensajes-con-contexto
- Status: answered
- Asked: 2026-12-30
- Question: Orden del Buzón: a) Prioridad, luego Plazo y luego antigüedad, y solo el Origen cambia la Prioridad, b) igual, pero el Destino puede poner otra para su cola, c) por fecha como hoy
- Recommendation: a) la Prioridad es del Origen; el Destino que no pueda cumplirla lo dice en el Hilo
- Answer: a
- Answered: 2026-12-30

## Q-158
- Refs: mensajes-con-contexto
- Status: answered
- Asked: 2026-12-30
- Question: Tamaño de la versión: a) una 0.9 en dos bloques, primero tipos, Prioridad, Referencias y responder a Avisos, después preguntas, modificar pedidos, mensajes parados y normas; Áreas y Tanda al final, y si se alarga pasan a la 0.10, b) dos versiones desde el principio, c) solo lo de la primera ronda
- Recommendation: a) lo que pediste primero sale antes y los dos bloques comparten los eventos nuevos
- Answer: a
- Answered: 2026-12-30

## Q-159
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: ¿Qué Prioridad interrumpe a un agente? a) un cuarto nivel, urgente, a mano y con motivo, solo ese, b) alta, c) ninguna
- Recommendation: a) Si todo lo alto interrumpiera, los agentes no acabarían nada
- Answer: a
- Answered: 2026-12-30

## Q-160
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: ¿Qué hace el agente al recibir algo urgente? a) llega a un punto seguro, guarda, da el Acuse y pregunta a la persona si acepta, b) lo deja todo y empieza, c) solo lo enseña
- Recommendation: a) No deja nada a medias ni acepta por su cuenta
- Answer: a
- Answered: 2026-12-30

## Q-161
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: ¿Cómo sube la Prioridad con el Plazo? a) baja a normal a 7 días y todo a alta a 3, nunca sola a urgente, calculada al leer, b) otros días, c) no sube
- Recommendation: a) Se ve como «alta (por fecha)» sin perder la original; sin Plazo o ya entregada no sube
- Answer: a
- Answered: 2026-12-30

## Q-162
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: ¿La Interrupción vale también para sesiones abiertas y paradas? a) sí, si la prueba sale bien, b) no
- Recommendation: a) Si falla, quedan el inicio de sesión, entre pasos y la Notificación
- Answer: a
- Answered: 2026-12-30

## Q-163
- Refs:
- Status: answered
- Asked: 2026-12-30
- Question: ¿En qué versión? a) la 0.9, niveles y subida por fecha en el bloque 1 e Interrupción en el 2, con una Petición al flujo para los ganchos, b) más adelante
- Recommendation: a) La Prioridad ya es de la 0.9; los ganchos los pone el flujo
- Answer: a
- Answered: 2026-12-30

## Q-164
- Refs: ESP-1
- Status: answered
- Asked: 2027-01-02
- Question: ¿Se puede quitar una Espera ya puesta?
- Recommendation: a) Sí: añadir gvsd wait P-x --clear (quien puede poner la Espera puede quitarla). Hoy solo se puede cambiar por otra, y una Espera puesta por error deja la Petición parada hasta que se cumpla.
- Answer: a
- Answered: 2027-01-02

## Q-165
- Refs: ESP-1
- Status: answered
- Asked: 2027-01-02
- Question: Si la Entrega del mensaje esperado se devuelve, ¿la Petición que lo esperaba vuelve a estar en espera?
- Recommendation: a) Sí: la Petición vuelve a estar en espera, porque lo que esperaba ya no vale. b) No: una vez cumplida, no vuelve.
- Answer: a
- Answered: 2027-01-02
