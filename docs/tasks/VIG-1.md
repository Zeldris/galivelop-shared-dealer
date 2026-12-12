# VIG-1 · Vigía sin ventana y Notificación del Buzón

## Goal

Que llegue una Petición con la app cerrada y se vea una Notificación: el Vigía (`gvsd-app --vigia`, sin Freya)
arranca al iniciar sesión, mira el Buzón de todos los Repos cada cierto tiempo y notifica lo nuevo. Diseño:
[`docs/design/v0.3.md`](../design/v0.3.md), decisiones 1 a 4 y 7 a 9; [ADR 0005](../adr/0005-vigia-sin-ventana.md).

## Scope

1. **Núcleo puro de la vuelta** (testeable sin sistema): de la lista de Buzones y lo ya notificado, qué notificar
   (entradas y cambios de acción), el texto (Origen y título, hasta 3, «y N más») y lo notificado nuevo.
2. **Modo `--vigia`**: bucle sin ventana; `repo list`, el primer `inbox` con red y los demás con `--no-refresh`; sin red
   o con error, no notifica y sigue; cerrojo de una sola instancia en la carpeta de gvsd; lo notificado y su registro,
   en esa carpeta.
3. **Notificación** con `notify-rust` (versión fijada); al pulsarla, abre la app en el Buzón donde el sistema lo deje.
4. **Registro al iniciar sesión**: XDG autostart en Linux (con `$APPIMAGE`), `HKCU\…\Run` en Windows; se rehace en
   cada arranque de la app y se registra la primera vez que se abre la 0.3.
5. **Ajustes**: interruptor del Vigía (apagarlo quita el registro) y frecuencia (5 min por defecto, de 1 a 60).
6. **Ventana abierta**: refresca el Buzón al recibir el foco y con la misma frecuencia, sin hablar con el Vigía.

Fuera: bandeja del sistema; abrir el mensaje concreto desde la Notificación; versión nueva (VER-1).

## Acceptance

- [ ] Tests del núcleo de la vuelta: entrada nueva, cambio de acción, nada nuevo, más de 3, un Repo sin red; nunca
      escribe ni da Acuse.
- [ ] Tests del registro al iniciar sesión (contenido del `.desktop`, ruta de `$APPIMAGE`, quitarlo al apagar).
- [ ] Con la app cerrada, una Petición enviada desde otro Repo enseña la Notificación en la Deck (modo Escritorio).
- [ ] Lo mismo en Windows (la persona, apuntado como pendiente si no hay máquina).
- [ ] El check completo en verde.

## Files

`gvsd/core.py`, `gvsd/inbox.py`, el esquema `gvsd.inbox.1`, `tests/test_inbox.py`, `tests/test_schemas.py`, `app/crates/gvsd-client/src/contract.rs` (+ `tests/fixtures.rs`, `fixtures/inbox.json`), `app/crates/gvsd-setup/tests/setup.rs` y `app/crates/gvsd-client/src/launcher.rs` y `app/crates/gvsd-client/tests/launcher.rs` (`inbox --no-refresh`), `app/crates/gvsd-app/src/` (modo `--vigia`, Ajustes, refresco), `app/crates/gvsd-app/tests/views.rs`, un módulo nuevo para la vuelta y la Notificación,
`app/crates/gvsd-setup/src/` (registro al iniciar sesión), `app/crates/gvsd-app/Cargo.toml`, `app/Cargo.lock`.

## Change log

