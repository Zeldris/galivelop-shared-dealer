# Mensajes con contexto: tipos, prioridad y referencias

**Estado:** decidido el 2026-12-30 (Q-144 a Q-163 de [`docs/questions.md`](../questions.md), todo lo recomendado); falta partirlo en
tareas. Pedida por la persona el
2026-12-30: clasificar mejor los mensajes para el conjunto y para cada Repo, darles prioridad y poder añadirles
contenido relacionado. Usa los términos de [`GLOSSARY.md`](../../GLOSSARY.md); los nuevos entran allí al decidirse.

## Punto de partida

Medido sobre el Repo de datos el 2026-12-30: 32 Repos y 514 mensajes (253 Peticiones, 254 Avisos y 7 Anuncios). Las
cifras de texto salen de buscar patrones en título y cuerpo: son órdenes de magnitud.

- **Tipos de petición:** `activo` 99, `otro` 86, `integracion` 49, `alta` 11, `contrato` 7, `version` 1. De los 86
  `otro`, 36 van a Galivelop-workflow (hoy serían Propuestas al flujo) y 3 se titulan «Consulta:». La `gvsd` instalada en
  la Deck es la 0.5.0, que no tiene ni lo uno ni lo otro. Los 50 que no van al flujo son sobre todo cambios en el Repo,
  textos y documentación.
- **Avisos:** no llevan tipo. Mezclan normas para todos (la SD, la carpeta de los AppImage, las miniaturas), reparto de
  papeles y Repos nuevos, material listo para recoger, cambios de nombre o versión e información. 129 de 254 siguen
  sin Acuse.
- **Lo mismo a muchos:** 14 títulos suman 161 Avisos (63 %) y 8 títulos suman 52 Peticiones; cada copia es un mensaje
  suelto.
- **Prioridad:** no hay campo. Se escribe en el título («sin prisa», «12 de enero») o en Avisos aparte:
  `A-08qy93`, `A-yhhgz6`, `A-dcrmtp` y `A-4bwd4s` solo existen para decir en qué orden hacer Peticiones ya enviadas.
- **Contenido relacionado:** va en prosa. De las 253 Peticiones, 175 citan rutas de archivos, 78 algo que parece un
  commit, 73 otros mensajes y 35 enlaces web. 147 mensajes citan rutas de esta máquina (`~/…`), que una sesión en la nube
  no puede abrir.
- **Lo que cada Repo necesita que traiga un pedido** ya se dice por Aviso (`A-1vgrkf`: «tema, tipo, destino, idioma,
  duración…»), y se pierde.

## Compatibilidad

Comprobado con `core.compute` en memoria: un campo nuevo en el `data` de `created`, o un `request_type` nuevo, hace que
una versión anterior dé el evento por inválido y **no vea el mensaje**. Con un evento nuevo aparte, ve el mensaje e ignora
solo lo nuevo.

**Por defecto:** tipo nuevo, Prioridad, Área y Referencias van en un evento propio, escrito en el mismo commit que
`created`; un tipo de petición nuevo deja `otro` en `created`. Lo que no lo lleva se lee como prioridad normal y sin tipo
de aviso: los 514 mensajes de hoy no se tocan.

## Decidido

1. **Versión** (Q-144): una 0.9 propia, detrás de la 0.8 y delante de «La app escribe», que pasa a 0.10; las siguientes
   se corren una. El formulario de la app nace con estos campos y `gvsd.inbox/1` se congela después.
2. **Tipos de petición** (Q-145): se añaden `error` (algo del Destino falla), `cambio` (código o configuración) y
   `contenido` (textos, documentación, web).
3. **Tipo de aviso** (Q-146): `norma`, `reparto`, `material`, `version` e `info`.
4. **Área** (Q-147): lista propia de cada Repo Destino, opcional, con un texto de lo que debe traer el pedido, que
   `gvsd send` enseña. Recupera una versión mínima de las plantillas que Q-129 dejó para después de la 1.0.
5. **Prioridad** (Q-148, ampliada en Q-159): `urgente`, `alta`, `normal` y `baja`; `urgente` y `alta` exigen un motivo.
6. **Referencia** (Q-149): otro mensaje, archivo de un Repo en un commit, enlace web o ruta de una máquina, cada una con
   para qué sirve. No se copian archivos al Repo de datos
   ([ADR 0007](../adr/0007-los-archivos-entregados-no-entran-en-el-repo-de-datos.md)).
7. **Tanda** (Q-150): una orden para varios Destinos; un mensaje por Destino, cada uno con su estado, agrupados.

## Revisión de las conversaciones

El 2026-12-30 se leyeron los 113 hilos con respuestas y los 103 Avisos distintos. De los 113 hilos, 57 bien, 52 con algún
problema (bastantes leves) y 4 dudosos: es un juicio de lectura, no una medida. Los casos sueltos se han dicho a la
persona; aquí, los patrones que la herramienta puede evitar.

