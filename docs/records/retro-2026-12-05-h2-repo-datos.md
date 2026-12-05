# Retro 2026-12-05: H2, repo de datos y sincronización (`claude/actualizar-siguiente-i2mnhq`)

**Estado:** decidida por la persona el 2026-12-05: P2 a P5 aprobadas y aplicadas; P1 rechazada (en la nube no se
pueden desconectar los servidores MCP). Las dos propuestas al flujo, aprobadas y apuntadas abajo para `gw-harvest`.

Tramo medido: sesión `70dbd972` desde `fa1a762` (Q-27 a Q-29, Q-26 en local y en la nube, revisión antes de
`version/0.1.0`). Revisiones de bloque con `Findings:` en `5262a38`, `35f39c9`, `6fedc4a`, `6fd5292`; la revisión
final (desde `6fd5292`) dio un leve, apuntado en `docs/records/pending.md`. CI en verde en `2b75ede`. Sin desviaciones
(`task.py deviations` vacío).

## Gasto medido (`gw-opt-tokens`, `--since fa1a762`)

- Sesión principal (opus): 88 llamadas, contexto medio 99k (suelo 81k, techo 121k), 0 compactaciones (presupuesto 1);
  8,7 M de entrada (98 % caché), 35k de salida.
- **Arranque fijo ~73k por llamada: el 74 % de la entrada** (6,5 M). Era ~22k en DDD y ~31k en H1. Lo controlado por
  el proyecto (instrucciones, bitácora, conversación) es solo el 26 %.
- Subagentes: 4, todos en **opus**, 45 llamadas, 1,8 M de entrada. El `gw-worker` que aplicó Q-27 a Q-29 (28
  llamadas, 1,3 M) declara `model: sonnet` en `.claude/agents/gw-worker.md`: el encargo lo subió a opus.
- Lecturas repetidas: `docs/records/pending.md` 12 veces y `docs/handoff.md` 10 veces (≈340k arrastrados entre las
  dos); `recover.py --state` ya da lo que se buscaba en la mayoría.

## Qué falló

- **El fallo de privacidad (un 200 del proxy con el repo privado) solo salió al probar en la nube.** Los fakes de la
  consulta devolvían un código de estado, no una respuesta como la de la API; el test confirmaba la suposición del
  código. La revisión final vio que los fakes de `init` y del clon siguen sin probar `private: true`.
- **El reparto siguió en opus**, contra P1 de la retro de H1 (diseño en Opus, reparto en Sonnet).
- **P3 de la retro de H1 (desconectar MCP sin uso) sigue sin aplicar** y el arranque fijo se ha más que duplicado.

## Propuestas

### P1 (proyecto, la persona en el cliente): desconectar los servidores MCP sin uso

`claude-artifacts` y Claude Docs (y cualquier conector que este repo no use) para este proyecto; `/context` dice cuánto
pesa cada uno. Ahorro estimado: si el arranque vuelve a ~30k, ~43k × 88 llamadas ≈ **3,8 M de entrada por sesión**
(el 44 % de este tramo). Coste: unos clics. Riesgo: ninguno; `claude-code-remote` sí se usa (`add_repo`) y se queda.

### P2 (proyecto): los encargos de `gw-worker` no pasan `model`

En la bitácora, línea «Subagentes» del siguiente paso de H3: `gw-worker` sin `model` (toma `sonnet low` de su
definición) y se sube un peldaño solo tras un fallo. Ahorro: el worker de Q-27..29 en sonnet cuesta una fracción de
1,3 M en opus. Riesgo: más reintentos; lo vigila `metrics.py quality` (retries y findings por modelo) y la revisión de
bloque sigue en opus.

### P3 (proyecto): un fake de una API externa responde como la API

En `REVIEW.md`, «Reglas del proyecto»: «Un fake de un servicio externo devuelve el cuerpo que da el servicio real (o
una muestra guardada en `tests/`), no solo el código de estado; un fake que solo confirma la suposición del código es
un hallazgo (criterio)». Coste: una línea. Riesgo: ninguno.

### P4 (proyecto): barrido de leves en H3

Los leves abiertos por script: `gvsd/privacy.py` 3 (alias `insteadOf`, `RecursionError`, nombre de `http_status`, más
los fakes con `private: true`), `gvsd/datarepo.py` 3 (mensaje «nothing written», `OSError` sin `GvsdError`, 128 de
`git diff --cached`), `gvsd/home.py` 1. Una tarea al principio de H3 (sin id: no hay `plan` que dé `next-id`, y los `Q-` son preguntas)
que limpie `privacy.py` y `datarepo.py` (seis leves). Coste: un `gw-worker` sonnet. Riesgo: ninguno; revisión de
bloque.

### P5 (proyecto): cifras de H2 en `.claude/gw/gw-opt-tokens.md`

La referencia medida de arriba y, en «Costes conocidos», que `pending.md` y la bitácora se leen con
`recover.py --state` o `grep`, no enteros cada vez. Coste: tres líneas. Riesgo: ninguno.

## For Galivelop-workflow

- **Propuesta para el flujo:** `subagent-cap.py` avisa cuando una llamada a `gw-worker` pasa un `model` más caro que el
  de su definición sin que el encargo diga que es un reintento (aquí el worker corrió en opus sin fallo previo).
- **Propuesta para el flujo:** `measure.py` separa en el arranque fijo lo que pesa cada servidor MCP, para que la
  propuesta de desconectarlos dé la cifra por servidor.
