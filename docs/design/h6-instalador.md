# H6: primer arranque e instalador

Especificación de H6 de la v0.1 ([`ddd.md`](ddd.md) §6): empaquetar la app de H5 ([`h5-app.md`](h5-app.md)) con la
CLI dentro, publicarla desde el CI y que su primer arranque deje la máquina lista. Usa los términos de
[`GLOSSARY.md`](../../GLOSSARY.md). Decisiones de la persona: Q-48 a Q-53 de [`docs/questions.md`](../questions.md)
(todas «a»); las marcadas **(por defecto)** las tomó el agente y son revisables hasta publicar la v0.1.

**Cierra cuando:** la AppImage de la etiqueta `v0.1.0-a2` está instalada en la Deck y abre el Buzón con el Repo de
datos real tras su primer arranque, y la persona ha probado el instalador NSIS en Windows (o lo deja apuntado como
pendiente con quién y dónde, como permite `AGENTS.md` §Comprobar).

## Punto de partida (2026-12-08)

- El ADE no empaqueta aún (sin `cargo-packager` ni flujo de release): H6 abre el camino y el ADE podrá copiarlo.
- Del instalador de Tarkor se toma el patrón: **el instalador solo copia archivos**, por usuario y sin admin; lo demás
  lo hace el primer arranque de la app, con lo que se puede repetir y enseñar.
- `gvsd` lee sus datos con `Path(__file__)` (esquemas, locales de gart): va como carpeta, no como zipapp.
- SteamOS no trae `pip`; sí `python3`. `~/.local/bin` está en el PATH de la sesión de escritorio de la Deck.
- `cargo-packager` 0.11.8 (2025-11-27, la última): **la AppImage no se construye sin un icono cuadrado**
  (`AppImageSquareIcon`), y [`docs/marca.md`](../marca.md) §Recursos no tenía icono al diseñar esto (Q-54: provisional,
  sustituido por el definitivo, R2).

## La CLI va dentro (Q-48 a)

- El CI deja el paquete instalado en una carpeta con `python -m pip install --no-deps --target app/dist/python .`
  (la misma estructura que un `pip install`: `gvsd/` con `gvsd/_vendor/gart/`), y `cargo-packager` la lleva como
  recurso (`resources = [{ src = "…/app/dist/python", target = "python" }]`). Es solo biblioteca estándar: la misma
  carpeta vale para Linux y Windows.
- **Dónde están los recursos al correr (por defecto):** la app los busca ella, sin `cargo-packager-resource-resolver`
  (que con `current_format()` obliga a compilar una vez por formato): Windows (NSIS), junto al ejecutable; Linux con
  `APPDIR` en el entorno (AppImage), `$APPDIR/usr/lib/gvsd-app/`; Linux sin él (`.deb`), `/usr/lib/gvsd-app/`. Son las
  rutas que usa ese crate (0.1.2); la prueba de humo del CI comprueba que el paquete las respeta. Sin carpeta
  `python/` ahí, la app no lleva CLI (el binario suelto).
- **Primer arranque:** la app copia esa carpeta a `<GVSD_HOME>/cli/<versión>/` (copia a una carpeta temporal hermana y
  la renombra: un corte no deja una copia a medias) y borra las otras versiones de `cli/`. Si la de su versión ya
  está, no copia nada. `GVSD_HOME` se resuelve como en `gvsd/home.py` (la variable, o `~/.local/share/gvsd` en Linux y
  `%LOCALAPPDATA%\gvsd` en Windows).
- La copia hace falta también fuera de la AppImage: los recursos de una AppImage solo existen mientras corre, y los
  lanzadores del PATH (abajo) tienen que sobrevivir a la app.
- **Python:** el del sistema, 3.10 o más. En Linux, `python3`; en Windows, por orden `py -3`, `python` y `python3`,
  aceptando el primero que responda a `-c "import sys; print(sys.version_info[:2] >= (3, 10), sys.executable)"` en 10 s;
  el `python.exe` de `WindowsApps` (el que abre la tienda) no responde y se salta. Se guarda la ruta absoluta de
  `sys.executable`, no `py`.

## Qué `gvsd` usa la app (Q-49 a)

Por orden: `GVSD_BIN` si está (desarrollo, `tools/start.sh`); si no, su copia, con `<python> -m gvsd` y
`PYTHONPATH=<GVSD_HOME>/cli/<versión>`; sin copia (el binario suelto de `app-binary.yml` no lleva recursos), el
`gvsd` del PATH, como en H5.

- `gvsd-client` pasa de «un ejecutable» a **programa + argumentos previos + entorno**; el resto de la llamada
  (opciones, `--`, posicionales, `--json`, `--via gvsd-app`, carpeta temporal) no cambia.
