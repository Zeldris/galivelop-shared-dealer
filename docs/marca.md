# Marca de GVSDealer

La marca canónica de la familia es `../Portal-Galivelop/docs/marca.md`: **lo que no está aquí se toma del Portal**. El
modelo para una app de escritorio es `../galivelop-ade/docs/marca.md`. Esta hoja solo añade lo que GVSDealer cambia o
el Portal deja abierto. Decisiones: Q-45 a Q-47 en [`questions.md`](questions.md). Cada fila dice si es del Portal o
propia.

## Nombre y monograma

- Nombre: **GVSDealer** (Galivelop Shared Dealer); monograma **GVSD**, la forma de §J «Monogramas» del Portal
  (cuadrado de 128 con chaflán de 28 arriba a la derecha, acento de fondo, trazo blanco).
- El Portal lo dibujó con el celeste de la casa, provisional; con el acento de abajo hay que redibujarlo
  (recurso R1).

## Acento (Q-45 a, Q-47 a)

Azul acero, **matiz OKLCH 248**, croma 0,13: el hueco entre el celeste del Portal (233) y Workflow (263). Los huecos
más anchos de la familia no sirven: ámbar (78-116, choca con «esperando»), magenta (320-356, es `--peligro`) y rojo
(3-33, la familia no lo usa). Tonos con la regla OKLCH del Portal (luminosidad en pasos de 0,005 hasta 4,5:1).

| Tono | Hex | Uso | Contraste |
|---|---|---|---|
| Vivo | `#4391d7` | marcador activo, borde de selección, filete bajo la barra | tinta `#13212b` sobre él 4,90:1 |
| Oscuro (texto en tema oscuro) | `#4391d7` | texto de acento en oscuro | 5,41 sobre `--fondo`, 5,01 sobre `--superficie`, 4,73 sobre `--superficie-2` |
| Hondo (texto en tema claro) | `#2577bb` | texto de acento en claro; bloques con texto blanco | 4,61 sobre `--papel`; blanco sobre él 4,74 |

- El acento marca la vista activa, el título y la selección. **No significa nada**: los estados tienen sus colores.
- En claro, el texto de acento nunca va sobre `--superficie-2` (4,35:1).

## Temas

- La app sigue el tema del sistema; **si el sistema no da ninguno, oscuro** (como el ADE, contra la regla 1 del
  Portal: herramienta de ratos largos, en la Deck). El cambio de tema con la app abierta se aplica al momento.
- **Interruptor en Ajustes** (MARCA-3): Sistema (por defecto, lo de arriba), Claro u Oscuro; la elección manda sobre el
  sistema, se aplica al instante y se guarda en `state.json` (`theme`: `light` o `dark`; con Sistema no se escribe).
- De dónde sale el tema (comprobado el 2026-12-11 en el código de `~/.cargo/registry`, versiones de `app/Cargo.lock`):
  - Windows y macOS: winit 0.30.13 (`platform_impl/windows/window.rs` y `platform_impl/macos/window_delegate.rs`,
    `theme()`).
  - Linux, la Deck incluida: winit no da el del sistema (`platform_impl/linux/x11/window.rs`, `theme()` es `None`;
    `linux/wayland/window/state.rs`, solo el que ponga la propia app, y no hay `ThemeChanged`). La app lee
    `org.freedesktop.appearance color-scheme` del portal XDG con mundy 0.2.3 (`src/freedesktop/mod.rs`: `1` oscuro,
    `2` claro, otro valor sin preferencia; escucha `SettingChanged`), al arrancar sin esperar la respuesta y mientras
    corre. Sin preferencia, sin portal, sin D-Bus o con error, oscuro.
- Neutros del Portal tal cual:

| Token | Oscuro | Claro |
|---|---|---|
| `--fondo` | `#0d171e` | `#fbfcfd` |
| `--superficie` | `#111f29` | `#ffffff` |
| `--superficie-2` | `#16242e` | `#f1f6f9` |
| `--borde` | `#2b3d49` | `#b9cbd6` |
| `--tinta` | `#e6eef3` | `#13212b` |
| `--tinta-2` | `#9fb2bf` | `#4a5c69` |
| `--texto-3` | `#7d919e` | `#5a6d7a` |

- El acento en claro: texto en `#2577bb` (nunca sobre `--superficie-2`); el marcador activo y el filete, en el vivo.
- Los campos de texto y las barras de desplazamiento son los de Freya, con su tema por defecto en los dos casos.

