# MKT-1 · Manifiesto del marketplace en la release v0.3.0 (P-wffbca)

## Goal

Entregar la Petición `P-wffbca` de `zeldris/galivelop-marketplace` (aceptada el 2026-12-11, Q-77): GVSDealer sale en
el catálogo cuando su última release estable lleva un `galivelop-product.json` válido.

## Scope

1. `galivelop-product.json` en la raíz, desde el manifiesto propuesto en la Petición (`gvsd show P-wffbca`), con
   textos revisados en es, gl y en, y el icono `app/crates/gvsd-app/assets/icono-256.png`.
2. Validarlo contra el esquema del marketplace (fijado en `d71f8d9`); comprobar que cada patrón `asset` casa con un
   solo archivo de la release y que `SHA256SUMS` se publica.
3. Un test o comprobación del check que lo valide en cada cambio (con el validador vendorizado de `gart/` si sirve
   para ese esquema).
4. Tras publicar la v0.3.0: `gvsd deliver P-wffbca --version v0.3.0 --json` y apuntarlo en la bitácora.

## Acceptance

- [ ] El manifiesto valida contra el esquema y sus patrones casan con los archivos de la Release v0.3.0.
- [ ] Entrega hecha con la etiqueta v0.3.0.

## Files

`galivelop-product.json`, un test en `tests/`, `docs/handoff.md`; para publicar la v0.3.0: `docs/releases/v0.3.0.md`, la versión 0.3.0 (`gvsd/__init__.py`, `app/Cargo.toml`, `app/crates/gvsd-app/Cargo.toml`, `app/Cargo.lock`, `README.md`) y `RELEASE_ASSETS` del test.

## Change log

- 2026-12-12: `galivelop-product.json` y `tests/test_product_manifest.py` (reglas del esquema `d71f8d9` a mano: el validador de gart no admite `not`/`if`). Falta la Entrega tras publicar v0.3.0.
- 2026-12-13: versión 0.3.0 (`gvsd/__init__.py`, `app/Cargo.toml`, `app/crates/gvsd-app/Cargo.toml`, `app/Cargo.lock`, `README.md`, `RELEASE_ASSETS`) y notas `docs/releases/v0.3.0.md` en `claude/v0.3-release` (PR #19 ya fusionado en `main`): el tag exige que la versión coincida (`tools/version.py`).

## Verification

Test de Python con la biblioteca estándar; la Entrega la comprueba el marketplace.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