- **En Windows la app nunca lanza un `.cmd`**: Rust escapa mal (o rechaza) argumentos de texto libre hacia `cmd`, y
  `reply` lleva texto libre. Lanza `python.exe` directamente.
- **En Windows, sin consola:** el binario de release lleva `#![windows_subsystem = "windows"]` y cada proceso hijo
  (Python, git) se lanza con `CREATE_NO_WINDOW`, o abriría una ventana negra por llamada **(por defecto)**.

## `gvsd` en el PATH para los agentes (Q-50 a)

El gancho de inicio y las skills de H4 llaman a `gvsd` del PATH. El primer arranque pone un **lanzador propio** que
apunta a la copia:

- Linux: `~/.local/bin/gvsd`, un `#!/bin/sh` con las rutas entre comillas simples (no `printf %q`: ver APP-1).
- Windows: en `%LOCALAPPDATA%\gvsd\bin\`, `gvsd.cmd` (para `cmd` y PowerShell) y `gvsd` sin extensión, en `sh` (Git
  Bash no usa `PATHEXT`: es lo que usa Claude Code en Windows); esa carpeta se añade al PATH **del usuario** (registro
  `HKCU\Environment`, con aviso de que solo lo ven las terminales nuevas).
- Cada lanzador lleva una línea marca (`gvsd-app launcher`). Si ya hay un `gvsd` en el PATH **sin** esa marca, no se
  toca: la vista Preparación dice cuál es y que la app no lo usa. Si la carpeta (`~/.local/bin`) no está en el PATH,
  Preparación da la línea para añadirlo; la app no edita `~/.bashrc`.
- Un lanzador propio roto (su Python o su copia ya no están) no se ofrece como el `gvsd` del PATH que usa la app.
  Linux le pide `--version`; Windows comprueba que existe lo que nombra, sin ejecutarlo. Las entradas relativas del
  `PATH` (`.`) no cuentan.
- `gvsd --version` (nuevo) imprime la versión: la usa Preparación para decir qué versión tiene el `gvsd` ajeno.

## Vista Preparación (Q-51 a)

Una vista más de la barra. La app abre en ella mientras falte algo **necesario**; si no, abre en el Buzón como hasta
ahora. Cada comprobación lleva icono y texto (✓ / ✗ / ▲, como los estados de `docs/marca.md`) y, si falla, cómo
arreglarla:

| Comprobación | Necesaria | Si falla |
|---|---|---|
| Python 3.10 o más | sí | Linux: instalarlo con el gestor del sistema; Windows: `winget install Python.Python.3.13` o python.org, y volver a abrir |
| git | sí | Windows: `winget install Git.Git`; Linux: el gestor del sistema |
| CLI copiada | sí (salvo `GVSD_BIN` o un `gvsd` del PATH sin copia) | el error de la copia; «este binario no lleva la CLI» en el binario suelto; ▲ si está copiada pero no se pudo borrar algún resto de `cli/` (ruta y causa) |
| `gvsd` en el PATH | no (▲) | otro `gvsd` (ruta y versión) que no se toca, o la carpeta que falta en el PATH |
| Repo de datos | sí | el formulario de abajo |

- **Repo de datos:** se da por listo si `gvsd repo list` responde; con `no_data_repo`, `no_remote` u otro error, la vista
  enseña su código y un formulario: el remoto (`owner/nombre`, URL o ruta) y «Crearlo si no existe» (solo
  `github.com`, con `gh`), que lanza `gvsd init --data <remoto> [--create]`. El resultado de `init` se pinta con su
  esquema (fixture nueva en `test_app_fixtures.py`).
- **Linux, solo si corre como AppImage** (`APPIMAGE` en el entorno): botón «Añadir al menú», que escribe
  `~/.local/share/applications/gvsd-app.desktop` con `Exec` a esa ruta. Si se mueve la AppImage, se vuelve a pulsar.
  Añadirla a Steam (modo juego) lo hace la persona desde el escritorio; se documenta en `docs/build.md`.
- «Volver a comprobar» repite todo; la copia y los lanzadores se rehacen solo si faltan o son de otra versión.
- Las comprobaciones lanzan procesos: corren fuera del hilo de la interfaz, como las llamadas de H5.

## Publicar (Q-52 a)

`.github/workflows/release.yml`:

- **Disparadores:** una etiqueta `v*` publica; un push fuera de `main` que toca el empaquetado (filtro de rutas) y
  `workflow_dispatch` solo dejan los paquetes como artefactos (Q-62 a: `workflow_dispatch` da 404 mientras
  `release.yml` no esté en `main`, así que no sirve para probarlo en la rama).
- **Trabajos:** `check` (el de `check.yml` por `workflow_call`, D63) y, con `needs: check`, `package` en matriz:
  `ubuntu-24.04` (AppImage y `.deb`; la glibc de 24.04 arranca en SteamOS, `app-binary.yml`) y `windows-latest`
  (NSIS con `installer-mode = "currentUser"`: en `%LOCALAPPDATA%\<producto>`, sin admin; `cargo-packager` baja NSIS
  3.09 él solo; acceso en el menú Inicio). Cada uno: preparar `app/dist/python`, compilar con
  `cargo-packager` 0.11.8 (`cargo install cargo-packager --locked --version 0.11.8`, en caché; la configuración en
  `[package.metadata.packager]` de `app/crates/gvsd-app/Cargo.toml`, con `version` explícita) y una **prueba de humo**: Linux extrae la AppImage (`--appimage-extract`) y
  corre `python3 -m gvsd --version` sobre sus recursos; Windows instala el NSIS en silencio (`/S`), comprueba los
  archivos y lo desinstala.
- **Con etiqueta:** un trabajo final sube los paquetes a una GitHub Release, marcada prerelease si la versión lleva
  `a`, `b` o `rc`. Lo hace `tools/publish-release.sh`: las notas son `docs/releases/<etiqueta>.md` (sin ese archivo,
  el flujo falla antes de compilar) y con los paquetes va su `SHA256SUMS`.
- Windows **sin firmar**: SmartScreen avisa; `docs/build.md` dice cómo seguir.
- Las acciones van fijadas por sha, como en `check.yml`.

## Versión (Q-53 a)

- La app y `gvsd` comparten versión: `gvsd.__version__ = "0.1.0a2"` y `app/Cargo.toml` `version = "0.1.0-alpha.2"`
  (`a` → `alpha`, `b` → `beta`, `rc` → `rc`).
- Un test de Python comprueba que casan; `release.yml` comprueba que la etiqueta (`v0.1.0-a2`, como la `v0.1.0-a1`
  existente) casa con las dos, y si no, falla diciendo cuál no casa.
- La etiqueta la crea el agente tras la confirmación de la persona, al fusionar H6 en `version/0.1.0`.

## Estructura (por defecto)

```text
app/crates/gvsd-setup/   sin UI: buscar Python y git, copiar la CLI, lanzadores del PATH, .desktop, GVSD_HOME
app/crates/gvsd-client/  gana programa + argumentos previos + entorno, CREATE_NO_WINDOW e `init`
app/crates/gvsd-app/     vista Preparación y elegir qué gvsd usar al arrancar
tools/version.py         comprueba que versión de gvsd, de Cargo y etiqueta casan (lo usan el test y release.yml)
```

`gvsd-setup` es una costura como `gvsd-client`: no sabe nada de Freya y se prueba con carpetas temporales.

## Tests

- `gvsd-setup`: Python falso (scripts que responden 3.12, 3.9, nada o tarde) para la búsqueda; la copia (de cero, ya
  hecha, otra versión que se borra, corte a medias que no deja copia); los lanzadores (rutas con espacio y `ñ` que de
  verdad se ejecutan en Linux; no pisa uno ajeno; reescribe el suyo de otra versión); el `.desktop`; `GVSD_HOME`.
- `gvsd-client`: un Python falso que comprueba argumentos previos y `PYTHONPATH`; `init` contra su fixture.
- `gvsd-app`: Preparación pinta cada estado (✓, ✗ con su cómo, ▲); la app abre en ella si falta algo necesario; el
  formulario lanza `init` con lo esperado (cliente falso).
- Python: versiones que casan y `tools/version.py` con una etiqueta que no casa (comprueba el motivo).
- El CI: la prueba de humo de cada paquete.

**Lo que no se prueba aquí:** la AppImage instalada en la Deck con el Repo de datos real y el lanzador de Steam (la
persona, en la Deck); el NSIS, Python y git en Windows, el candado `msvcrt` y las fuentes (la persona, en su máquina
Windows: pendientes de H2 y H5 en `docs/records/pending.md`).

## Orden de trabajo

1. Versión compartida y `tools/version.py` con su test; `gvsd --version`.
2. `gvsd-client`: programa + argumentos previos + entorno, `CREATE_NO_WINDOW`, `init` y su fixture.
3. `gvsd-setup` con sus tests.
4. Vista Preparación y arranque en `gvsd-app`; `windows_subsystem`.
5. Configuración de `cargo-packager` y `release.yml` con la prueba de humo; probarlo con un push a la rama (Q-62 a).
6. Revisión del bloque (con `tools/shot.sh` y `tools/sheet.sh`, que entraron sin revisar), etiqueta `v0.1.0-a2` y
   prueba de la persona en la Deck y en Windows.
