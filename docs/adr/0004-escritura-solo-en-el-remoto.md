# Una escritura solo cuenta cuando está en el remoto, y se reintenta rehaciéndola entera

Una escritura en el Repo de datos ([ADR 0001](0001-almacen-en-repo-git-de-datos.md)) tiene éxito solo si su commit
queda subido al remoto; si no se puede subir, no queda nada en local y gvsd devuelve un error. Cuando el push se
rechaza porque el remoto avanzó, gvsd no rebasa el commit hecho: trae el remoto, vuelve a calcular el estado y
**rehace la operación entera** (validar, escribir, commit, push), hasta un número de intentos. Así una segunda
Aceptación se rechaza al escribir, en vez de guardarse y quedar ignorada, el nombre corto de un Repo sigue siendo
único y los archivos que cambian (el de cada Repo, con sus Suscripciones) no dan conflictos. Las sesiones corren en
contenedores temporales: un mensaje que se queda en local se pierde sin que nadie lo sepa.

## Considered Options

- **Cola local y subida en la siguiente orden:** permite escribir sin red, pero en un contenedor temporal la cola
  muere con él y el Origen cree que envió el mensaje.
- **Rebasar el commit ya hecho (`pull --rebase`):** no da conflictos con eventos nuevos, pero guarda transiciones que
  ya no son válidas sobre el estado nuevo y no protege los archivos que se modifican ni la unicidad del nombre corto.

## Consequences

- Escribir necesita red; leer no (se lee el clon local, marcado como no actualizado).
- El núcleo sigue ignorando eventos contradictorios: pueden llegar escritos a mano o por una versión antigua.
