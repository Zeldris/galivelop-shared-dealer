# 2026-12-17 · gw-worker · pending · LEV-3

<!-- Campo commit (el tercero del título): `pending` hasta que el trabajo está en un commit; luego, su sha. -->

## Why

Puntos 4 a 6. Un evento hecho a mano con `files` y un commit corto entraba en el estado, pero `fetch` no podía traerlo
nunca. Con un Destino grande, `fetch` bajaba todos sus archivos para quedarse con unos pocos. Y `GIT_DEFAULT_HASH` manda más
que `init.defaultObjectFormat`, con lo que el repo temporal salía sha256 y no entendía un commit sha1.

## Alternatives

- Exigir el sha entero en `_apply`: el esquema ya liga `files` con `commit`, y así tampoco se puede escribir.
- Pedir los blobs en el mismo repo que las carpetas: git diría al remoto que ya tiene el commit, y con él sus blobs;
  evitarlo (`fetch.negotiationAlgorithm=noop`) depende de la versión de git. Un segundo repo vacío vale en todas.
- `GIT_NO_LAZY_FETCH`: solo lo entiende un git reciente. Con el remoto por nombre y sin su URL en la configuración del repo, ningún git
  puede salir a la red por un objeto que falta.
- Quitar `GIT_DEFAULT_HASH` del entorno de todo git de gvsd: rompería el clon de un Repo de datos sha256 de quien la usa.

## Changed because

El tamaño se sigue mirando antes de volcar, pero ya con los blobs pedidos descargados: sin bajarlos, git no lo da. Si el
primer `fetch` falla por acceso o porque el commit no está, se intenta otra vez sin filtro antes de dar el error.
Pendiente de la persona: probarlo contra GitHub real, y en Windows y macOS.
