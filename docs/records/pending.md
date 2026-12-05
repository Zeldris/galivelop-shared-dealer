# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- H2 (Q-26): la persona comprueba en una sesión en la nube de este repo que `python3 -m gvsd init` clona el Repo de datos privado y escribe en él; si no hay credenciales para un segundo repo privado, se replantea el ADR 0001 antes de H3.
- H2: el candado con `msvcrt` y los nombres de archivo del Repo de datos en Windows; lo comprueba la persona en H6, con el instalador.
- H2 (revisión del trozo A, leve): un alias `insteadOf` que apunte a github.com no pasa la comprobación de privacidad (`gvsd/privacy.py`); `derive_remote` acepta un `origin` de un solo componente (`gvsd/home.py`).
- H2, medio (revisión del trozo B), por arreglar al volver el trozo C: `gc --auto`/`maintenance --auto` siguen en segundo plano tras soltar el candado y `_clear_locks` borra sus `*.lock` (`gvsd/datarepo.py`): pasar `gc.auto=0` y `maintenance.auto=false` en `_git` y `commit_options`.
- H2 (revisión del trozo B, leve): con push y `_sync` fallidos el error dice «nothing written» aunque el push pudo llegar; `_clear_locks` y `_mark_synced` dejan salir `OSError` sin `GvsdError`; `git diff --cached --quiet` trata un 128 como «hay cambios» (`gvsd/datarepo.py`).
