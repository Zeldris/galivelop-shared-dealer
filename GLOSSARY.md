<!-- galivelop-workflow v0.11.0 -->
# Galivelop Share Dealer (GVSDealer)

Coordinación de los repos de Galivelop entre sí: cuando un repo necesita algo de otro, se lo dice por GVSDealer, que
guarda el mensaje, lo hace llegar al destino y sigue su estado hasta que se cierra.

## Repos

**Repo**:
Un proyecto que participa en GVSDealer, identificado por su remoto `owner/nombre`. Sus copias y worktrees son el
mismo Repo.
_Avoid_: proyecto, carpeta, worktree (como identidad)

**Origen**:
El Repo que escribe un mensaje.
_Avoid_: remitente, emisor, solicitante

**Destino**:
El Repo al que va dirigido un mensaje.
_Avoid_: receptor, proveedor

**Repo de datos**:
El repo git privado, uno por persona u organización, donde viven los mensajes de todos sus Repos. No es un Repo:
no envía ni recibe mensajes.
_Avoid_: almacén, base de datos, repo de mensajes

**Buzón**:
Los mensajes de un Repo que todavía piden algo de él: Peticiones sin cerrar, Avisos sin acuse y Cambios de contrato
sin responder o sin adaptar.
_Avoid_: bandeja, inbox, cola

## Canales

**Canal**:
La clase de un mensaje; decide qué espera el Origen y qué ciclo sigue. Hay cinco: Petición, Aviso, Anuncio,
Cambio de contrato y Propuesta al flujo. Los canales no se mezclan.
_Avoid_: tipo (reservado para el Tipo de petición), tema, sala

**Petición**:
Mensaje de un Origen a un Destino que pide algo y espera una Entrega.
_Avoid_: pedido, encargo, issue, ticket, solicitud

**Tipo de petición**:
Qué se pide en una Petición: un cambio de contrato, una versión, un activo, un alta en un catálogo, una consulta…
_Avoid_: categoría, canal

**Consulta**:
Petición de tipo `consulta` («¿cómo funciona X?» en otro Repo): una sola pregunta, acotada por rutas o un commit del
Destino y con un plazo opcional. Se responde con texto en la Entrega, sin archivos; la respuesta cita rutas del
Destino y es de solo lectura.
_Avoid_: pregunta, duda, canal de consultas

**Aviso**:
Mensaje de un Origen a un Destino que informa y solo espera un Acuse.
_Avoid_: notificación, nota

**Tipo de aviso** (v0.9):
De qué informa un Aviso: `norma` (regla que cumplir), `reparto` (quién hace qué), `material` (algo listo para recoger),
`version` o `info`.
_Avoid_: categoría, canal

**Área** (v0.9):
Parte del trabajo de un Repo a la que va dirigido un mensaje; la declara el Destino, con lo que debe traer el pedido.
_Avoid_: categoría, tema, etiqueta

**Prioridad** (v0.9):
Cuánto corre un mensaje para su Origen: `urgente` o `alta` (con motivo), `normal` o `baja`. No es el Plazo, que es una fecha,
pero sube hasta `alta` al acercarse este.
_Avoid_: urgencia, importancia

**Interrupción** (v0.9):
Que un mensaje `urgente` llegue a la sesión del agente del Destino sin esperar a que lea el Buzón. La Notificación es para la
persona.
_Avoid_: aviso, alerta, notificación

**Referencia** (v0.9):
Contenido relacionado que un mensaje señala, con para qué sirve: otro mensaje, un archivo en un commit, un enlace web o
una ruta de una máquina. No copia el archivo.
_Avoid_: adjunto, enlace relacionado

**Tanda** (v0.9):
Mensajes iguales enviados de una vez a varios Destinos, cada uno con su propio estado.
_Avoid_: difusión, envío masivo

**Anuncio**:
Mensaje de un Origen a todos los Repos suscritos a él, sin respuesta: una versión publicada, un contrato cambiado.
_Avoid_: difusión, broadcast, release note

**Suscripción**:
Que un Repo reciba los Anuncios de otro.
_Avoid_: seguimiento, watch

**Cambio de contrato**:
Mensaje del Dueño de un contrato a todos sus Consumidores: qué cambia, antes de publicarlo. No es la Petición de tipo
`contrato`, con la que un Consumidor pide un cambio al Dueño.
_Avoid_: propuesta de contrato, breaking change, migración

**Propuesta al flujo**:
Mensaje de un Repo a Galivelop-workflow con un cambio para el flujo de trabajo.
_Avoid_: harvest, sugerencia

## Ciclo de una Petición

