---
name: gvsd-inbox
description: Qué hacer con el Buzón de gvsd de este Repo: leerlo al empezar, preparar Conformidad u Objeción de un Cambio de contrato y adaptarse, pedir a la persona que acepte o rechace cada Petición o decida cada Propuesta al flujo, convertir lo aceptado en tareas, entregar con gvsd deliver y apuntarlo en la bitácora. Úsala al empezar una sesión cuando el gancho de inicio enseña mensajes del Buzón, o cuando la persona pregunta qué le han pedido otros repos.
---
<!-- gvsd-skill: version=0.7.0 -->

# gvsd-inbox

El Buzón es lo que otros Repos han pedido o avisado a este. El gancho de inicio del flujo ya lo enseña y da el Acuse
(`gvsd inbox --ack`); si no corrió, da tú el Acuse con `gvsd inbox --ack --json`.

## Al empezar

1. `gvsd inbox --json`: cada item lleva el id corto, el Canal, el Origen, el título, el estado y la acción que toca.
   `late`, si sale, son los mensajes en Retraso (`overdue`: Plazo vencido; `idle`: sin moverse): lo que te toca,
   atiéndelo ya; lo que es de otro Repo, díselo a la persona, sin reenviar la Petición. A una tuya puedes cambiarle el
   Plazo con `gvsd deadline <id> <fecha>` (y al enviar, `gvsd send --deadline`).
2. **Aviso**: léelo (`gvsd show <id>`) y, si cambia algo del trabajo, apúntalo en la bitácora. No hay más que hacer.
3. **Petición vista**: la Aceptación o el Rechazo son **de la persona**. Pregúntaselo en la lista numerada de
   preguntas del repo, con tu recomendación y lo que costaría. Con su respuesta:
   - `gvsd accept <id> --person`, o
   - `gvsd reject <id> --person --reason "<por qué>"`.
4. **Petición aceptada** (`action: deliver`): es una tarea más del repo. Créala como se crean las tareas aquí
   (plan, registro de tarea, bitácora) con el id corto de la Petición, y trabájala por el flujo normal.
   Una Entrega devuelta vuelve así, con `action: deliver`: el motivo está en `returns` de `gvsd show <id> --json`;
   corrige y entrega otra vez.
5. **Petición entregada** (`action: close`, una Petición que este repo envió y el Destino entregó): comprueba la
   Entrega con `gvsd show <id>` (el commit está en el remoto, la versión publicada o el archivo existe) y, si vale,
   `gvsd close <id>`. Si no vale, `gvsd return <id> --reason "<qué falla>"` (no `reply`); la Petición vuelve al Destino.
6. **Cambio de contrato** (Canal `change`): ver «Cambio de contrato».
7. **Propuesta** (Canal `proposal`, cuando este Repo es el del flujo): ver «Propuesta al flujo».
8. **Otras acciones** del Buzón: `ack` (Petición, Aviso, Propuesta o Cambio nuevos) lo hace `gvsd inbox --ack`; `decide` es el
   paso 3 (o la Conformidad del Cambio) y `deliver` el 4 y «Entregar».

## Cambio de contrato

Lo envía el Dueño de un contrato a sus Consumidores; `gvsd show <id> --json` da qué cambia, el commit con el borrador
del esquema y el estado de cada Consumidor.

- **`action: decide`** (este Repo es Consumidor y el cambio rompe): la Conformidad o la Objeción son **de la persona**.
  Prepárale la respuesta: lee el código que consume el contrato (el `where` de su declaración en `gvsd consumes list`,
  y `gvsd consumes scan`) y el borrador del esquema, y preséntale en la lista numerada Conforme u Objetar, con tu
  recomendación y lo que costaría adaptarse. Solo con su decisión explícita: `gvsd agree <id> --person` o
  `gvsd object <id> --person --reason "<por qué no vale>"`. Hasta que se publique, puede cambiarla.
