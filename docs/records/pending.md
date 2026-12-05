# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- H2 (Q-26): la persona comprueba en una sesión en la nube de este repo que `python3 -m gvsd init` clona el Repo de datos privado y escribe en él; si no hay credenciales para un segundo repo privado, se replantea el ADR 0001 antes de H3. Primera prueba (2026-12-05): `init` deriva bien `zeldris/gvsd-data` y falla con `no_remote` porque el repo no existe; la sesión no puede crearlo (`gh api user/repos`: 403, «Resource not accessible by integration»), así que `init --create` tampoco podrá en la nube. Falta (decidido por la persona): el agente, en una sesión **en local** de la persona, crea el repo con `python3 -m gvsd init --create` (`gh repo create zeldris/gvsd-data --private`; comprueba de paso el `gh repo create` real); la persona da a la app de Claude acceso a `Zeldris/gvsd-data` si no lo tiene; luego, en la nube, se adjunta con `add_repo` (escritura) y se repite `init`.
- H2: el candado con `msvcrt` y los nombres de archivo del Repo de datos en Windows; lo comprueba la persona en H6, con el instalador.
- H2 (revisión del trozo A, leve): un alias `insteadOf` que apunte a github.com no pasa la comprobación de privacidad (`gvsd/privacy.py`); `derive_remote` acepta un `origin` de un solo componente (`gvsd/home.py`).
- H2 (revisión del trozo B, leve): con push y `_sync` fallidos el error dice «nothing written» aunque el push pudo llegar; `_clear_locks` y `_mark_synced` dejan salir `OSError` sin `GvsdError`; `git diff --cached --quiet` trata un 128 como «hay cambios» (`gvsd/datarepo.py`).