**Hilo**:
Los mensajes que Origen y Destino se cruzan dentro de una misma Petición.
_Avoid_: conversación, comentarios

**Pregunta** (v0.9):
Mensaje del Hilo que espera contestación del otro Repo e impide cerrar la Petición. No es una Consulta, que es una
Petición entera.
_Avoid_: duda

**Modificación** (v0.9):
Cambio que el Origen hace a una Petición ya enviada; su contenido pasa a ser el vigente y pide otro Acuse.
_Avoid_: enmienda, edición, cambio de alcance

**Acuse**:
La constancia de que el Destino ha visto un mensaje. No es aceptarlo.
_Avoid_: leído, recibido, ack

**Aceptación**:
La decisión de la persona de que el Destino hará lo pedido. Su contraria es el **Rechazo**.
_Avoid_: aprobación, conformidad

**Entrega**:
Lo que el Destino da para satisfacer una Petición: un commit, con o sin la lista de sus archivos, una versión o un
archivo; en una Consulta, un texto (la respuesta).
_Avoid_: resolución, fix

**Devolución**:
La decisión del Origen de que una Entrega no vale, con su motivo; la Petición vuelve a estar aceptada. No es el
**Rechazo**, que es del Destino y antes de aceptar.
_Avoid_: reapertura, rechazo de la Entrega

**Pieza**:
Cada una de las cosas que pide una Petición de activos: una imagen, un icono, una voz.
_Avoid_: asset, elemento, fila

**Candidata**:
Archivo entregado que es una de varias opciones para la misma Pieza; elige el Origen.
_Avoid_: variante, alternativa, propuesta

**Espera de versión**:
Condición de una Petición que se cumple cuando un Repo publica una versión igual o superior a la indicada.
_Avoid_: bloqueo, dependencia

**Espera de mensaje** (v0.8):
Condición de una Petición que se cumple cuando otro mensaje está entregado o cerrado; si ese mensaje se retira o se
rechaza, la Espera cae y la Petición vuelve a su estado. Como la Espera de versión, pone la Petición en espera.
_Avoid_: bloqueada por, dependencia, bloqueo

**Plazo**:
La fecha, opcional, en que el Origen quiere la Entrega de una Petición. Lo pone y lo cambia el Origen.
_Avoid_: deadline, fecha límite, vencimiento

**Retraso** (v0.8):
Marca del Buzón en un mensaje con el Plazo vencido o que lleva N días sin moverse (7 por defecto, uno por Repo de
datos) en un estado donde alguien tiene que actuar. La ven Origen y Destino. No es un mensaje ni un Canal.
_Avoid_: aviso, alerta, atasco, mensaje parado

## Cambios de contrato

**Contrato**:
Un formato compartido entre Repos con identificador de galivelop-artifacts (`grun.lock/1`).
_Avoid_: esquema (es solo el archivo que lo describe), protocolo, API

**Dueño**:
El Repo que publica un Contrato: el de su namespace.
_Avoid_: proveedor, autor

**Consumidor**:
El Repo que usa un Contrato de otro y lo tiene declarado; esa declaración es un **Consumo**.
_Avoid_: cliente, dependiente, suscrito

**Conformidad**:
La decisión de la persona de que un Cambio de contrato no estorba a su Consumidor. Su contraria es la **Objeción**, con
su motivo.
_Avoid_: aceptación, aprobación, veto

**Adaptado**:
El Consumidor que ya usa el Contrato nuevo, con un commit o una versión que lo prueba, o que ha dejado de usarlo.
_Avoid_: migrado, actualizado

## La app

**Vigía**:
El proceso de la app sin ventana que arranca al iniciar sesión, mira el remoto del Repo de datos cada cierto tiempo
y enseña una Notificación cuando cambia el Buzón. No da Acuse ni escribe en el Repo de datos.
_Avoid_: demonio, servicio, segundo plano

**Notificación**:
La ventana del sistema operativo que enseña la app (el Vigía) cuando un mensaje entra en el Buzón o cambia lo que
pide, o cuando hay una versión nueva de la app. No es un mensaje: no se guarda en el Repo de datos.
_Avoid_: aviso, alerta

## Equipos

**Miembro**:
La persona, identificada por su correo de git, que puede usar el Repo de datos compartido. Su archivo en
`members/` dice qué Permisos tiene y si es administrador.
_Avoid_: usuario, cuenta

**Permiso**:
Lo que el correo de un Miembro puede recibir (Repos cuyas Peticiones y Avisos ve) y enviar (de qué Repo a cuál). Lo
aplica `gvsd`; no es seguridad: quien tiene el repo lo lee entero.
_Avoid_: rol, acceso
