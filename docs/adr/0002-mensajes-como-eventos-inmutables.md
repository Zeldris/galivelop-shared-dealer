# Cada cambio de un mensaje es un evento inmutable

En el repo de datos ([ADR 0001](0001-almacen-en-repo-git-de-datos.md)), cada cambio de un mensaje (creado, Acuse,
Aceptación, Rechazo, Entrega, cierre, un mensaje del Hilo) se escribe como un archivo nuevo que nunca se modifica, y
el estado de cada mensaje se calcula leyéndolos en orden. Varias sesiones, en local y en la nube, escriben a la vez
en el mismo repo de datos: con archivos nuevos y distintos, un `git pull` seguido de `git push` nunca da un conflicto
de merge, y la historia completa de cada Petición queda a la vista.

## Consequences

- Leer el estado cuesta recorrer los eventos; si un día pesa, se añade una caché derivada que se puede borrar y
  regenerar, nunca una fuente de verdad nueva.
- Dos eventos contradictorios (dos Aceptaciones, una Aceptación y un Rechazo) son posibles; la regla para resolverlos
  es parte del dominio, no del almacén.
