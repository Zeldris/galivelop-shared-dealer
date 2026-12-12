# El Buzón lo vigila un proceso sin ventana que arranca al iniciar sesión, no la app en la bandeja

Para que llegue una Petición y se vea sin abrir la app (criterio de la v0.3, [`roadmap-1.0.md`](../design/roadmap-1.0.md)),
el mismo binario de la app tiene un modo sin ventana, el Vigía (`gvsd-app --vigia`), que el sistema arranca al iniciar
sesión. El Vigía no levanta Freya: cada cierto tiempo llama a `gvsd inbox --json`, compara con lo que ya notificó y
enseña una Notificación del sistema. Es el único que notifica; la ventana, cuando está abierta, solo refresca su
vista. Como toda la app, no lee ni escribe el Repo de datos: llama a la CLI. Decidido por la persona el 2026-12-11
(Q-78 a Q-83).

## Considered Options

- **Solo la app abierta:** no cumple el criterio; nadie deja la app abierta todo el día.
- **La app sigue viva en la bandeja al cerrar la ventana:** Freya 0.5 no trae bandeja (haría falta otro crate y su
  propio bucle de eventos), mantiene en memoria la interfaz entera (60 MB medidos en la Deck, [ADR 0003](0003-app-en-freya-sin-tauri.md))
  y el modo Juego de la Deck no tiene bandeja.
- **Un programa aparte (otro binario, o `gvsd` en Python):** la CLI solo usa la biblioteca estándar y no puede
  enseñar Notificaciones sin llamar a herramientas de cada sistema; otro binario es otro paquete que versionar.

## Consequences

- La app registra el Vigía al iniciar sesión (Linux: XDG autostart; Windows: `HKCU\…\Run`) y lo rehace en cada
  arranque, para que siga la ruta de la AppImage o del instalado; un interruptor en Ajustes lo apaga y lo quita.
- Un solo Vigía por usuario (cerrojo en la carpeta de gvsd); al actualizar la app, el nuevo sustituye al viejo.
- La Notificación necesita una dependencia nueva de Rust; se fija la versión como las demás (`--locked`).
- Dos procesos (Vigía y ventana) llaman a la CLI a la vez: las lecturas ya lo permiten y las escrituras se reintentan
  ([ADR 0004](0004-escritura-solo-en-el-remoto.md)); el Vigía no escribe.
