# APP-4 · AppImage en ~/Desktop/galivelop-apps/ con el monograma (P-91m9e7)

## Goal

Cumplir la Petición `P-91m9e7` (de `galivelop-social-manage`, aceptada el 2026-12-21, Q-127 a): el AppImage vive en `~/Desktop/galivelop-apps/` y lleva el monograma GVSD como icono de archivo, menú y ventana.

## Scope

1. «Añadir al menú» escribe la entrada con `Icon=`, apuntando a una copia estable del monograma (los recursos de un AppImage solo existen mientras corre).
2. La ventana de la app y el `.exe` de Windows llevan el monograma (hoy sin icono, `docs/marca.md` R2).
3. Comprobar que AppImage, `.deb` e instalador NSIS usan el monograma, y dejar en `docs/marca.md` la regla: todo paquete lo lleva (archivo, menú, ventana, instalador), con el estado de R2 al día.
4. Documentar la regla: la orden de descarga deja el AppImage en `~/Desktop/galivelop-apps/` con nombre fijo y actualizar lo reemplaza ahí (`docs/build.md` en español, `README.md` en inglés).

## Acceptance

- [x] La entrada de menú lleva `Icon=` y el archivo existe (test que falla sin el arreglo).
- [x] La ventana y el `.exe` tienen icono.
- [x] `docs/marca.md` recoge la regla y el estado real.
- [x] La regla de la carpeta está documentada.
- [x] Check completo en verde.

## Files

`app/crates/gvsd-app/`, `app/crates/gvsd-setup/`, `app/Cargo.lock`, `docs/build.md`, `docs/marca.md`, `docs/records/pending.md`, `.github/workflows/release.yml`, `tests/test_assets.py`, `README.md`, `docs/tasks/APP-4.md`, `tools/cargo.sh`, `tests/test_cargo_wrapper.py`

## Change log

- 2026-12-21: creada al aceptar `P-91m9e7`. La persona añade: AppImage, `.deb` y `.exe`/instalador con el logo o monograma, según `marca.md`.
- 2026-12-21: hecha. «Añadir al menú» copia el monograma e `Icon=` lo nombra; la ventana lleva icono y `app_id`; `build.rs` (`winresource`, solo Windows) mete `icono.ico` en el `.exe`; regla en `docs/marca.md`; carpeta documentada; humo de `release.yml`. Lo de Windows y lo que hay que ver en la Deck, en `docs/records/pending.md`.

- 2026-12-21: `tools/cargo.sh` no encontraba la box (`distrobox list | grep -q` moría por SIGPIPE con `pipefail`); arreglado, con `tests/test_cargo_wrapper.py` (rojo sin el arreglo).

## Verification

- `tests/test_assets.py` y `app/crates/gvsd-app/tests/icon.rs`, en rojo sin el arreglo (`red-without-fix.sh`).
- Check completo de `AGENTS.md` en verde en la Deck (cargo en la box `gvade-build`).
- Sin ver: Windows, el CI de `release.yml` y los iconos en pantalla.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
