# Compilar y probar la app

La app de escritorio (H5, [`design/h5-app.md`](design/h5-app.md)) es un workspace de Rust en `app/`, con la
versión de Rust fijada en `app/rust-toolchain.toml`. Todo se corre desde la raíz del repo con `tools/cargo.sh`, que
ejecuta cargo siempre dentro de `app/`:

```sh
bash tools/cargo.sh build
bash tools/cargo.sh run -p gvsd-app
bash tools/cargo.sh test --workspace --locked
bash tools/cargo.sh fmt --all --check
bash tools/cargo.sh clippy --workspace --all-targets --locked -- -D warnings
```

Las tres últimas forman parte del check del proyecto (`check` de `.claude/gw.json`).

## Dónde corre cargo

- Si hay `cargo` y un enlazador `cc` en el PATH, se usa ese.
- Si no (la Steam Deck: aunque tenga `cargo` de rustup, no tiene `cc`), se entra en la box de distrobox `gvade-build`, la misma que la del ADE. Si no existe, se crea:

  ```sh
  distrobox create --name gvade-build --image docker.io/library/archlinux:latest
  distrobox enter gvade-build
  sudo pacman -Syu --needed base-devel git clang pkgconf fontconfig freetype2 libxkbcommon mesa vulkan-intel \
      vulkan-radeon ttf-dejavu rustup
  rustup default stable
  ```

- El sistema y la box comparten `app/target`: un `cargo` del sistema sin `cc` reutilizaría binarios de la box, enlazados
  con otra glibc, y no arrancarían; por eso hace falta `cc` para usar el del sistema.
- `test` usa un `TMPDIR` propio en `~/.cache/gvsd-test.XXXXXX`, que se borra al acabar.

La primera compilación tarda unos minutos (Skia); las siguientes reutilizan `app/target/`.

### Espacio en disco de `app/target`

`app/Cargo.toml` recorta la depuración del perfil `dev` (también lo usa `test`): `debug = "line-tables-only"` en el
código propio y `debug = false` en las dependencias, que son casi todo el tamaño. Los fallos de test y los backtraces
siguen dando archivo y línea del código del workspace; solo un depurador (gdb, lldb) pierde las variables. Para
depurar con uno, `CARGO_PROFILE_DEV_DEBUG=2` en esa orden (recompila).

Cada worktree tiene su `app/target`. Se borra al cerrar el PR de su rama (`rm -rf app/target` en ese worktree, o
`bash tools/cargo.sh clean`), antes de quitar el worktree; nunca el `app/target` de otro. No se comparte un
`CARGO_TARGET_DIR`: los binarios de test guardan la ruta del worktree donde se compilaron y fallan si se borra.

## Binarios para la Deck

Los binarios compilados en la box enlazan con la glibc de Arch y no arrancan en SteamOS: el binario que se usa en
la Deck sale del CI: `.github/workflows/app-binary.yml` lo compila en `--release` en cada push que toca `app/` y lo
sube como artefacto `gvsd-app-linux-x86_64` (30 días). Para probarla en la Deck: `bash tools/start.sh` (con `--update`, baja antes el último binario del CI de la rama, o el de `main` si la rama no tiene ejecuciones o con HEAD separado;
sin `gvsd` en el PATH, usa la CLI de este repo). Para que un agente vea la app: `bash tools/shot.sh <hoja.png> [repos|buzon|mensajes|detalle]...` la abre,
recorre esas vistas sin pulsar acciones y deja una sola hoja a media resolución (`SHEET_SCALE=1`, a tamaño
completo; `tools/sheet.sh` monta capturas sueltas). Para bajar el binario a mano:

```sh
run=$(gh run list --workflow app-binary.yml --branch <rama> --status success --limit 1 --json databaseId -q '.[0].databaseId')
gh run download "$run" -n gvsd-app-linux-x86_64 -D ~/.local/bin && chmod +x ~/.local/bin/gvsd-app
```

## La AppImage en la Deck

La AppImage vive en `~/Desktop/galivelop-apps/GVSD-linux.AppImage`, con ese nombre fijo (la carpeta de las
aplicaciones de la familia). Se baja de la GitHub Release y la misma orden la actualiza, reemplazándola ahí:

```sh
dir=~/Desktop/galivelop-apps && mkdir -p "$dir" \
  && gh release download -R Zeldris/galivelop-shared-dealer -p '*.AppImage' -O "$dir/GVSD-linux.AppImage.new" --clobber \
  && chmod +x "$dir/GVSD-linux.AppImage.new" && mv "$dir/GVSD-linux.AppImage.new" "$dir/GVSD-linux.AppImage"
```

La actualización desde la propia app también reemplaza el archivo en su sitio, sin cambiarle el nombre.

Al abrirla, la vista Preparación comprueba Python, git, la CLI copiada, el `gvsd` del PATH y el Repo de datos.
«Añadir al menú» (solo en la AppImage) escribe `~/.local/share/applications/gvsd-app.desktop` con la ruta de la
AppImage y el monograma como icono; si se mueve, se vuelve a pulsar. Para el modo juego: en el modo escritorio, Steam → «Añadir un juego que
no es de Steam» → elegir la AppImage (o la entrada del menú).

## Fixtures de contrato

`gvsd-client` lee los documentos de `gvsd --json` con los tipos de `src/contract.rs`. Sus tests deserializan las
fixtures de `app/crates/gvsd-client/tests/fixtures/*.json`, que no se escriben a mano: las genera
`tests/test_app_fixtures.py` con la CLI real sobre un remoto local, las valida contra los esquemas de `gvsd/schemas/`
y cambia lo que varía en cada ejecución (ULIDs y sus ids cortos, instantes, shas, la carpeta del test) por
marcadores fijos. Ese test falla si la CLI da otra cosa que lo guardado: un cambio de contrato rompe primero en
Python. Tras revisar que el cambio es el que se quería, se regeneran con:

```sh
GVSD_WRITE_FIXTURES=1 python3 -B -m unittest tests.test_app_fixtures
```

y se ajustan los tipos y los tests de Rust a lo nuevo. Los tests del lanzador usan un `gvsd` falso (un script de
shell en el `TMPDIR` del test) y solo corren en Unix.
