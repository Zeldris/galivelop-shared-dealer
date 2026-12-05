# La app de escritorio se hace en Freya, no en Tauri

La vista de GVSDealer es una app Rust sobre Freya, el mismo toolkit que el ADE, y se empaqueta con `cargo-packager`
(NSIS en Windows, AppImage y `.deb` en Linux). La app no tiene lógica de dominio: solo pinta y llama a la CLI
`gvsd` con `--json`, así que cambiar de toolkit no toca el núcleo.

## Considered Options

Medidas del ADE en la Steam Deck (`galivelop-ade/docs/research/footprint.md`, 2026-12-04, spike T1):

- **Tauri 2:** 307 MB de RAM en reposo (≈250 MB de WebKitGTK), 877 ms de arranque, y SteamOS no trae WebKitGTK.
  Era el patrón de los instaladores de Tarkor y de GVTerm; se descarta por peso.
- **iced 0.14:** 74 MB, 314 ms, API más estable; se descarta por no abrir un segundo stack de interfaz en el
  ecosistema.
- **Freya 0.5.4:** 60 MB, 295 ms, binario de 36 MB; riesgo de API inestable, acotado porque la app es delgada.
- **Página local servida por la CLI:** la más ligera, pero no es una app instalable.

## Consequences

- Se heredan las reglas del ADE para Freya: versión fijada, `Cargo.lock` con `--locked`, compilación en el box
  `gvade-build` y binarios del CI en Ubuntu 24.04.
- Windows no está medido (pendiente también en el ADE); si rompe los límites, se reabre esta decisión.
