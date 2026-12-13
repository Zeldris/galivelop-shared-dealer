# MARCA-3 · Interruptor de tema en la app (Sistema, Claro, Oscuro)

## Goal

Un interruptor de tema dentro del panel de la app, para elegir Sistema, Claro u Oscuro sin tocar el tema del sistema. Lo pidió la persona el 2026-12-12 al ir a probar el tema claro de MARCA-1 en la Deck; decidido llevarlo a la v0.4 y no a la v0.3 (alcance cerrado).

## Scope

1. Preferencia guardada (Sistema por defecto, para no cambiar lo que hay) y un control en el panel de la app.
2. Los dos temas y su cambio ya existen (`portal.rs`, `docs/marca.md`): solo se decide cuál manda.
3. Con él, `tools/shot.sh` puede capturar los dos temas sin cambiar el sistema.

## Acceptance

- [x] Elegir Claro u Oscuro cambia la app al instante y se recuerda al reabrir; Sistema vuelve a seguir al del sistema.
- [x] Un test del modelo cubre las tres opciones.

## Files

`app/crates/gvsd-app/src/` (modelo, vista y preferencia), `app/crates/gvsd-app/tests/views.rs`, `docs/marca.md`, `docs/handoff.md`.

## Change log

- `ThemeChoice` (`tokens.rs`) y `choose(choice, system)`; `AppState.theme` guardado junto al Repo (`Model::remember`, que antes solo guardaba el Repo); `palette()` lee la elección del modelo, así que todo se repinta al instante; botones Sistema/Claro/Oscuro en Ajustes.

## Verification

`a_fixed_theme_beats_the_system`, `the_theme_is_chosen_remembered_and_kept_with_the_repo` y `the_theme_chosen_in_ajustes_beats_the_system_at_once_and_is_remembered` (sobre un sistema claro: Oscuro, reabrir, Sistema). Falta ver la app en la Deck y que `tools/shot.sh` capture los dos temas (se apunta como pendiente de la persona).

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
