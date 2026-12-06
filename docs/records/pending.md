# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- H2 (Q-26, resto): la primera escritura real de gvsd en el Repo de datos desde la nube (en H2 solo se comprobó el permiso con `git push --dry-run`); se ve con la primera orden de H3 que escriba.
- H2: el candado con `msvcrt` y los nombres de archivo del Repo de datos en Windows; lo comprueba la persona en H6, con el instalador.
- H3 B1 (leve): `context.parse_repo` acepta `owner/nombre.git` como un Repo distinto de `owner/nombre` (el `origin` quita `.git`); quitar `.git` o rechazarlo.
- H3 B1 (leve): `gvsd repo add ""` llega a `resolve_repo` y da `unknown_repo` en vez de `usage`; y con nombre y `--repo` a la vez, `--repo` se ignora sin aviso.
- H3 B1 (leve): `home.derive_remote` rechaza un `origin` URL sin owner pero no el scp equivalente (`git@host:project.git` da `git@host:gvsd-data.git`).
- H3 B1 (leve): `datarepo._clear_locks` hace `unlink()` sin `missing_ok`: un candado de git que desaparece entre el glob y el borrado aborta la orden con `git`.
- H3 B1 (leve, privacidad): un `url.<x>.pushInsteadOf` puede mandar el push del Repo de datos a otro owner sin que lo vea la comprobación (`git ls-remote --get-url` no lo aplica); resolver la URL de push del `origin` del clon (`git remote get-url --push`).
- H3 B2+B3 (leve): `deliver --file` ignora el fallo de `git remote set-head origin --auto` (acaba en `not_pushed` aunque el archivo esté subido), no refresca un `origin/HEAD` viejo (rama por defecto renombrada) y `cat-file -e` acepta un directorio; resolver la rama con `ls-remote --symref origin HEAD` y exigir `blob`.
- H3 B2+B3 (leve): `deliver --repo o/r` fuera de un checkout dice «pass --repo»; decir que se ejecute desde un checkout del Destino.
- H3 B2+B3 (leve): `versions.expected_repos` solo filtra por alta las Esperas nuevas, no las ya escritas: una Espera sobre un Repo sin alta lanza `ls-remote` (hasta 10 s y aviso) en cada escritura.
- H3 B4 (leve): `inbox --ack` (`cli._run_inbox_ack`) lee con su propio fetch y la escritura vuelve a hacerlo: si falla el primero y la escritura sale bien, el documento lleva `stale: true` y un `synced` viejo, sin aviso en stderr; tomar `stale` de lo que usó la escritura.
- H3 B4 (leve): `ops.ack_all` exige el alta del Repo antes de ver si hay algo que acusar: `inbox --ack` desde un Repo sin alta da `unknown_repo` aunque no escriba nada (afecta al gancho de inicio de H4); exigir el alta solo si hay Acuses que escribir.