- **`action: adapt`** (el Dueño ya publicó): adapta el código, súbelo y, desde un checkout de este repo,
  `gvsd adapt <id> --commit <sha>` o `--version <v>`. Su declaración pasa al contrato nuevo; si aún lee también el
  anterior, vuelve a poner ese con `gvsd consumes add`. Si ya no lo usa: `gvsd consumes remove <contrato>` y
  `gvsd adapt <id> --dropped` (si no, `still_declared`).
- **`action: answer` o `publish`** (este Repo es el Dueño): ver la skill `gvsd-send`, «Cambio de contrato».

## Propuesta al flujo

La envía otro Repo con `gvsd propose`; no lleva Entrega. `gvsd show <id> --json` da el cuerpo, los repos que afecta y el
commit.

- **`action: decide`**: aceptar, rechazar o aplazar es **de la persona**. Presenta la Propuesta en la lista numerada,
  con tu recomendación y lo que costaría. Con su decisión: `gvsd accept <id> --person`,
  `gvsd reject <id> --person --reason "<por qué>"` o `gvsd defer <id> --person --reason "<por qué>"`. Una aplazada
  vuelve a `decide`.
- **`action: apply`** (aceptada): aplicar el cambio es trabajo del flujo, una tarea más como cualquier otra. Al
  aplicarlo en una versión: `gvsd apply <id> --version <v>` (sin `v`).

## Entregar

- Solo se entrega lo que está **subido**: commit en una rama del remoto, versión publicada o archivo en la rama por
  defecto del remoto.
- Desde un checkout de este repo:
  `gvsd deliver <id> --commit <sha>`, `--version <v>` o `--file <ruta>`, con `--json`.
  `not_pushed` significa que el remoto no lo tiene: sube primero.
- Con archivos: `--files <ruta>` (archivo o carpeta del commit, desde la raíz), repetible. Si la Petición trae Piezas
  (`pieces` en `gvsd show <id> --json`): `--piece CLAVE=RUTA` para el archivo de cada una, `--candidate CLAVE=RUTA`
  si ofreces varios para elegir, o `--without CLAVE` para entregar sin ella a sabiendas. Todas piden `--commit`.
  Cada Pieza necesita archivo o `--without`; si no, `missing_piece` dice cuáles faltan.
  `gvsd deliver <id> --commit <sha> --piece 73=entregas/73.svg --candidate 74=entregas/74-a.png --json`
- Una Consulta (`request_type: consulta`) se entrega con texto, sin archivos ni commit:
  `gvsd deliver <id> --answer "<texto>"` o `--answer-file <ruta>` (`-` la entrada estándar). Lee solo y cita rutas de
  este repo; el plazo, si lo hay, es `deadline`.
- No hay entregas parciales: el avance se cuenta en el Hilo con `gvsd reply`.
- No borres la rama entregada hasta que la Petición esté cerrada: el Origen trae los archivos con `gvsd fetch` y,
  sin el commit, falla con `not_available`.
- Ambos repos necesitan `gvsd` 0.5 o posterior: uno anterior toma los eventos nuevos por inválidos.
- Si hace falta preguntar algo al Origen, `gvsd reply <id> "<texto>"`; su respuesta llega a este Buzón.
- Apunta la Entrega en la bitácora. El cierre lo hace el Origen tras comprobarla.

## Errores

Sin red o sin acceso al Repo de datos, `gvsd` falla con `network` o al clonar: dilo a la persona en una línea y sigue
con el trabajo. El Buzón se lee en la siguiente sesión. `not_allowed` trae `error.reason`: la transición no vale
desde el estado actual; mira el estado con `gvsd show <id> --json` antes de repetir.
`deliver`: `not_in_repo`, córrelo en un checkout de este repo; `usage` con una ruta, esa ruta no está en el commit, es
un enlace simbólico, un submódulo o un puntero de LFS, o el Origen no podría escribirla: cámbiala y vuelve a subir.
