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

- Si hay `cargo` en el PATH, se usa ese.
- Si no (la Steam Deck), se entra en la box de distrobox `gvade-build`, la misma que la del ADE. Si no existe, se crea:

  ```sh
  distrobox create --name gvade-build --image docker.io/library/archlinux:latest
  distrobox enter gvade-build
  sudo pacman -Syu --needed base-devel git clang pkgconf fontconfig freetype2 libxkbcommon mesa vulkan-intel \
      vulkan-radeon ttf-dejavu rustup
  rustup default stable
  ```

- `test` usa un `TMPDIR` propio en `~/.cache/gvsd-test.XXXXXX`, que se borra al acabar.

La primera compilación tarda unos minutos (Skia); las siguientes reutilizan `app/target/`.

## Binarios para la Deck

Los binarios compilados en la box enlazan con la glibc de Arch y no arrancan en SteamOS: el binario que se usa en
la Deck sale del CI.
