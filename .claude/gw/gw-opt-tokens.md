<!-- galivelop-workflow v0.10.1 -->
# gw-opt-tokens — notas del proyecto

Las lee la skill `gw-opt-tokens` antes de proponer nada, y se actualizan cuando la persona aprueba un cambio. El flujo
las crea una vez; desde entonces son del proyecto.

## Herramientas que ya ahorran

<!-- Una línea cada una, con cómo se corre. -->
- `python3 .claude/gw/scripts/recover.py --state` y `--search "<texto>"`: recuperar lo que se llevó una
  compactación.
- `gw-orchestrate-dealer`: el trabajo de más de un paso, repartido a subagentes de contexto limpio.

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

## Ajustes en vigor

- Ventana de compactación automática: `CLAUDE_CODE_AUTO_COMPACT_WINDOW` en `.claude/settings.json`.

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
