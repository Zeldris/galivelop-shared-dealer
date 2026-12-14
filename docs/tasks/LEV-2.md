# LEV-2 · Un Miembro ilegible no abre los permisos

## Goal

Que un Repo de datos con algún documento bajo `members/` que no se pudo leer no se trate como «sin Miembros»
(permisos abiertos). Pendiente medio de la revisión de LEV-1.

## Scope

Todo lo que mira si hay Miembros (`snapshot.members` vacío, `Timeline.active`):

1. Sin `members/` (ni legible ni ilegible): sin permisos, como hasta ahora.
2. Un admin legible y otro documento ilegible: permisos activos; el admin trabaja y el ilegible no es Miembro.
3. Solo documentos ilegibles: permisos cerrados.
4. Ilegible el de otro, no el de quien actúa: como 2.
5. Archivo desconocido bajo `members/` (`members/notes.txt`): cuenta como ilegible (puede ser un Miembro mal
   nombrado), igual que en `members add`.
6. Miembros legibles sin ninguna entrada válida (`replay` las descarta todas: se borró a mano el archivo del admin):
   cerrados, como 3 (hallazgo de la revisión).

## Acceptance

- [x] Cerrados: `authorize`, `authorize_repo` (y así `send`, `notify`, transiciones, `repo add`, `subscribe`,
  `inbox --ack`) dan `not_permitted` con la ruta ilegible; `members add` ya lo hacía (d7cacc1).
- [x] Cerrados, lectura: `restrict` no deja ver nada (lo que ve quien no es Miembro), sin pedir el correo;
  `inbox`, `list`, `show`, la app y el Vigía lo heredan. `check` no se filtra y ya informa de la ruta.
- [x] `members list` da `active: true` sin filas y dice qué ruta no se lee.
- [x] Una línea en `docs/design/v0.4.md` §Por defecto.
- [x] Tests rojos sin el arreglo, con el motivo; check completo en verde.

## Files

`gvsd/ops.py`, `gvsd/cli.py`, `tests/test_members.py`, `tests/test_cli_members.py`, `docs/design/v0.4.md`,
`docs/design/h3-cli.md`, `docs/records/pending.md`

## Change log

- 2026-12-14: hecha. `ops.unreadable_members` (rutas de `snapshot.problems` bajo `members/`) y `_timeline` devuelve
  además el motivo de cierre cuando no hay ningún Miembro legible y sí alguno ilegible; `_member_perms` lo da como
  `not_permitted`, `restrict` devuelve el estado sin eventos y `members add` usa el mismo predicado. `members list`
  lo dice en texto y con `active: true`.
- 2026-12-14: arreglo de la revisión (1 hallazgo medio). `ops.closed_reason` cierra también con Miembros legibles
  sin ninguna entrada válida («members/X has no valid entry»); el mismo predicado en `_timeline`, `members add` y
  `members list`. Por eso el primer admin solo lo da un Repo sin nada bajo `members/`: salen los tests que
  conservaban el historial propio en el primer `add` y el código que lo hacía. `h3-cli.md` define `active`. gvsd
  no crea `members/.gitkeep` ni `members/README.md`; `check` los da como `unknown_file` y ahora cierran el Repo.

## Verification

- `red-without-fix.sh` con `UnreadableMembersCloseThePermissions` + `UnreadableMemberTest` sin `gvsd/ops.py` y
  `gvsd/cli.py`, y `UnreadableMemberTest` solo sin `gvsd/cli.py`: rojos de aserción, verdes con el arreglo.
- Ídem con `FirstAddWithAMemberWithoutValidEntries` y `test_a_member_without_valid_entries_closes_them_too` (sin
  `ops.py` y `cli.py`, y el segundo solo sin `cli.py`).
