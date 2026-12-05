# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- **H3, primera tarea (retro de H2, P4):** barrido de los leves de `gvsd/privacy.py` y `gvsd/datarepo.py` de abajo (seis), con un `gw-worker` sin `model`.
- H2 (Q-26, resto): la primera escritura real de gvsd en el Repo de datos desde la nube (en H2 solo se comprobó el permiso con `git push --dry-run`); se ve con la primera orden de H3 que escriba.
- H2: el candado con `msvcrt` y los nombres de archivo del Repo de datos en Windows; lo comprueba la persona en H6, con el instalador.
- H2 (revisión del trozo A, leve): un alias `insteadOf` que apunte a github.com no pasa la comprobación de privacidad (`gvsd/privacy.py`); `derive_remote` acepta un `origin` de un solo componente (`gvsd/home.py`).
- H2 (revisión del trozo B, leve): con push y `_sync` fallidos el error dice «nothing written» aunque el push pudo llegar; `_clear_locks` y `_mark_synced` dejan salir `OSError` sin `GvsdError`; `git diff --cached --quiet` trata un 128 como «hay cambios» (`gvsd/datarepo.py`).
- H2 (revisión antes de `version/0.1.0`, leve): `_visibility` no captura `RecursionError` (un 200 con JSON muy anidado da `internal` en vez de `privacy_unknown`); los fakes de `tests/test_cli.py` y `tests/test_datarepo.py` no prueban un 200 con `private: true` en `init` y el clon; `http_status` ya devuelve `(estado, cuerpo)` y pide otro nombre (`gvsd/privacy.py`).
