# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- H2 (Q-26): falta la parte en la nube. La persona da a la app de Claude acceso a `Zeldris/gvsd-data` si no lo tiene; luego, en una sesión en la nube de este repo, se adjunta con `add_repo` (escritura) y se corre `python3 -m gvsd init`: tiene que clonarlo y poder escribir en él (con el repo ya creado, `init` solo lee: la escritura hay que probarla aparte); si no hay credenciales para un segundo repo privado, se replantea el ADR 0001 antes de H3. Hecho (2026-12-05): primera prueba en la nube (`no_remote`; la sesión no puede crear repos, 403) y, en local, `init --create` creó `Zeldris/gvsd-data` privado con el commit `gvsd init` (comprobado el `gh repo create` real; repetir `init` da `created: false`).
- H2: el candado con `msvcrt` y los nombres de archivo del Repo de datos en Windows; lo comprueba la persona en H6, con el instalador.
- H2 (revisión del trozo A, leve): un alias `insteadOf` que apunte a github.com no pasa la comprobación de privacidad (`gvsd/privacy.py`); `derive_remote` acepta un `origin` de un solo componente (`gvsd/home.py`).
- H2 (revisión del trozo B, leve): con push y `_sync` fallidos el error dice «nothing written» aunque el push pudo llegar; `_clear_locks` y `_mark_synced` dejan salir `OSError` sin `GvsdError`; `git diff --cached --quiet` trata un 128 como «hay cambios» (`gvsd/datarepo.py`).