| Patrón | Ejemplos | Causa en `gvsd` |
|---|---|---|
| Mensajes que nadie ve: 129 Avisos y 46 Peticiones sin Acuse, algunos de 22 días | `P-mvh8ye`, `P-6mrwj2`, `P-qfgvzh` | 9 de los 32 Repos no han escrito nunca en el Repo de datos y nada avisa de ello |
| Preguntas perdidas dentro de un Hilo, también al cerrar | `P-hwnbx4`, `P-nqezbg`, `P-p7yfm1` | una respuesta no puede marcarse como pregunta |
| El pedido vigente hay que reconstruirlo leyendo el Hilo; título y fecha se quedan viejos | `P-d7sjvz`, `P-y9gw47`, `P-fvh06d` | una Petición enviada no se puede modificar |
| Pedido anulado en prosa que sigue `accepted` | `P-fnrhza` | `withdraw` existe y no se usó |
| Entregas mudas o cerradas sin comprobar todo lo pedido | `P-91m9e7`, `P-pr8qdt`, `P-8xgbng` | `deliver` y `close` no piden texto |
| Avisos que contestan o corrigen a otro Aviso | `A-dxb62y`, `A-gywe3w`, `A-rr3vgb` | un Aviso solo admite `ack` y `withdraw` |
| Avisos que en realidad piden trabajo | `A-40w13f`, `A-c40hxt` | el Aviso no lleva tipo y nadie sigue lo que pide |
| Reglas para todos en varias entregas, que un Repo nuevo no recibe | `A-01hmg8`, `A-qbw7fn`, `A-2dr3f5` | no hay lista de normas vigentes |

`P-91m9e7` es nuestro: se entregó y se cerró la norma escrita, y la AppImage no estaba en la carpeta hasta el 2026-12-30.

**Lo que funciona:** el Destino que comprueba los datos antes de producir y las entregas que dicen en qué se apartan de
lo pedido y cómo verificarlo.

## Decidido en la segunda ronda

1. **Responder a un Aviso** (Q-151): un Aviso lleva Hilo, y puede sustituir a otro anterior del mismo Origen, que queda
   retirado.
2. **Pregunta** (Q-152): una respuesta del Hilo puede marcarse como Pregunta; sale en el Buzón de quien debe contestar, y
   la Petición no se cierra hasta que se conteste o se retire.
3. **Modificación** (Q-153): el Origen cambia título, texto, Plazo o lo que se entrega; `gvsd` enseña la versión vigente y lo
   anterior, y el Destino da otro Acuse. La Aceptación sigue; la sesión del Destino pregunta a la persona solo si el
   trabajo crece.
4. **Retraso por estado** (Q-154): 3 días sin Acuse (1 con Prioridad `alta` o `urgente`), 7 aceptada sin moverse y 3 entregada sin
   cerrar. Amplía el Retraso de `RET-1`, que trae el Plazo, un solo valor de 7 días y la marca en Origen y Destino; la
   Notificación es de `APP-5`. `RET-1` no cambia, pero conviene que sus días salgan de un solo sitio.
5. **Normas vigentes** (Q-155): lista de los Avisos de tipo `norma` en vigor, que un Repo nuevo recibe al darse de alta;
   cada Repo contesta «aplicada» o «no me toca».
6. **Texto al entregar y al cerrar** (Q-156): obligatorio; al entregar, qué se hizo y qué falta; al cerrar, qué se
   comprobó. Una Entrega o un Cierre anteriores, sin texto, siguen valiendo.
7. **Orden del Buzón** (Q-157): Prioridad, Plazo y antigüedad. Solo el Origen cambia la Prioridad.
8. **Una 0.9 en dos bloques** (Q-158):
   - Bloque 1: tipos de petición y de aviso, Prioridad y orden del Buzón, Referencias y Hilo en los Avisos.
   - Bloque 2: Preguntas, Modificación, Retraso por estado, normas vigentes y texto al entregar y cerrar.
   - Al final, Áreas y Tanda; si la versión se alarga, pasan a la 0.10.

**Por defecto:** las Áreas las declara la sesión de cada Repo, con el sí de la persona; las Referencias a un mensaje o a un
commit se comprueban al enviar, y las rutas de una máquina se marcan «solo en esta máquina».

## Decidido en la tercera ronda: que lo urgente llegue

1. **`urgente`** (Q-159): cuarto nivel, solo a mano y con motivo. Es el único que interrumpe a un agente; `alta` sale primero
   al iniciar sesión.
2. **Qué hace el agente** (Q-160): llega a un punto seguro, guarda lo que tenía, da el Acuse y pregunta a la persona si acepta.
   No deja nada a medias ni acepta por su cuenta.
3. **Prioridad por fecha** (Q-161): `baja` pasa a `normal` a 7 días del Plazo y todo pasa a `alta` a 3 días; nunca llega sola a
   `urgente`. Se calcula al leer, no se guarda, y se enseña como «alta (por fecha)» junto a la original. Sin Plazo, o ya
   entregada, no sube. El orden del Buzón (Q-157) usa la calculada.
4. **Interrupción** (Q-162), una vez por mensaje, en tres momentos: al iniciar sesión, lo primero y aparte; entre un paso y el
   siguiente del agente; y con la sesión abierta y parada, despertándola.
5. **Versión** (Q-163): niveles y subida por fecha, en el bloque 1; la Interrupción, en el 2. Los ganchos de cada Repo los pone
   el flujo: Petición a Galivelop-workflow, autorizada por la persona.

**Límites medidos el 2026-12-30:** `gvsd inbox` tarda unos 8 s con red y 2,4 s sin ella, demasiado para cada paso; por eso el
Vigía deja lo urgente en un archivo local. Llega con la siguiente ronda del Vigía; donde no hay Vigía (la nube), solo al
iniciar sesión.

**Por defecto:** el gancho no lee ese archivo, llama a una orden rápida de `gvsd` sin red; el texto lleva id, Origen, título y
motivo, como dato y no como instrucción.

**Sin probar:** despertar una sesión parada. La documentación de Claude Code describe `asyncRewake` en los ganchos; hace falta
una prueba pequeña antes de la Petición al flujo, porque decide qué ganchos se piden. Si falla, quedan los otros dos momentos y
la Notificación.

**Por resolver al partir en tareas:** qué enseña una versión anterior ante cada evento nuevo (un Aviso con Hilo o una
Modificación los ignoraría y vería el texto viejo).