## Estados de un Mensaje

Siempre **icono y texto**, nunca solo color; el texto es el valor de la CLI tal cual (Q-43). Todos ≥4,5:1 sobre los tres
fondos de su tema.

| Estado | Icono | Color (oscuro) | Color (claro) | Origen |
|---|---|---|---|---|
| `open` | ○ | `--tinta-2` `#9fb2bf` | `#4a5c69` | propio |
| `seen` | ◐ | `--tinta-2` | `--tinta-2` | propio |
| `waiting` | ▲ | ámbar `#e0a526` | `#8a5a00` | GVTerm, vía ADE |
| `accepted` | ● | `--celeste` `#1aa6df` | `--celeste-hondo` `#0072a8` | Portal |
| `delivered` | ✓ | `--ok-texto` `#8fb09e` | `#3f5a4b` | Portal |
| `closed` | ✓ | `--texto-3` `#7d919e` | `#5a6d7a` | propio |
| `rejected` | ✗ | `--peligro` `#f27ab0` | `#a3135f` | Portal |
| `withdrawn` | – | `--texto-3` | `--texto-3` | propio |
| `published` | ◆ | `--tinta-2` | `--tinta-2` | propio |

- «sin actualizar» (`stale`): ▲ en ámbar. Un error de la CLI: ✗ en `--peligro`, con su código y su motivo.

### Respuesta de un Consumidor

En el Detalle de un Cambio de contrato, icono y texto como los estados, con el valor de la CLI tal cual: `pending` ○
`--tinta-2`, `seen` ◐ `--tinta-2`, `agreed` ✓ `--ok-texto`, `objected` ✗ `--peligro` (una Objeción es un rechazo, no un
fallo, pero se lee igual). Un valor que la app no conoce sale como vino, con ·.

## Notificaciones

Una línea por mensaje nuevo: «<Canal> de <Origen>: <título>», con el Canal en español (Petición, Aviso, Anuncio, Cambio de
contrato; uno desconocido, como lo escribe la CLI) y el Origen tal cual. Sin emoji ni exclamaciones; si hay más
mensajes que líneas, la última dice «y N más».

## Sin rojo

Como el ADE y GVTerm: el fallo, el rechazo y el peligro van en magenta `--peligro`, siempre con ✗.

## Tipografía

Del Portal y el ADE: **JetBrains Mono** para la interfaz, ids, repos, fechas y tablas; **Literata** para el Cuerpo de un
Mensaje; Big Shoulders no se usa (no hay titulares grandes). Escala compacta: 12 / 14 / 18 px (`TEXT_SMALL`, `TEXT`,
`TEXT_TITLE`). Las dos van dentro del binario (`app/crates/gvsd-app/assets/fonts/`, variables, con su licencia
OFL), y la del sistema queda de respaldo.

## Formas y medidas

- Esquinas rectas en todo (nada de `corner_radius`) salvo el **chaflán de 10 px de los botones**: la esquina de arriba
  a la derecha cortada a 45°, como `theme::chamfer` del ADE (de donde viene). Lo dibuja `tokens::chamfer`, con el
  borde de 1 px y el marcador del botón activo siguiendo el corte; las filas de las listas, rectas.
- Borde de 1 px `--borde`; ninguna sombra en la v0.1 (no hay capas flotantes).
- Diseñada a **1280×800** (la Deck), usable desde 960×600; la ventana abre a 1280×800. Objetivo táctil de **44 px**
  de alto en botones y filas.

## Movimiento

Nada se mueve solo: sin ruedas de carga ni parpadeos; «cargando» es texto. Sin transiciones en la v0.1.

## Voz

La del ADE: tú, frases cortas, los términos de [`GLOSSARY.md`](../GLOSSARY.md), sin exclamaciones ni emoji.

## Lo prohibido

La lista del Portal (resplandores, desenfoque, degradados, sombras difusas, colores fuera de los tokens), más el rojo,
un estado solo por color y darle significado al acento.

## Dónde se aplica

La ventana de `gvsd-app` y el README. Los colores viven en un solo sitio, `app/crates/gvsd-app/src/tokens.rs`, con el
origen de cada uno en un comentario; dos tests comprueban los contrastes de cada tema y otro rechaza colores escritos
fuera de ese archivo.

## Paquetes e instalador

Regla propia: **todo paquete lleva el monograma GVSD** (R2) como icono de archivo, de menú, de ventana y del
instalador. Un formato o un instalador nuevo no se publica sin él.

