# GART-1 · Recopiar gart con el namespace `gvsd`

## Goal

Cerrar el pendiente de P-d0qbrn: con el namespace `gvsd` ya dado de alta en gart, cargar `gvsd/schemas/` como carpeta propia de ese namespace.

## Scope

1. Volver a vendorizar `gart/` desde galivelop-artifacts con `gart vendor --update`.
2. `gvsd/schemas.py`: `Registry(FOLDER, owner="gvsd")`.
3. Quitar lo de «hasta el alta» del esquema de eventos y de `docs/design/`.

## Acceptance

- [x] `gart vendor --check` en verde.
- [x] Un esquema de otro namespace en la carpeta de esquemas es un error (test que falla sin el cambio).
- [x] El check en verde.

## Files

`gart/` (copia), `gvsd/schemas.py`, `gvsd/schemas/gvsd.event.1.schema.json`, `docs/design/`, `tests/test_schemas.py`, `docs/records/pending.md`

## Change log

- 2026-12-14: hecha. `gart/` copiada del commit `0d26517` de `origin/v/0.2.0` (versión 0.2.0; `origin/main` aún no tiene el namespace `gvsd`); solo cambian `namespaces.json` y `VENDOR.json`, sin cambios de API. La descripción de `grun` sigue vieja (P-1xkevx, sin entregar).

## Verification

- `python3 -B -m unittest discover -s tests -t .`, `md-links.py`, `agent-map.py`, `ci-local.py --validate` y `handoff.py preflight`: OK.
- `tests.test_schemas.SchemasTest.test_foreign_namespace_in_folder_rejected` falla sin `owner="gvsd"` (`red-without-fix.sh` sobre `gvsd/schemas.py`).
