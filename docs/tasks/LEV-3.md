# LEV-3 · Barrido de leves de `gvsd/fetch.py`

## Goal

Cerrar los leves de `fetch`, que escribe en el disco de la persona archivos de otro repo (para la v0.6; retro de la
v0.5, P2).

## Scope

1. Con `--force`, la copia de seguridad de un archivo 0600 no se puede leer ni un momento con los permisos del umask.
2. El temporal de un archivo nuevo se crea ya 0600, sin hueco hasta el `chmod`.
3. El nombre corto 8.3 de una carpeta de git con otro nombre es `unsafe_path` (confirmarlo en Windows).
4. `delivery.commit` junto a `files` es un sha entero (40 o 64): lo exige el núcleo, no solo `fetch`.
5. `fetch` no baja el árbol entero del commit entregado (`--filter=blob:none` no basta: `ls-tree -l` pide cada tamaño).
6. Con `GIT_DEFAULT_HASH=sha256` en el entorno, `fetch` de un commit sha1 funciona (regresión de ACT-2).

Detalle de cada uno en `docs/records/pending.md` («ACT-2» y «Cierre v0.5»; se quitan de allí al cerrarlos).

## Acceptance

- [ ] Un test por leve que falla sin su arreglo (`red-without-fix.sh`) y comprueba el motivo; el 3, además, probado en
  Windows o apuntado como pendiente de la persona.
- [ ] El check completo en verde.

## Files

`gvsd/fetch.py`, `gvsd/git.py`, `gvsd/core.py`, `gvsd/schemas/`, `tests/`, `docs/design/h3-cli.md`,
`docs/records/pending.md`

## Change log
