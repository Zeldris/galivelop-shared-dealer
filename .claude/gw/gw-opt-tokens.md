<!-- galivelop-workflow v0.11.0 -->
# gw-opt-tokens — notas del proyecto

Las lee la skill `gw-opt-tokens` antes de proponer nada, y se actualizan cuando la persona aprueba un cambio. El flujo
las crea una vez; desde entonces son del proyecto.

## Herramientas que ya ahorran

<!-- Una línea cada una, con cómo se corre. -->
- `python3 .claude/gw/scripts/recover.py --state` y `--search "<texto>"`: recuperar lo que se llevó una
  compactación.
- `gw-orchestrate-dealer`: el trabajo de más de un paso, repartido a subagentes de contexto limpio.
- `bash tools/shot.sh <hoja.png> [vista]...`: ver `gvsd-app` con una orden y una lectura (hoja a media resolución;
  `tools/sheet.sh` monta capturas sueltas, `screenshotSheet.command`). Retro de H5, P1 de `gw-opt-tokens`.

## Costes conocidos

<!-- Lo que se ha visto que cuesta mucho en este proyecto (archivos grandes leídos enteros, salidas largas...). -->
- Servidores MCP sin uso (`claude-artifacts`, Claude Docs): en las sesiones en la nube **no se pueden desconectar**
  (retro de H2, P1 rechazada); el arranque fijo llegó a ~73k por llamada (74 % de la entrada en H2). No se vuelve a
  proponer: lo único que lo baja es hacer menos llamadas.
- Varios documentos largos leídos enteros en una orden (`ddd.md`, bitácora, `check.yml`): 535k arrastrados en H1.
  Se leen por secciones: `sed -n '/^## X/,/^## /p' <archivo>`.
- La forma de una clave de `.claude/gw.json` está en `.claude/gw/schema/gw.schema.json`:
  `grep -n '"<clave>"' -A20` en ese archivo, no leer el script que la usa (H1: ≈180k arrastrados).

- `docs/records/pending.md` y la bitácora se consultan con `recover.py --state` o `grep`, no enteros cada vez
  (H2: 12 y 10 lecturas, ≈340k arrastrados).
- Los encargos a `gw-worker` no pasan `model`: corre en el `sonnet low` de su definición y sube un peldaño solo tras
  un fallo (H2: un worker en opus gastó 1,3 M).

- Pese a la nota de arriba, en H3 se releyeron enteros `ddd.md` (9 veces, 308k arrastrados), la bitácora (28, 197k) y
  `pending.md` (14, 126k): la regla pasó a «Reglas del proyecto» de `AGENTS.md` (retro de H3, P1), que sí se carga.
- Los arreglos de una revisión van a un `gw-worker` sin `model` (sonnet), salvo ganchos, guardas o seguridad (H3: los
  de B1 corrieron en opus, 1,4 M; retro de H3, P2).

- En el diseño de un hito, `ddd.md` se lee por su índice (`grep -n '^## ' docs/design/ddd.md`) y luego solo las
  secciones que hagan falta, en una orden; no tramos de líneas que se solapan (H4: 6 lecturas, 141k arrastrados;
  retro de H4, P2).

- Capturas de la app leídas una a una: 7 en H5, ≈750k arrastrados (cada una 1,6k que se arrastra en cada llamada
  siguiente); se usa `tools/shot.sh` (arriba).
- Tramos solapados de un mismo documento (`docs/design/h5-app.md` 4 veces, 126k; ficha de marca del ADE 3, 90k):
  leer por secciones de una vez (regla de `AGENTS.md`).
- Encargos grandes a `gw-worker`: `CTR-3 A` hizo 122 llamadas con 94k de media (11,4 M, casi tanto como la sesión
  principal); se parten según `.claude/gw/gw-orchestrate-dealer.md` (retro v0.6, G1).
- Sondear un proceso en segundo plano con `tail` y `ps` en bucle: 108k arrastrados en `CTR-3`. Se lanza en segundo
  plano y se espera su notificación, o `Monitor` con una condición (retro v0.6, G3).

## Ajustes en vigor

- Ventana de compactación automática: `CLAUDE_CODE_AUTO_COMPACT_WINDOW` en `.claude/settings.json`.
- La implementación de un diseño cerrado se orquesta con la sesión en `sonnet medium`; opus, solo para el diseño o
  una causa no evidente (`gw-selector`; retro v0.6, G2, desde la v0.7).

## Referencias medidas

<!-- Cifras medidas con las que comparar: fecha, sesión, contexto medio, llamadas, total. -->
- 2026-12-05, sesión `cfad9b3e` (DDD inicial, solo documentación): principal opus 42 llamadas, contexto medio 96k
  (suelo 44k, techo 140k), 0 compactaciones, 4,05 M de entrada (97 % caché), 50k de salida; arranque fijo ~22k por
  llamada (23 %). Subagentes: 4 Explore sonnet, 27 llamadas, 0,96 M de entrada.
- 2026-12-05, sesión `52c56192` (H1, código repartido): principal opus 91 llamadas, contexto medio 117k (suelo 64k,
  techo 166k), 1 compactación, 10,7 M de entrada (79 % del total); arranque fijo ~31k por llamada (26 %). Subagentes:
  2 `gw-worker` y 3 `gw-reviewer` sonnet, 1 Explore haiku, 67 llamadas, 2,8 M de entrada, arranque medio 18k.
- 2026-12-05, sesión `70dbd972` desde `fa1a762` (H2, Q-26 a Q-29): principal opus 88 llamadas, contexto medio 99k
  (suelo 81k, techo 121k), 0 compactaciones, 8,7 M de entrada (98 % caché); arranque fijo ~73k por llamada (74 %).
  Subagentes: 4 en opus (2 `gw-worker`, 1 `gw-reviewer`, 1 general), 45 llamadas, 1,8 M de entrada.
- 2026-12-06, sesión `70dbd972` desde `dfd855e` (H3, B1 a B5): principal opus 157 llamadas, contexto medio 113k
  (suelo 88k, techo 144k), 1 compactación, 17,8 M de entrada (97 % caché); arranque fijo ~77k por llamada (68 %).
  Subagentes: 10 (5 `gw-worker` sonnet; en opus 1 `gw-worker`, 2 `gw-reviewer`, 2 general), 193 llamadas, 13,1 M.
- 2026-12-07, sesión `d8ec08e1` desde `216f115` (H5, app y marca): principal sonnet 141 llamadas, contexto medio 105k
  (suelo 65k, techo 135k de media; 165k en el primer tramo), 1 compactación, 14,9 M de entrada (98 % caché).
  Subagentes: 5 (2 `gw-worker` y 1 Explore sonnet; 1 `gw-reviewer` y 1 general opus), 101 llamadas, 5,2 M.
- 2026-12-19, sesión `ab5c1002` desde `371c88f` (v0.6, solo `CTR-3` y el cierre): principal opus 116 llamadas,
  contexto medio 114k (suelo 68k, techo 145k de media; 166k en el primer tramo), 1 compactación, 13,3 M de entrada.
  Subagentes: 11 sonnet (5 `gw-worker`, 5 `gw-reviewer`, 1 general), 312 llamadas, 20,5 M.