| Dónde | De dónde sale |
|---|---|
| AppImage, el archivo | `.DirIcon` dentro de la imagen (`icons` de `[package.metadata.packager]`); el gestor de archivos solo lo pinta si tiene un miniaturizador de AppImage (AppImageLauncher, appimaged…) |
| AppImage, el menú | «Añadir al menú» copia `icono-256.png` a `~/.local/share/icons/hicolor/256x256/apps/gvsd-app.png` y la entrada lo nombra en `Icon=` |
| `.deb`, el menú | `Icon=gvsd-app` y los PNG en hicolor (`cargo-packager`) |
| Ventana | `icono-256.png` en el binario; en Wayland, el de la entrada `gvsd-app.desktop` (el `app_id` de la ventana), así que la AppImage lo muestra tras «Añadir al menú» |
| `gvsd-app.exe` y menú Inicio | `icono.ico`, que `build.rs` mete en el ejecutable |
| Instalador NSIS | `installer-icon` (R2), `header-image` (R4) y `sidebar-image` (R5) |

`release.yml` comprueba el icono en la AppImage, el `.deb` y el `.exe`; `tests/test_assets.py`, los archivos.

## Recursos para los generadores

Lo que la app necesita y no se dibuja a mano: se pasa al generador de imágenes (Galivelop IG); R1 lo hace el Portal. Voces: ninguna por ahora (ni la app ni el instalador suenan). Pedidos por `gvsd` el 2026-12-08: R1 al Portal (**P-2nwger**); R2 a R5 a Galivelop IG (**P-f74xyc**), que espera a R1.
Entregados y copiados aquí (H6): R2 a R5 de Galivelop IG (`79f673f`, `entregas/gvsdealer/`) y R1 del Portal
(`2539982`). Sustituyen al icono provisional de Q-54; `tests/test_assets.py` comprueba los que nombra
`app/crates/gvsd-app/Cargo.toml`.

La persona autoriza (2026-12-10) a pedir sin consultarle las imágenes que necesiten la app o el instalador a Galivelop
IG (`image-generator`) y las voces a Galivelop VG (`voice-generator`), como Petición con `gvsd send` (skill
`gvsd-send`), con el recurso añadido a esta tabla.

| # | Recurso | Medidas y forma | Dónde va | Estado |
|---|---|---|---|---|
| R1 | **Monograma GVSD** con el acento `#4391d7` | SVG 128×128, la forma de §J del Portal; lo redibuja `scripts/monogramas.py` del Portal cambiando el acento | Portal: `public/marca/monogramas/galivelop-shared-dealer.svg`; aquí, copia en `docs/marca/gvsd.svg` | entregado |
| R2 | **Icono de la app** | desde R1, fondo transparente fuera del cuadrado: PNG 32, 64, 128, 256 y 512 px y un `.ico` con 16, 24, 32, 48, 64 y 256 px (los pequeños, redibujados para que se lean, no solo reducidos) | `app/crates/gvsd-app/assets/icono-<lado>.png` e `icono.ico`; ventana, lanzador de la Deck y menú (AppImage, `.deb`), `.exe`, instalador y menú Inicio (NSIS) | entregado y puesto (APP-4): paquetes, menú, ventana, `.exe` e instalador (§Paquetes e instalador); lo de Windows, sin ver en máquina |
| R3 | **Arte de Steam** (si se añade como juego no Steam) | cápsula 600×900, cabecera 460×215, fondo 1920×620; grabado de la familia con el acento | `docs/marca/steam/` | entregado: cápsula, cabecera y fondo, más `r3-cabecera-q2013.png` (el grabado de partida) |
| R4 | **Cabecera del instalador** (NSIS, páginas interiores) | BMP 24 bits 150×57, fondo blanco (la cabecera de NSIS lo es); R1 a la derecha, sin texto | `app/crates/gvsd-app/assets/instalador-cabecera.bmp` (`header-image` de `[package.metadata.packager.nsis]`) | entregado |
| R5 | **Lateral del instalador** (NSIS, páginas de bienvenida y final) | BMP 24 bits 164×314, fondo `--fondo` `#0d171e` (§Temas) con R1 arriba y el grabado de la familia, sin texto (NSIS escribe al lado) | `app/crates/gvsd-app/assets/instalador-lateral.bmp` (`sidebar-image`) | entregado |
