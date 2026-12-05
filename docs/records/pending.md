# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- H2 (Q-26): la persona comprueba en una sesión en la nube de este repo que `python3 -m gvsd init` clona el Repo de datos privado y escribe en él; si no hay credenciales para un segundo repo privado, se replantea el ADR 0001 antes de H3.
- H2: el candado con `msvcrt` y los nombres de archivo del Repo de datos en Windows; lo comprueba la persona en H6, con el instalador.
- H2 (revisión del trozo A, leve): un alias `insteadOf` que apunte a github.com no pasa la comprobación de privacidad (`gvsd/privacy.py`); `derive_remote` acepta un `origin` de un solo componente (`gvsd/home.py`).
- H2 (revisión del trozo B, leve): con push y `_sync` fallidos el error dice «nothing written» aunque el push pudo llegar; `_clear_locks` y `_mark_synced` dejan salir `OSError` sin `GvsdError`; `git diff --cached --quiet` trata un 128 como «hay cambios» (`gvsd/datarepo.py`).
- H2, decisión de la persona: `gvsd init` guarda en `config.json` el remoto con el token si lo traía (p. ej. un `origin` con proxy), y un token rotado quedaría viejo. Recomendado: no guardar un remoto con credenciales derivado del `origin`.
- H2, decisión de la persona: ¿normalizar `owner/nombre` a minúsculas? (hoy se rechaza la ruta que solo difiere en mayúsculas). ¿`owner/nombre` con proxy `…/git/o/r` debe conservar `/git/`? (recomendado: sí). `config.json` roto da `no_data_repo` y `a/b` es `owner/nombre` (recomendado: dejarlo).
