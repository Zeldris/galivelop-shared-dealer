# Retro 2026-12-05: H1, esquemas y núcleo (`claude/h1-nucleo`)

**Estado:** aprobada por la persona el 2026-12-05. P1, P2 y P4 aplicadas; P3 aprobada, la aplica la persona en el
cliente; las cuatro propuestas al flujo aprobadas y apuntadas abajo para `gw-harvest`.

Sesión `52c56192` (y su continuación tras una compactación): especificación `docs/design/h1-nucleo.md` en la sesión
principal; código repartido a dos `gw-worker` (esquemas e ids; núcleo y Buzón) y revisado por tres `gw-reviewer`
(13 hallazgos aceptados: `Findings:` en `9ddc998`, `13f8782`, `337d305`). CI en verde en todos los commits mirados.
Sin desviaciones registradas (`task.py deviations` vacío) ni menores abiertos en `docs/records/pending.md`, así que no
hay barrido que proponer.

## Gasto medido (`gw-opt-tokens`, sesión `52c56192` entera)

- Sesión principal (opus): 91 llamadas, contexto medio 117k (suelo 64k, techo 166k), 1 compactación (el presupuesto
  era 1); 10,7 M de entrada (98 % caché), 49k de salida. Es el **79 %** de la entrada total (13,5 M).
- Arranque fijo ~31k por llamada (26 %), frente a ~22k en la sesión anterior: los servidores MCP sin uso siguen
  conectados y han crecido.
- Subagentes: 6 (2 `gw-worker`, 3 `gw-reviewer` en sonnet; 1 Explore en haiku), 67 llamadas, 2,8 M de entrada.
  Arranque medio 18k. El trabajo de código no pasó por la sesión principal: el reparto funcionó.
- Lo más arrastrado: una sola orden que leyó `ddd.md`, la bitácora y `.github/workflows/check.yml` (6,5k tokens,
  535k arrastrados, el 5 % de la entrada); y la búsqueda de cómo configurar `testMap` y `ciPython` leyendo
  `tests-for.py`, `gw.schema.json` (4 veces) y `.claude/gw.json` (5 veces): ≈180k arrastrados.

## Qué falló

- **La revisión de esquemas e ids no vio que el patrón `ulid` del esquema aceptaba más que `gvsd/ids.py`** (un id
  que empieza por 8-Z pasaba el esquema y hacía lanzar a `short_id`). Lo encontró la revisión de cierre, dos bloques
  después. Es la misma regla escrita en dos sitios: un caso de «Un dato, un sitio».
- **La sesión principal siguió en Opus tras acabar la especificación.** `gw-selector` ya dice que quien orquesta va
  en Sonnet `medium` salvo diseño; la especificación era diseño, el reparto y la revisión de lo que volvía no.
- `ci-status.py --wait <sha>` falló por argumentos (la forma es `--sha <sha> --wait`) y se repitió.
- La revisión de cierre dio un hallazgo ya resuelto (la línea «Instalar» de `AGENTS.md`, cambiada en `592351a`): un
  falso positivo que costó comprobarlo.
- El worker probó el rojo de sus tests con `git stash` a mano en vez de con `red-without-fix.sh`.

## Propuestas

### P1 (proyecto): H2 en dos sesiones, diseño en Opus y reparto en Sonnet

La bitácora de H2 dirá en su «Siguiente paso» qué modelo pide cada tramo: primero la especificación
`docs/design/h2-*.md` (Opus `high`, diseño); tras el `/clear`, la orquestación (Sonnet `medium`). La sesión principal
fue el 79 % del gasto con un contexto medio de 117k; en Sonnet, el mismo tramo cuesta una fracción. Coste: una línea
en la bitácora. Riesgo: decisiones que surjan a mitad del reparto; se paran como pregunta a la persona.

### P2 (proyecto): un solo patrón de ULID, comprobado por un test

Constante `ULID_PATTERN` en `gvsd/ids.py`, y un test en `tests/test_schemas.py` que exija que el `pattern` de `ulid`
de `gvsd.event.1` y `gvsd.inbox.1` sea igual a ella (los esquemas son JSON y no pueden importarla). Y en `REVIEW.md`
«Reglas del proyecto», para lo que un test no cubre: «Un campo que valida un esquema y lee el código acepta en los dos
lo mismo; un patrón más laxo que el parser es un fallo (criterio)». Coste: unas 10 líneas, un `gw-worker` sonnet low.
Riesgo: ninguno.

### P3 (proyecto, la persona en el cliente): desconectar los servidores MCP sin uso

Repite P2 de la retro anterior, que sigue sin aplicar: el arranque fijo ha pasado de ~22k a ~31k por llamada
(`claude-artifacts`, Claude Docs, `easel` y sus herramientas diferidas). A 91 llamadas, ~9k más por llamada son ~0,8 M
de entrada por sesión. Se desconectan para este proyecto en el cliente; `/context` muestra cuánto pesa cada uno.

### P4 (proyecto): apuntar las cifras en `.claude/gw/gw-opt-tokens.md`

La referencia medida de H1 (arriba) y dos costes conocidos: leer documentos largos por secciones (`sed -n '/^## X/,/^## /p'`),
nunca varios enteros en una orden; y que la forma de cada clave de `.claude/gw.json` está en
`.claude/gw/schema/gw.schema.json` (se busca la clave con `grep -n '"<clave>"' -A20`, no se lee el script que la usa).
Coste: cuatro líneas. Riesgo: ninguno.

## For Galivelop-workflow

- **Propuesta para el flujo:** `ci-status.py` debería aceptar el sha como argumento posicional (`ci-status.py <sha>
  --wait`) o decir en el error la forma `--sha <sha>`: aquí falló y se repitió la llamada.
- **Propuesta para el flujo:** `config.py explain <clave>` que imprima la descripción y un ejemplo de la clave desde
  `gw.schema.json`. Configurar `testMap` y `ciPython` obligó a leer el esquema cuatro veces y `tests-for.py`
  (≈180k tokens arrastrados).
- **Propuesta para el flujo:** el agente `gw-reviewer` comprueba cada hallazgo contra el archivo en `HEAD` antes de
  darlo (`git show HEAD:<ruta>`); aquí dio por abierto un cambio hecho ocho commits antes.
- **Propuesta para el flujo:** el encargo de `gw-orchestrate-dealer` ya pide `red-without-fix.sh`, pero el worker lo
  hizo a mano con `git stash`; que el `commit-msg` o `tests-for.py --run` recuerde la orden cuando el commit añade un
  test y lleva `Findings:`.
