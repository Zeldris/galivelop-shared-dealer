# APP-4 · AppImage en ~/Desktop/galivelop-apps/ con el monograma (P-91m9e7)

## Goal

Cumplir la Petición `P-91m9e7` (de `galivelop-social-manage`, aceptada el 2026-12-21, Q-127 a): el AppImage vive en `~/Desktop/galivelop-apps/` y lleva el monograma GVSD como icono de archivo, menú y ventana.

## Scope

1. «Añadir al menú» escribe la entrada con `Icon=`, apuntando a una copia estable del monograma (los recursos de un AppImage solo existen mientras corre).
2. La ventana de la app y el `.exe` de Windows llevan el monograma (hoy sin icono, `docs/marca.md` R2).
3. Comprobar que AppImage, `.deb` e instalador NSIS usan el monograma, y dejar en `docs/marca.md` la regla: todo paquete lo lleva (archivo, menú, ventana, instalador), con el estado de R2 al día.
4. Documentar la regla: la orden de descarga deja el AppImage en `~/Desktop/galivelop-apps/` con nombre fijo y actualizar lo reemplaza ahí (`docs/build.md` en español, `README.md` en inglés).

## Acceptance

- [ ] La entrada de menú lleva `Icon=` y el archivo existe (test que falla sin el arreglo).
- [ ] La ventana y el `.exe` tienen icono.
- [ ] `docs/marca.md` recoge la regla y el estado real.
- [ ] La regla de la carpeta está documentada.
- [ ] Check completo en verde.

## Files

`app/crates/gvsd-app/`, `app/crates/gvsd-setup/`, `app/Cargo.lock`, `docs/build.md`, `docs/marca.md`, `docs/records/pending.md`, `.github/workflows/release.yml`, `tests/test_assets.py`, `README.md`, `docs/tasks/APP-4.md`

## Change log

- 2026-12-21: creada al aceptar `P-91m9e7`. La persona añade: AppImage, `.deb` y `.exe`/instalador con el logo o monograma, según `marca.md`.

## Verification

—

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
