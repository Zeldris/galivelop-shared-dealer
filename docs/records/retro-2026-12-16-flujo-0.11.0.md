# Retro 2026-12-16: flujo 0.10.2 → 0.11.0 (`371c88f`..`claude/flujo-0.11.0`)

**Estado:** P1 y P2 aprobadas por la persona el 2026-12-16 y aplicadas en esta rama.

Tramo: la actualización del flujo (P4 de la [`retro de la v0.5`](retro-2026-12-16-v0.5-activos.md)), commit `65ab75f`.
Revisión de código en la sesión, por diff trivial (3 líneas de código fuera de las copias del flujo): 0 hallazgos. Check
local y CI en verde.

## Gasto medido (`gw-opt-tokens`)

Hasta la retro: 24 llamadas de la sesión principal (opus), 2,2 M de tokens de entrada (96 % de caché) y 91k de contexto
medio, por debajo del umbral de 150k. El mayor arrastre fue el ensayo de `apply.py` leído en la sesión (4k tokens, 82k
arrastrados); una parte era el diff entero de `GLOSSARY.md` (P1).

## Propuestas

### P1 · Marca de versión en `GLOSSARY.md` (proyecto)

Es el único archivo de plantilla sin la línea `<!-- galivelop-workflow vX.Y.Z -->`. Sin ella, `apply.py` no sabe de qué
plantilla viene y enseña en cada actualización el diff entero contra la plantilla, que no dice nada. Probado en una copia:
con la marca, el ensayo pasa de 4580 a 150 bytes. Cambio: añadir esa línea al principio. Riesgo: ninguno.

### P2 · Quitar «Para la próxima publicación» de la bitácora (proyecto)

Dice «v0.3 (la v0.2.0 ya está publicada)», y la publicada es la 0.5.0. Lo demás, el camino de las ramas, ya está en
`AGENTS.md`. Cambio: borrar la sección. Riesgo: ninguno.

## Visto y sin propuesta

- Cinco worktrees ya fusionados ocupaban 12,6 GB, con `/home` al 97 %. `git worktree remove` sin `--force` no borra uno
  con cambios, y cuatro tenían modificado el ledger. `merge-branch.sh` de la 0.11.0 ya lo resuelve (E172). Borrados con
  el permiso de la persona.
- `core.hooksPath` era absoluta y ahora es `.githooks`: cada worktree usa sus propios ganchos.
- `AGENTS.md` tiene 161 líneas (aviso a partir de 150, fallo a partir de 250). Once son reglas del proyecto con uso
  diario; se recorta cuando entre otra regla.

## For Galivelop-workflow

- `gw-update`, paso 4.1: el modo automático de Claude Code rechazó dos veces `apply.py --update` con la actualización ya
  aprobada en una retro anterior. Pasó cuando la persona lo autorizó en la misma sesión, con las rutas nombradas
  (`.claude/gw/scripts/`, `.githooks/`, CI). Que la skill pida esa autorización antes de la primera llamada.
- `apply.py`: cuando la plantilla de `AGENTS.md` solo cambia de marca entre las dos versiones, crea igualmente un
  `.gw-new` con todas las diferencias del proyecto. Podría decir «solo cambia la marca», como ya hace con `REVIEW.md`.
- `apply.py`: ante un archivo de plantilla sin marca, avisar de que falta, en vez de enseñar el diff entero (P1).
