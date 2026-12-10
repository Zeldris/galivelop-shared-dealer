# Retro 2026-12-06: H4, skills `gvsd-send`/`gvsd-inbox` y Peticiones a gw y gart (`claude/actualizar-siguiente-i2mnhq`)

**Estado:** decidida por la persona el 2026-12-06 («seguimos tus recomendaciones»): P1 a P3 aprobadas; P1 y P2
aplicadas en esta rama, P3 apuntada abajo para el flujo.

Tramo medido: sesión `01fb830b` desde `0d3619e` (diseño de H4, B1 a B3 y los arreglos de la revisión del bloque,
`c84f009`, `Findings: 6`). Sin desviaciones (`task.py deviations` vacío).

## Gasto medido (`gw-opt-tokens`, `--since 0d3619e`)

- Principal: opus, 78 llamadas, contexto medio 125k (suelo 89k, techo 134k), 1 compactación, 9,7 M de entrada (98 %
  caché). El arranque fijo, de ~85k por llamada, es el 68 %: son los servidores MCP, que en la nube no se desconectan
  (coste conocido).
- Subagentes: 4, con 62 llamadas y 2,7 M de entrada.
  - Dos `gw-worker` en sonnet: 1,3 M.
  - El revisor en opus y su `/code-review` interno: 1,4 M.
  - La regla P2 de H3 se cumplió: los arreglos se hicieron en sonnet.
- Lecturas repetidas, ya por secciones (la regla P1 de H3 funciona; en H3 hubo 9 lecturas con 308k arrastrados):
  - `ddd.md`: 6 lecturas, 141k arrastrados.
  - `h3-cli.md`: 6 lecturas, 101k arrastrados.
  - bitácora: 7 lecturas, 86k arrastrados.
- Resultado más caro: una orden que juntó un tramo de 100 líneas de `ddd.md` con la lista de skills y un `grep` de
  la bitácora (160k arrastrados).

## Propuestas

- **P1 (proyecto):** un barrido `SKL-1` para v0.2 que cierre los dos leves de `gvsd/skillsinstall.py`.
  - Primer leve: una skill con la marca de gvsd y editada a mano se pisa.
  - Segundo leve: no se compara la versión de la marca, falta el resultado `newer`, y el frontmatter vacío no casa.
  - Es el único script con dos o más leves abiertos que haya tocado el bloque. El id se pone a mano porque el proyecto
    no tiene `plan`.
  - Riesgo: ninguno, porque solo se apunta en `docs/records/pending.md`.
- **P2 (proyecto):** en el diseño de un hito, leer `ddd.md` con una sola orden: el índice de secciones
  (`grep -n '^## '`) y luego solo las que hagan falta. Hoy se piden tramos de líneas que se solapan.
  - Va como nota en `.claude/gw/gw-opt-tokens.md`, no en `AGENTS.md`: la regla «Leer barato» ya lo cubre y el ahorro
    es pequeño, de unos 100k por hito.
  - Riesgo: bajo. Una sección que falte se lee después.
- **P3 (flujo):** la skill `retro` y `gw-opt-tokens` no avisan de que el `general-purpose` en opus de
  `BY SUBAGENT` es el revisor interno de `/code-review`, lanzado por `gw-reviewer`. Parece un subagente caro por
  error.
  - Propuesta: que `measure.py` cuelgue los subagentes de `/code-review` bajo el revisor que los lanzó.

## For Galivelop-workflow

- (P3, si se aprueba) `measure.py`: agrupar en `BY SUBAGENT` los subagentes que lanza `/code-review` bajo el
  `gw-reviewer` que lo invocó; hoy salen como un `general-purpose` en opus suelto.
