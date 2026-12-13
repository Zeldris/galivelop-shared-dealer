# VER-1 · Versión nueva: Notificación y botón que descarga, comprueba e instala

## Goal

Que una 0.3 instalada se entere de una versión nueva y se actualice con un botón, sin más pasos a mano. Diseño:
[`docs/design/v0.3.md`](../design/v0.3.md), decisión 5 y 11.

## Scope

1. **Comprobación** una vez al día, en el Vigía: `git ls-remote --tags` del repo público, solo etiquetas estables
   `vX.Y.Z`; mayor que la instalada → Notificación (una vez por versión) y aviso en la app.
2. **Botón** en la app: descarga con `ureq` + rustls (versión fijada) el paquete de la Release que corresponde y
   `SHA256SUMS`; si el hash no cuadra, no toca nada y lo dice.
3. **Instalar** según el paquete: AppImage, se sustituye el archivo (escritura atómica) y la app se reinicia; NSIS, se
   lanza el instalador; `.deb`, se abre con el instalador del sistema.
4. Tras actualizar, el primer arranque deja la CLI copiada, los lanzadores y el registro del Vigía al día (ya lo hace
   `install_cli` por versión; se comprueba).

Fuera: actualizar sin botón; versiones previas (`a`, `b`, `rc`).

## Acceptance

- [ ] Tests: lectura de etiquetas (estables, orden de versiones, ninguna mayor), elección del paquete por plataforma,
      hash que no cuadra sin tocar nada, sustitución atómica de la AppImage.
- [ ] Una 0.3 de prueba ve una versión mayor publicada y se actualiza con el botón en la Deck (AppImage) y en Windows
      (NSIS; la persona, o apuntado como pendiente). **Aplazado (la persona, 2026-12-13):** la v0.2.0 no trae el
      actualizador y no se publica una etiqueta solo para probar; se comprueba la primera vez que haya una versión
      mayor que la v0.3.0 publicada.
- [ ] El check completo en verde.

## Files

`app/crates/gvsd-app/src/` (aviso y botón), un módulo nuevo de versión y descarga, `app/crates/gvsd-app/Cargo.toml`,
`app/Cargo.lock`.

## Change log

—

## Verification

Tests de Rust con un servidor y etiquetas falsas; la actualización real, en la Deck y en Windows por la persona, con
una etiqueta de prueba (prerrelease no vale: el Vigía no la mira; se decide al llegar).

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
