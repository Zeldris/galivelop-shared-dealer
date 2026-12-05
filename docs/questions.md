# Questions

Questions for the user, one entry each; `python3 .claude/gw/scripts/questions.py` reads and rewrites this
file (format: header of scripts/questions.py). Answer by number: `questions.py answer "5. a, 6. ok"`.

## Q-1
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿Una Petición es la unidad del dominio, con este ciclo de vida?
- Recommendation: Sí: una Petición va de un repo a otro, tiene tipo, hilo de mensajes y ciclo abierta → vista (acuse) → aceptada/rechazada → entregada (con commit, versión o archivo) → cerrada; copia el ciclo gdev → GVE que funcionó

## Q-2
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿Los canales se separan por clase de mensaje (Petición, Aviso, Anuncio, Propuesta al flujo) y la coordinación de la máquina queda fuera?
- Recommendation: Sí: canales por clase de mensaje, nunca mezclados: Petición (pide algo y espera entrega), Aviso (informa, solo pide acuse), Anuncio (difusión a los suscritos: versión publicada, contrato cambiado), Propuesta al flujo (sustituye a harvest.py). La coordinación de la máquina queda fuera: es de galivelop-runtime

## Q-3
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿Dónde viven las peticiones: repo git de datos aparte, frente a issues de GitHub, archivos en cada repo o una base local?
- Recommendation: Sí: almacén propio en un repo git de datos aparte (privado), un archivo JSON por petición con esquema gart en namespace propio; la CLI hace commit y push. Funciona en local y en sesiones en la nube, deja historia y no escribe nunca en el repo destino

## Q-4
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿Quién envía, quién da el acuse y quién acepta?
- Recommendation: Sí: el agente del repo que pide crea y envía la petición sin preguntar (se acaba el «¿abro issue o te lo paso?»); el agente del destino da el acuse al empezar sesión; aceptar o rechazar lo decide la persona (vista o pregunta numerada)

## Q-5
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿La entrega es por tirón (el buzón se enseña al empezar sesión) y sin lanzar sesiones en otros repos en la v0.1?
- Recommendation: Sí: entrega por tirón: el gancho de inicio de cada sesión enseña su buzón (peticiones y avisos nuevos); el dealer no lanza sesiones en otros repos en la v0.1 (queda como opción posterior)

## Q-6
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿Qué repos entran y cómo se identifica un repo?
- Recommendation: Sí: la identidad del repo es su remoto owner/nombre; copias y worktrees (WMF-gve, WMF-imagenes…) cuentan como el mismo repo. Entran los repos galivelop-*, Portal, WMF e Instalador; fuera VeriNews_AI, Labs-Log-Detective, Zeldris y GVW-Presentation

## Q-7
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿Qué entra en la v0.1 y qué funcionalidades de comunicación quedan para después?
- Recommendation: Sí: v0.1 = Petición + Aviso + Anuncio de versión con desbloqueo automático (una petición «espera a X ≥ v» se reabre sola al publicarse). Después: pedidos de activos con entrega de archivos (Portal → gimg), propuestas de cambio de contrato con consumidores afectados, propuestas al flujo, consultas

## Q-8
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿Nombre del producto, de la orden y del namespace?
- Recommendation: Sí: producto GVDeal (como GVTerm, GVADE), orden y paquete gdeal, namespace de esquemas gdeal; el repo sigue siendo galivelop-shared-dealer

## Q-9
- Refs: F1
- Status: open
- Asked: 2026-12-05
- Question: ¿Cómo se engancha al flujo Galivelop-workflow?
- Recommendation: Sí: el cambio que necesita el flujo (clave opcional en .claude/gw.json y que session-start enseñe el buzón si gdeal está instalado) será la primera petición enviada por el propio dealer
