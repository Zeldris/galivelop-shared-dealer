# Mensajes con contexto: tipos, prioridad y referencias

**Estado:** propuesta, sin decidir (Q-144 a Q-150 de [`docs/questions.md`](../questions.md)). Pedida por la persona el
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

## Propuesta

1. **Versión** (Q-144): una 0.9 propia, detrás de la 0.8 y delante de «La app escribe», que pasa a 0.10; las siguientes
   se corren una. El formulario de la app nace con estos campos y `gvsd.inbox/1` se congela después.
2. **Tipos de petición** (Q-145): se añaden `error` (algo del Destino falla), `cambio` (código o configuración) y
   `contenido` (textos, documentación, web).
3. **Tipo de aviso** (Q-146): `norma`, `reparto`, `material`, `version` e `info`.
4. **Área** (Q-147): lista propia de cada Repo Destino, opcional, con un texto de lo que debe traer el pedido, que
   `gvsd send` enseña. Recupera una versión mínima de las plantillas que Q-129 dejó para después de la 1.0.
5. **Prioridad** (Q-148): `alta`, `normal` y `baja`; `alta` exige un motivo.
6. **Referencia** (Q-149): otro mensaje, archivo de un Repo en un commit, enlace web o ruta de una máquina, cada una con
   para qué sirve. No se copian archivos al Repo de datos
   ([ADR 0007](../adr/0007-los-archivos-entregados-no-entran-en-el-repo-de-datos.md)).
7. **Tanda** (Q-150): una orden para varios Destinos; un mensaje por Destino, cada uno con su estado, agrupados.

## Segunda ronda, según lo que se decida

- Orden del Buzón entre Prioridad, Plazo y antigüedad, y si el Destino puede cambiar la Prioridad para su propia cola.
- Si el Vigía notifica distinto una Prioridad `alta`.
- Si un Aviso de tipo `norma` pide algo más que un Acuse (constancia de que se aplica).
- Quién declara las Áreas y cómo se comprueban las Referencias.
