# Los archivos entregados no entran en el Repo de datos

Una Entrega de activos lleva imágenes o voces, y el Origen las necesita. Los archivos se quedan en el Repo Destino, en
el commit entregado; el Repo de datos solo guarda su lista (ruta, tamaño y `sha256`), y `gvsd fetch` los trae de allí al
Origen y los comprueba. Decidido el 2026-12-15 (Q-99 a Q-103, [`v0.5.md`](../design/v0.5.md)).

## Considered Options

- **Copiarlos en el Repo de datos:** bastaría con tener acceso a un repo, pero cada máquina lo clona entero, git no
  olvida los binarios y solo las carpetas de entrega de un generador ya suman decenas de MB.
- **Una release de GitHub del Destino:** separa los archivos del código, pero ata gvsd a GitHub y a un token, y cada
  Entrega ensuciaría las releases del Repo.

## Consequences

- El Repo de datos sigue siendo texto pequeño.
- Recibir exige poder leer el Repo Destino: con uno privado hace falta acceso, no basta el Repo de datos.
- El commit entregado tiene que seguir en el remoto del Destino hasta que el Origen cierre la Petición.
- El `sha256` dice que el archivo es el que se entregó, no quién lo hizo.
