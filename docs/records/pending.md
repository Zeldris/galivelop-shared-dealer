# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- H2 (Q-26, resto): la primera escritura real de gvsd en el Repo de datos desde la nube (en H2 solo se comprobó el permiso con `git push --dry-run`); se ve con la primera orden de H3 que escriba.
- H2: el candado con `msvcrt` y los nombres de archivo del Repo de datos en Windows; lo comprueba la persona en H6, con el instalador.
- H2 (revisión del trozo A, leve): un alias `insteadOf` que apunte a github.com no pasa la comprobación de privacidad (`gvsd/privacy.py`); `derive_remote` acepta un `origin` de un solo componente (`gvsd/home.py`).
- H2 (revisión del trozo B, leve): con push y `_sync` fallidos el error dice «nothing written» aunque el push pudo llegar; `_clear_locks` y `_mark_synced` dejan salir `OSError` sin `GvsdError`; `git diff --cached --quiet` trata un 128 como «hay cambios» (`gvsd/datarepo.py`).
