# Retro 2026-12-05: DDD inicial (F1) y PR de `chore/gw-init`

**Estado:** aprobada por la persona el 2026-12-05. P1 y P3 aplicadas; P2 aprobada, la aplica la persona en el
cliente; las tres propuestas al flujo aprobadas y apuntadas abajo para `gw-harvest`.

Sesión `cfad9b3e`: repaso de los repos con cuatro subagentes Explore (sonnet), dos rondas de preguntas (Q-1 a Q-18),
glosario, ADR 0001-0003 y `docs/design/ddd.md`. Revisión de código de la rama: sin código propio, `Findings: 0`.
Sin desviaciones registradas (`task.py deviations` vacío) ni menores abiertos en `docs/records/pending.md`, así que no
hay barrido que proponer.

## Gasto medido (`gw-opt-tokens`, sesión entera)

- Sesión principal (opus): 42 llamadas, contexto medio 96k (suelo 44k, techo 140k), sin compactaciones; 4,05 M de
  entrada (97 % de caché), 50k de salida.
- Arranque fijo ~22k por llamada (23 % de la entrada): sistema, herramientas y servidores MCP.
- Subagentes: 4 Explore en sonnet, 27 llamadas, 0,96 M de entrada. La lectura de 30 repos no pasó por la sesión
  principal: el reparto funcionó.
- Lo más arrastrado: leer `SKILL.md` de domain-modeling y grilling con `cat` (65k arrastrados), el estado inicial
  (64k) y **tres búsquedas en el transcript de la sesión de `gw-init`** para recuperar la idea del proyecto (≈125k
  arrastrados).

## Propuestas

### P1 (proyecto): apuntar la referencia medida en `.claude/gw/gw-opt-tokens.md`

Las cifras de arriba como primera referencia, para comparar las sesiones de H1 en adelante. Coste: nulo. Riesgo:
ninguno.

### P2 (proyecto, la persona en el cliente): desconectar los servidores MCP que este repo no usa

Esta sesión cargó `claude-artifacts`, Claude Docs y `easel` y no usó ninguno; su parte del arranque fijo se paga en
cada llamada (se ve en `/context`). Desconectarlos para este proyecto en el cliente (denegar sus herramientas no los
quita del arranque). Ahorro estimado: lo que pesen en `/context` × llamadas por sesión. Riesgo: ninguno para este
proyecto; si un día hace falta uno, se vuelve a conectar.

### P3 (proyecto): punteros en `AGENTS.md` al diseño

`AGENTS.md` sigue con «Instalar: —» y «_(por rellenar)_». Añadir en «Reglas del proyecto» los punteros a
`docs/design/ddd.md`, `GLOSSARY.md` y `docs/adr/`, y la regla de que la CLI `gvsd` es la única que toca el repo de
datos. El stack y el check se fijan al empezar H1 (ya está en el roadmap). Coste: tres líneas. Riesgo: ninguno.

## For Galivelop-workflow

- **Propuesta para el flujo:** `gw-init` debería escribir en el repo (README o una sección «Idea» de la bitácora) la
  descripción del proyecto que da la persona al iniciarlo. Aquí vivía solo en la conversación de `gw-init` y la
  sesión siguiente tuvo que buscarla en el transcript con `recover.py --session` (tres llamadas, ≈125k tokens
  arrastrados).
- **Propuesta para el flujo:** el `private-check` solo corre en `pre-push`: una ruta personal en un documento nuevo
  bloqueó la subida y obligó a enmendar el commit. Correrlo también en `pre-commit` sobre lo preparado lo detecta
  antes y sin reescribir nada.
- **Propuesta para el flujo:** el aviso `other-repo-read.py` salta con
  `review-scope.py --workflow ../Galivelop-workflow`, la orden que el propio `AGENTS.md` manda correr antes de `main`;
  exceptuarla.
