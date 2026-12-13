# Los permisos por correo viven en el Repo de datos y los aplica `gvsd`

Para que varias personas, una de fuera de la organización, usen un mismo Repo de datos privado
([`roadmap-1.0.md`](../design/roadmap-1.0.md), v0.4), la lista de Miembros y sus Permisos es un archivo por correo
en el propio Repo de datos (`members/<correo>.json`, `gvsd.member/1`), y cada evento lleva el correo de git de quien
lo escribió (`actor.email`). `gvsd` aplica los permisos al leer (oculta) y al escribir (`not_permitted`); la app y el
Vigía no los conocen, solo llaman a la CLI. No son seguridad: quien tiene el repo lo lee entero, y la persona lo
acepta. Decidido el 2026-12-13 (Q-89 a Q-95).

## Considered Options

- **Un servidor de cuentas o un servicio de permisos:** pide infraestructura y cuentas que el proyecto no tiene (ADR
  0001: el almacén es git).
- **Un repo de datos por persona o cifrado por Miembro:** sería seguridad real, pero rompe el Hilo único de una
  Petición entre equipos y es mucho más que lo pedido.
- **Permisos en la configuración local de cada uno:** cada persona se los daría a sí misma.

## Consequences

- Los permisos viajan y se versionan con los datos, y un cambio de permisos es un evento más (ADR 0002).
- Sin `members/`, nada cambia: los Repos de datos anteriores se actualizan sin pasos a mano.
- `actor.email` es lo que dice git: quien quiera falsearlo puede. Se apunta, no se verifica.
- `gvsd check` valida cada evento contra los permisos vigentes en su instante; un evento ajeno se informa, no se borra.
- Esquema nuevo (`gvsd.member/1`) y campo opcional nuevo en `gvsd.event/1`; ambos con su test de lectura de datos
  anteriores (criterio de compatibilidad de la 1.0).
