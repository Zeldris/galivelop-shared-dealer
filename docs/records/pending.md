# Pendiente

Lo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita en este archivo.

## Pendiente

- H6 (inestable): `test_an_announcement_releases_a_waiting_request` falló una vez en el pre-push de `eae02a8` con OSError «Directory not empty» al limpiar su carpeta temporal; pasó en las demás ejecuciones. Mirar si limpia antes de que acabe un hijo.
- H2: el candado con `msvcrt` y los nombres de archivo del Repo de datos en Windows; lo comprueba la persona en H6, con el instalador.
- **CLI-1 (v0.2, barrido; retro de H3, P3):** cerrar los cuatro leves de `gvsd/cli.py` y `gvsd/context.py` marcados
  abajo con «→ CLI-1» (`repo add ""` y `--repo` ignorado, `inbox --ack` y `stale`, `.git` en `parse_repo`, mensaje
  «pass --repo» de `deliver`).
- **SKL-1 (v0.2, barrido; retro de H4, P1):** cerrar los dos leves de `gvsd/skillsinstall.py` marcados abajo con
  «→ SKL-1» (skill editada a mano que se pisa; versión de la marca sin comparar, `newer` y frontmatter vacío).
- H3 B1 (leve): `context.parse_repo` acepta `owner/nombre.git` como un Repo distinto de `owner/nombre` (el `origin` quita `.git`); quitar `.git` o rechazarlo. → CLI-1
- H3 B1 (leve): `gvsd repo add ""` llega a `resolve_repo` y da `unknown_repo` en vez de `usage`; y con nombre y `--repo` a la vez, `--repo` se ignora sin aviso. → CLI-1
- H3 B1 (leve): `home.derive_remote` rechaza un `origin` URL sin owner pero no el scp equivalente (`git@host:project.git` da `git@host:gvsd-data.git`).
- H3 B1 (leve): `datarepo._clear_locks` hace `unlink()` sin `missing_ok`: un candado de git que desaparece entre el glob y el borrado aborta la orden con `git`.
- H3 B1 (leve, privacidad): un `url.<x>.pushInsteadOf` puede mandar el push del Repo de datos a otro owner sin que lo vea la comprobación (`git ls-remote --get-url` no lo aplica); resolver la URL de push del `origin` del clon (`git remote get-url --push`).
- H3 B2+B3 (leve): `deliver --file` ignora el fallo de `git remote set-head origin --auto` (acaba en `not_pushed` aunque el archivo esté subido), no refresca un `origin/HEAD` viejo (rama por defecto renombrada) y `cat-file -e` acepta un directorio; resolver la rama con `ls-remote --symref origin HEAD` y exigir `blob`.
- H3 B2+B3 (leve): `deliver --repo o/r` fuera de un checkout dice «pass --repo»; decir que se ejecute desde un checkout del Destino. → CLI-1
- H3 B2+B3 (leve): `versions.expected_repos` solo filtra por alta las Esperas nuevas, no las ya escritas: una Espera sobre un Repo sin alta lanza `ls-remote` (hasta 10 s y aviso) en cada escritura.
- H3 B4 (leve): `inbox --ack` (`cli._run_inbox_ack`) lee con su propio fetch y la escritura vuelve a hacerlo: si falla el primero y la escritura sale bien, el documento lleva `stale: true` y un `synced` viejo, sin aviso en stderr; tomar `stale` de lo que usó la escritura. → CLI-1
- H4 (leve): `skillsinstall.install` da `updated` y pisa una skill con la marca de gvsd editada a mano aunque la versión sea la misma: compararla y no perder cambios locales (o decir en `h4-skills.md` que se descartan). → SKL-1
- H4 (leve): `skillsinstall.install` no compara la versión de la marca con la de gvsd: un gvsd más viejo reescribe skills que instaló uno más nuevo; no escribir y dar `newer`. Y `_FRONTMATTER` no casa un frontmatter vacío (`---\n---\n`). → SKL-1
- H5 (leve): la caché de Rust del CI (`rust-cache` en `.github/workflows/check.yml`) se calcula con el rustc del runner: falta un paso con la toolchain fijada antes de ella. Archivo del flujo: se pide a la persona o al flujo, no se toca aquí.
- H5 (leve): las fixtures de `gvsd-client` no tienen las respuestas de `accept`, `reject --reason`, `close` ni `withdraw`, e `InboxAck` no tiene uso ni fixture.
- H5 (leve): `blocking` está declarado en `gvsd-app` sin uso (lo usa el paso 3 de `h5-app.md`).
- H5 (leve): `cargo test` directo (sin `tools/cargo.sh`) deja `$TMPDIR/gvsd-fake-<pid>` sin borrar.
- H5 (pendiente, H6; quién: la persona; dónde: Windows): comprobar que la app encuentra `gvsd.exe` en el PATH (`find_program` con `PATHEXT`, probado solo en Linux con `search`).
- H5 B3 (leve): `save_error` solo se pinta en ReposView y `choose_repo` salta al Buzón: el aviso de no poder guardar `state.json` no se ve (`model.rs` `choose_repo`, `views.rs` ReposView).
- H5 B3 (leve): `channel_values`/`status_values` (`views.rs`) repiten a mano listas que están en el contrato: sacarlas de los enums de `gvsd_client::contract`.
- H5 B3 (leve): «sin actualizar» y error solo probados en el Buzón; faltan en Repos, Mensajes y Detalle (`tests/views.rs`).
- H5 B3 (leve): en el Detalle se ilumina siempre la pestaña Mensajes aunque se abriera desde el Buzón (`views.rs` `Bar`; usar `Model::back`).
- H5 B3 (observaciones): la recarga borra lo visible mientras carga; `content_height` no descuenta el párrafo de `save_error`; los filtros Origen/Destino solo recorren los Repos de `repo list`; `StateFile::save` no es atómico (`fs::write`); `Place` de los tests usa carpeta fija en `temp_dir()`.
- H5 B4 (leve): el aviso de la acción en el Detalle va fuera del scroll y `content_height` no resta su alto; con un error largo, el final del detalle queda fuera de la ventana (`views.rs` `DetailView`).
- H5 B4 (leve): faltan tests de UI de Responder desactivado con texto vacío o solo espacios, de la retirada desde `open` o `waiting` y de la retirada de un Aviso (`tests/views.rs`).
- H5 B4 (leve): las escrituras (ack, accept, reject, close, withdraw, reply) solo se prueban contra el `Gvsd` falso y el script falso del lanzador; ningún test de Rust corre el `gvsd` real (`app/crates/gvsd-app/tests/views.rs:589`, REVIEW.md «Tests»). Propuesta: una prueba de humo de `Launcher` contra `python3 -m gvsd` sobre un Repo de datos temporal con una escritura (`ack`), que se omite en local sin la CLI y falla en el CI.
- **MARCA-1 (v0.2):** tema claro de `gvsd-app` con los neutros claros del Portal (`docs/marca.md` §Temas); seguir el tema del sistema y, sin él, oscuro.
- **MARCA-2 (v0.2):** JetBrains Mono y Literata dentro del binario (OFL), en vez de pedirlas por nombre (`docs/marca.md` §Tipografía).
- **APP-1 (v0.2, barrido; revisión del bloque H5 marca):** cerrar los leves marcados abajo con «→ APP-1».
- H5 marca (leve): `tools/start.sh` escribe el envoltorio `#!/bin/sh` con `printf %q`, que con rutas no ASCII da `$'…'` y en dash no se expande; usar `#!/usr/bin/env bash` o comillas simples. → APP-1
- H5 marca (leve): `tools/start.sh` sin test (envoltorio con ruta con espacio y `ñ`; mensaje sin ejecuciones en verde); deja `$tmp` si falla la descarga (falta `trap`); con HEAD separado o rama sin ejecuciones no prueba `main`. → APP-1
- H5 marca (leve): `repo_short` de `views.rs` copia a medias `default_short` de `gvsd/ops.py` (sin minúsculas ni saneado; dos Repos sin alta con el mismo nombre se ven iguales); nombre completo sin alta, o `short` en `from`/`to` desde la CLI. → APP-1
- H5 marca (leve): fuentes en Windows: DirectWrite no resuelve `serif`/`monospace`; sin JetBrains Mono, `ID_WIDTH` (0,6 em por carácter) no cabe. Lo mira la persona en H6, en Windows, o se adelanta MARCA-2.
- H5 marca (leve): `app-binary.yml`, comentario de las glibc (26.04 pide 2.43, 24.04 pide 2.39) sin fecha ni fuente; añadir 2026-12-07 y `ldd --version`. → APP-1
- H6 bloque 1 (leve): `gvsd_home` de `home.rs` sin HOME/USERPROFILE (o vacío) da `.local/share/gvsd` relativo (y `~` = cwd) mientras Python cae a `expanduser("~")` y `abspath`; mismo respaldo y resultado siempre absoluto contra `cwd` (también la rama de `LOCALAPPDATA`).
- H6 bloque 1 (leve): `home.rs` expande `~\x` también en Linux, donde `expanduser` de POSIX no lo hace, y no normaliza `..` como `abspath`; aceptar `~\` solo con `Os::Windows`.
- H6 bloque 1 (leve): `temp()` de `gvsd-setup/tests/setup.rs` usa `/tmp/gvsd-setup-<pid>-<name>` predecible, con `remove_dir_all` y scripts ejecutables dentro; `CARGO_TARGET_TMPDIR` o carpeta única 700.
- H6 bloque 1 (leve): la sonda de `python.rs` con Python 2 imprime una tupla, `parse` la rechaza y sale `NotFound` en vez de `TooOld` (la Preparación dice «instala» y no «actualiza»); sonda con `sys.stdout.write('%s %d.%d %s\n' % …)`.
- H6 bloque 1 (leve): `tools/shot.sh`, el `trap` solo borra `$tmp`: si spectacle falla o la ventana no aparece en 120 s, la app lanzada con setsid queda abierta; `close_app` en el trap EXIT.
- H6 bloque 1 (leve): `tools/shot.sh`, `"${args[@]}"` vacío con `set -u` da «unbound variable» en bash < 4.4; `${args[@]+"${args[@]}"}`.
- H6 paso 4 (leve): `tools/shot.sh` captura Mensajes y Detalle a los 3 s del clic, con la lista aún en «Cargando…» (Detalle hace clic en una fila que no existe): esperar a que acabe la carga (sondear con `xdotool`/captura, o un `sleep` mayor tras abrir Mensajes).
- H6 bloque 1 (leve): `tools/shot.sh` y `tools/sheet.sh` sin test; `tests/test_sheet.py` sin pantalla (ffmpeg con 1, 2 y 3 imágenes, `SHEET_SCALE`, error de uso), omitido a la vista sin ffmpeg.
- H6 bloque 1 (observación): `home.rs` deja ganar siempre un `APPDIR` heredado (un .deb abierto desde una terminal de una AppImage se cree binario suelto; probar también `/usr/lib/<exe>`); `copy_tree` de `cli.rs` sigue enlaces sin guarda (un bucle desborda la pila); misma versión = no se copia (en desarrollo la Deck sigue con la CLI vieja; marca de contenido o borrar a mano); `Command::new("python")` no encuentra shims `.bat` (pyenv-win), que la Preparación debería decir; `shot.sh` cierra cualquier ventana «GVSDealer», `spectacle -a` captura la ventana activa y los clics no escalan con HiDPI.
- H6 paso 3b (Windows): `gvsd.cmd` y el `gvsd` de Git Bash en `%LOCALAPPDATA%\gvsd\bin`, y `add_to_user_path` (registro `HKCU\Environment` `Path` con `windows-sys`, conserva `REG_EXPAND_SZ` y avisa con `WM_SETTINGCHANGE`); comprobado solo con `cargo check`/`clippy` para Windows y la lógica pura en Linux: lo comprueba la persona en Windows (usuario con `ñ`: el `.cmd` usa `%LOCALAPPDATA%`/`%USERPROFILE%` para el prefijo, otra ruta con no ASCII o con `%` es el límite conocido; `gvsd --version` desde `cmd`, PowerShell y Git Bash en una terminal nueva).
- H6 bloque 1 (Windows): la sonda de Python y el lanzador matan su árbol con `taskkill /T /F` (`kill_group` de `gvsd-client`) y la sonda pide `PYTHONIOENCODING=utf-8`; comprobado solo con `cargo check` para Windows: lo comprueba la persona en Windows, con el instalador (`py -3` colgado no deja `python.exe`; usuario con `é` en la ruta).
- H5 marca (observación): `tokens::chamfer` crea un `RenderCallback` por render (Freya compara por puntero: repinta los botones); `tests/brand.rs` no ve `Color::WHITE`/`BLACK`/`TRANSPARENT`; el test de columnas usa 700 px y la ventana mínima es 960; `app-binary.yml` compila también con tags; el filete bajo la barra de `docs/marca.md` §Acento no está dibujado. → APP-1
- H6 paso 3 (leve): `launcher_dir` (launcher.rs:26-36) da una ruta relativa sin `HOME` (Linux) o sin `LOCALAPPDATA` ni `USERPROFILE` (Windows) y escribe en `./.local/bin`; arreglo: devolver `Option`/`Result` y negarse (misma raíz que el pendiente de `home.rs`).
- H6 paso 3 (leve): un lanzador con el contenido bueno pero sin bit de ejecución se salta y se da por `Ok` (launcher.rs:202); arreglo: comparar también el modo o llamar siempre a `set_mode`.
- H6 paso 3 (leve): `find_on_path` (launcher.rs) acepta en Unix un archivo sin bit de ejecución (sale `Foreign` cuando el shell lo salta); arreglo: exigir `mode & 0o111`.
- H6 paso 3 (leve): en Windows, `find_on_path` mezcla la búsqueda con `PATHEXT` (cmd, PowerShell) y la búsqueda sin extensión (Git Bash); arreglo: hacerlas por separado e informar del conflicto de cada una.
- H6 paso 3 (leve): `tools/cargo.sh:28,40`: con cargo pero sin `cc` ni la caja, el mensaje dice «cargo is missing» y se niega a correr `fmt`; arreglo: nombrar el enlazador `cc`.
- H6 paso 3 (leve): `tests/launchers.rs:22-27`: `temp()` usa una ruta predecible en `/tmp` (mismo defecto que el pendiente de `setup.rs`); arreglo: `CARGO_TARGET_TMPDIR` o carpeta única con permisos 700.
- H6 paso 3 (leve): `desktop.rs:53-58,70-73`: un carácter de control en el icono se achaca a la ruta de la AppImage; arreglo: validar el icono aparte.
- H6 paso 3 (leve): `write_atomic` (launcher.rs:141): el temporal solo lleva el pid, así que dos hilos chocan; arreglo: contador por llamada o `create_new`.
- H6 paso 3 (observación): `desktop.rs` ignora `XDG_DATA_HOME`; `NotOnPath` usa el PATH del proceso de la app (una AppImage abierta desde el menú puede no ver `~/.local/bin`); `write_atomic` no hace `fsync` y sustituye un symlink; el matcher `^mcp__.*github.*__` de `settings.json` y `__pycache__/` repetido en `.gitignore` vienen del flujo v0.10.2 (propuesta al flujo).
- H6 paso 4 (Windows): el binario de release sin consola (`windows_subsystem`), el PATH del usuario añadido por Preparación con su aviso de terminales nuevas y la búsqueda de `py -3`/`python`; lo comprueba la persona en su máquina Windows con el instalador NSIS.
- H6 paso 4 (Deck): la vista Preparación con la AppImage real (copia de la CLI a `~/.local/share/gvsd/cli/<versión>`, lanzador `~/.local/bin/gvsd`, «Añadir al menú» y el formulario de `init` contra el Repo de datos real); lo comprueba la persona en la Deck.
- H6 paso 4 (leve): `setup::System` (`facts`, `prepare`) sin prueba de humo contra el real: todos los tests usan un `Prepare` falso. Arreglo: `System.facts()` con `GVSD_HOME`/`PATH` temporales.
- H6 paso 4 (leve): `setup.rs` ~296: sin carpeta personal, la sonda de Python corre en `temp_dir()` (/tmp va primera en `sys.path`). Arreglo: dar Python por no encontrado o usar una carpeta 700 propia.
- H6 paso 4 (leve): `setup.rs` ~308: `CliFact::Copied` descarta `InstallOutcome.warnings` (en Windows, una copia vieja abierta se queda para siempre con la fila en ✓). Arreglo: ▲ con los avisos.
- H6 paso 4 (leve): `setup.rs` ~195/260: `on_path` puede ser nuestro propio lanzador de un arranque anterior, roto (sin Python o sin copia), y se ofrece como alternativa. Arreglo: no ofrecerlo si es nuestro y no hay copia, o probarlo con `--version`.
- H6 paso 4 (observación): un pánico en `job.run()` dentro de `unblock` deja `setup` en `Loading` para siempre (`catch_unwind` → informe con ✗); un fallo de `current_exe()` sale como `NoResources`; `app()` y `Client::Missing` ya solo los usan los tests de H5.
- H6 paso 5 (leve): `[package.metadata.packager]` sin `identifier`: cargo-packager pone `com.gvsd-app-author.gvsd-app` (no hay `authors`). Arreglo: fijar un identificador de la casa cuando se decida (lo usa NSIS en el registro y el `.desktop`).
- H6 paso 5 (leve): la ventana de la app, el `.exe` (y con él los accesos directos) y el desinstalador siguen sin icono; arreglo: `include_bytes!` en la ventana y `build.rs` con `winresource` (dependencia nueva) para el `.exe`.
- H6 recursos (observación): la plantilla NSIS no define `MUI_HEADERIMAGE_RIGHT`: la cabecera sale a la izquierda; mirarlo al probar en Windows.
- H6 recursos (Portal): `docs/marca/gvsd.svg` trae `aria-label` «Share Dealer» y `width`/`height` 512; corregir en el Portal.
- H6 bloque 2 (leve): `tools/shot.sh` `close_app`, `xdotool windowclose` dentro de `while read` sin `</dev/null`.
- H6 bloque 2 (observación): `release.yml` publica con `--generate-notes` y no usa `docs/releases/<etiqueta>.md`; `--notes-file` cuando exista (mientras, `gh release edit` a mano).
- H6 bloque 2 (observación): `release.yml` baja `AppRun` de una release mutable sin `sha256sum -c`, y el filtro de rutas no incluye `rust-toolchain*` ni `.claude/gw.json`.
- H6 bloque 2 (observación): `setup.rs` `report(facts)` lee `PATH` del proceso; un `bin_found` en `Facts` lo dejaría puro.
- P-d0qbrn (cerrada): tras `gart vendor`, cargar `gvsd/schemas/` con `Registry(folder, owner='gvsd')` y quitarles lo de «provisionales».
- H6 cierre (leve): `appimage.rs` `clean_appimage_env`, en una lista con alguna entrada de la imagen se quitan también las entradas vacías del usuario; quitar solo la que añade `AppRun` o decirlo en la doc.
- H6 cierre (leve): `release.yml` `paths` no incluye `app/crates/gvsd-app/src/main.rs` ni `gvsd-setup/src/lib.rs` (donde se aplica y exporta la limpieza del entorno); basta `gvsd-setup/src/**` más `main.rs`.
- H6 cierre (leve): ninguna prueba lanza un hijo a través del `AppRun` real; un paso de `release.yml` con `squashfs-root/AppRun` y un modo de prueba de gvsd-app que ejecute python3.
- H6 cierre (observación): `AppRun` hace `chdir` a `$APPDIR/usr` y la limpieza no lo deshace (un `GVSD_HOME` relativo caería en solo lectura); volver a `OWD`.
- **APP-2 (v0.2, barrido; retro del cierre de H6, Q-68):** leves de `gvsd-setup` y `setup.rs`: la sonda de Python en `temp_dir()` sin carpeta personal; `InstallOutcome.warnings` descartados en `CliFact::Copied`; `on_path` ofrece nuestro lanzador roto; `report(facts)` lee `PATH` del proceso; las rutas temporales predecibles de `tests/setup.rs` y `tests/launchers.rs`.
- H6 cierre (observación): `docs/design/h6-instalador.md` no cuenta la limpieza del entorno de `AppRun`.