- 2026-12-11: punto 1 hecho, `app/crates/gvsd-app/src/vigia.rs` (`round`, `Notified`, textos en `strings.rs`); la primera vuelta con estado vacío notifica todo en una sola Notificación. El commit `8683f66` quedó atribuido a APP-3 por la marca de tarea; los archivos son de VIG-1.
- 2026-12-11: punto 2 hecho (`80a093c`), `vigia_run.rs`: bucle, cerrojo con `File::try_lock` de std (sin dependencias; un Vigía nuevo escribe su marca en `vigia.owner` y el viejo cede), ajustes en `vigia.json` (`{"enabled": bool, "minutes": n}`, lo que debe escribir Ajustes), estado en `vigia-notified.json`, registro `vigia.log`. `Launcher::inbox_no_refresh` en `app/crates/gvsd-client/src/launcher.rs`, porque el Vigía lee los Buzones de los demás Repos sin tocar la red. Notificador de momento a registro (`Notifier`). Sin probar: Windows (`try_lock`, `write_atomic`) y una vuelta real con Repos.
- 2026-12-11: revisión del bloque, 4 hallazgos arreglados (`10749dc`, `Findings: 4`): todos los Buzones con refresco (`--no-refresh` no resuelve etiquetas), campo nuevo `last_by` en `inbox` (`gvsd/core.py`, `gvsd/inbox.py`, esquema, `contract.rs`, `tests/test_inbox.py`, `tests/test_schemas.py`, `gvsd-setup/tests/setup.rs`) para no avisar de lo que la persona hizo (opcional en el Rust, `required` en el esquema porque el CLI siempre lo emite), el Vigía solo elige el CLI sin instalar, cerrojo que no pisa al Vigía vivo si falla. Con un CLI viejo sin `last_by` solo se ignoran ack→decide y decide→deliver.
- 2026-12-11: punto 3 hecho, `SystemNotifier` y `Logged` en `vigia_run.rs`: `notify-rust =4.19.0` (`default-features = false`, `z` = zbus puro, sin libdbus ni `images`), cableado en `--vigia`; `Logged` escribe en `vigia.log` lo que de verdad se enseñó. Sin acción al pulsar (abre la app donde el sistema lo deje). Sin probar: Notificación real en la Deck y en Windows.
- 2026-12-11: punto 4 hecho, `app/crates/gvsd-app/src/autostart.rs`: núcleo puro (`program` con `$APPIMAGE`, `desktop_entry`, `run_value`) y `apply_desktop` con carpeta inyectada; `sync(enabled)` (lo llamará Ajustes) escribe `~/.config/autostart/gvsd-vigia.desktop` o llama a `reg add/delete` en Windows; `sync_from_settings()` se llama al abrir la ventana (`main.rs`) y un fallo solo va a `vigia.log`. Sin probar: Windows (`reg`), ni el inicio de sesión real en la Deck.
- 2026-12-11: punto 5 hecho: Ajustes (`Screen::Settings`, `views::SettingsView`, pestaña «Ajustes») con interruptor del Vigía y frecuencia de 1 a 60 min (botones − y +; 5 por defecto). Lógica pura en `vigia_run.rs` (`Settings`, `clamp_minutes`, `VigiaDir::load_settings/save_settings` atómico); `Model::set_vigia_enabled/minutes` guardan `vigia.json` y llaman a `autostart::sync`, y el error se muestra en la vista. `sync` solo se llama con la carpeta de configuración real (los tests nunca registran). El Vigía en marcha ya relee `vigia.json` cada `TICK` (2 s), basta. Tests: unidad en `vigia_run`/`model` y de la vista en `tests/views.rs`. Sin probar: el registro real en la Deck y en Windows.
- 2026-12-11: punto 6 hecho: `model::refresh_due` (pura: foco ganado o intervalo cumplido, y nunca con una llamada en curso), `Model::window_refresh_due/window_tick` y `lib.rs::watch_window` (mira cada segundo el foco de la ventana y, si toca, hace el mismo `reload` del refresco manual, solo en el Buzón). La frecuencia es la de `vigia.json` guardada en el modelo (5 por defecto), con el Vigía apagado o no; no habla con el Vigía. Tests: unidad en `model.rs` y de la vista en `tests/views.rs` (foco con `is_app_focused`). Sin probar: el foco real en la Deck y en Windows.
- 2026-12-11: arreglos de la revisión del bloque (`Findings: 5`), `autostart.rs` y `model.rs`: `Exec=` del `.desktop` con `%` siempre duplicado y doble escape (`\\` + carácter) para `"` `` ` `` `$` `\`; rutas con carácter de control o no UTF-8 rechazadas; en Windows, `reg query` antes de `reg delete` (el código 1 ya no se da por «no existía»), argumentos puros testeados y `reg.exe` de `%SystemRoot%\System32`; activar el interruptor (y el primer registro al abrir la app) lanza `gvsd-app --vigia` desacoplado con lanzador inyectable (`no_launch` en tests); `change_vigia` asigna `vigia` solo si se guardó y llama a `sync`/lanzador solo si `enabled` cambia. Pendientes leves en `docs/records/pending.md`. Sin probar: `reg` y el lanzamiento desacoplado en Windows (no compila aquí), registro real en la Deck.
- 2026-12-12: probado en la Deck con el binario del CI (`aada963`) y `XDG_CONFIG_HOME` aislado: la app al abrirse registra `autostart/gvsd-vigia.desktop` (`Exec=` correcto) y lanza el Vigía; el Vigía arranca, toma el sitio del anterior y la primera ronda mostró la Notificación del sistema (`69 novedades`, registrada en `vigia.log`). La ronda tarda ~2 min con 11 Repos (~9 s por Buzón). Petición de prueba `P-s1r1rr` enviada y retirada. Sin probar: inicio de sesión real, foco, Windows. Leve: al parar por SIGTERM no deja línea de parada en el log.

## Verification

Tests de Rust para la vuelta y el registro. Las Notificaciones reales dependen de la máquina: la persona las prueba
en la Deck y en Windows con el binario del CI (`AGENTS.md` §Comprobar). En modo Juego no se ven (Q-84).

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
