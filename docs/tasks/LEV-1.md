# LEV-1 · Barrido de leves: Repo de datos, temporales de tests y EQP-4

## Goal

Cerrar siete leves de `docs/records/pending.md` mientras `P-r0td7b` sigue bloqueada (Q-98, a; para la v0.5).

## Scope

1. Privacidad: el push del Repo de datos comprueba la URL de push de `origin` (`git remote get-url --push`), de modo que un `url.<x>.pushInsteadOf` no lo mande a otro owner sin que se vea (H3 B1).
2. `datarepo._clear_locks`: un candado que desaparece entre el glob y el borrado no aborta la orden (H3 B1).
3. `temp()` de `gvsd-setup/tests/setup.rs` y de `tests/launchers.rs` sin ruta predecible en `/tmp` (H6 bloque 1 y paso 3).
4. EQP-4: `restrict` no recalcula los suscriptores por cada mensaje; el formato de `at` que asumen `_last_at`/`_after` lo impone el esquema de Miembros (o se impone); test por CLI (`inbox`/`list`) de un Miembro que solo recibe en el Origen de un Anuncio.

## Acceptance

- [x] Cada cambio de comportamiento tiene un test que falla sin su arreglo (`red-without-fix.sh`) y comprueba el motivo.
- [x] Las siete líneas salen de `docs/records/pending.md`.
- [x] El check completo en verde.

## Files

`gvsd/`, `tests/`, `app/crates/*/tests/`, `docs/records/pending.md`, `docs/design/h2-repo-datos.md` (§Privacidad,
hallazgo de la revisión)

## Change log

- 2026-12-14: creada al responder Q-98.
- 2026-12-14: hecha. (1) `DataRepo._push` comprueba antes de subir que cada URL de push de `origin`
  (`git remote get-url --push --all`: `pushInsteadOf` y `remote.origin.pushurl` de cualquier configuración) es el mismo
  repo que la de fetch (`privacy.same_repo`); si no, `privacy_unknown` y nada sale; sin `origin`, `git`. Es el único
  sitio de gvsd que hace push. (2) `_clear_locks` borra con `missing_ok=True`. (3) los `temp()` de `setup.rs` y
  `launchers.rs` ya usaban `CARGO_TARGET_TMPDIR` desde APP-2 (114e9c7): solo salen las líneas. (4) `restrict` saca
  el mapa origen -> suscriptores una vez; el esquema de Miembros impone la forma de `at` y la lectura marca `invalid`
  el Miembro con una fecha que no existe (mes 13), que `_after` no podría leer; test por CLI de un Miembro que solo
  recibe en el Origen de un Anuncio (no lo ve en `inbox` ni en `list`; quien recibe en un Repo suscrito, sí).
- 2026-12-14: arreglos de la revisión (4 hallazgos). (1) `_check_push_target` compara las URL de push con el remoto
  resuelto en el clon (`ls-remote --get-url <remoto>`), no con la URL de fetch de `origin`: un `remote.origin.url`
  global (con o sin `pushurl`) ya no mueve el destino sin verse; el clon guarda en `gvsd.checkedTarget` adónde
  llevaba el remoto al comprobar la privacidad y, si un `insteadOf` posterior (global o `GIT_CONFIG_*`) lo mueve, se
  vuelve a comprobar estricta antes del push. Fuera de git (un `Host` de `~/.ssh/config`, redirecciones HTTP) no se
  mira. (2) `privacy.same_repo` normaliza cualquier host (usuario, puerto, mayúsculas del host, `.git` y barra
  final) y las rutas locales (`file://`, `\`, barras repetidas, letra de unidad); host, owner o ruta distintos nunca
  casan. (3) `_checked` no escribe en una ruta de `snapshot.problems` (`bad_write`), y `members add` no toma por «sin
  Miembros» un Repo con un Miembro ilegible (`not_permitted`). (4) Viñeta del destino del push en
  `h2-repo-datos.md` §Privacidad.
- 2026-12-14: arreglos de la segunda revisión (3 hallazgos medios). (1) Un clon sin `gvsd.checkedTarget` (de antes
  del cambio) apunta el destino sin consultar si es el mismo repo que el remoto configurado; solo si no, comprobación
  estricta: una API de GitHub sin respuesta clara ya no lo bloquea para siempre. (2) Con la clave, un destino que un
  `insteadOf` lleva a otro repositorio (ni el comprobado ni el configurado) da `privacy_unknown`, sin push ni
  apuntarlo, sea cual sea el host y aunque sea privado; el mensaje dice cómo arreglarlo y no lleva URL. (3)
  `same_repo` fuera de GitHub: el puerto no estándar y el usuario de ssh cuentan (solo `git` o ninguno casa con
  https, cuyo usuario es credencial), y `host:ruta` relativa casa con `ssh://host/ruta` solo con `git@`. Además,
  `test_global_url_of_origin` comprueba el motivo y §Escribir dice que una ruta ilegible no se reescribe.

## Verification

- `red-without-fix.sh`: `PushTargetTest` + `SameRepoTest` (sin `gvsd/datarepo.py` y `gvsd/privacy.py`),
  `test_a_lock_that_vanishes_before_its_removal_is_not_an_error` y
  `test_member_with_an_instant_that_does_not_exist_is_invalid` (sin `gvsd/datarepo.py`): rojos de aserción, verdes
  con el arreglo. El test por CLI del Anuncio falla si `can_see` acepta recibir en el Origen (comprobado a mano).
- Arreglos de la revisión, `red-without-fix.sh` (rojos de aserción): `test_global_url_and_pushurl_of_origin`,
  `test_an_instead_of_added_after_the_check_is_checked_again`, `test_an_instead_of_in_the_environment_is_checked_again`,
  `test_a_moved_target_that_is_private_is_used_and_checked_once` y
  `test_a_member_that_cannot_be_read_is_not_rewritten` (sin `gvsd/datarepo.py`);
  `test_a_push_instead_of_to_the_same_repo_by_another_way_is_used` y `SameRepoTest` (sin `gvsd/privacy.py`);
  `FirstAddWithAnUnreadableMember` (sin `gvsd/ops.py`). `test_global_url_of_origin` ya pasaba antes: guarda.
- Segunda revisión, `red-without-fix.sh` (rojos de aserción): `test_an_instead_of_added_after_the_check_is_refused`,
  `test_an_instead_of_in_the_environment_is_refused`, `test_a_moved_target_is_refused_even_if_private`,
  `test_an_instead_of_to_the_same_repo_by_another_way_is_used_without_a_query` y
  `test_a_clone_without_the_target_records_the_configured_remote_without_a_query` (sin `gvsd/datarepo.py`);
  `SameRepoTest` (sin `gvsd/privacy.py`).
- Check: unittest, `cargo fmt --check`, `clippy -D warnings` y `cargo test --workspace` en verde.
