# MARCA-3 · Interruptor de tema en la app (Sistema, Claro, Oscuro)

## Goal

Un interruptor de tema dentro del panel de la app, para elegir Sistema, Claro u Oscuro sin tocar el tema del sistema. Lo pidió la persona el 2026-12-12 al ir a probar el tema claro de MARCA-1 en la Deck; decidido llevarlo a la v0.4 y no a la v0.3 (alcance cerrado).

## Scope

1. Preferencia guardada (Sistema por defecto, para no cambiar lo que hay) y un control en el panel de la app.
2. Los dos temas y su cambio ya existen (`portal.rs`, `docs/marca.md`): solo se decide cuál manda.
3. Con él, `tools/shot.sh` puede capturar los dos temas sin cambiar el sistema.

## Acceptance

- [ ] Elegir Claro u Oscuro cambia la app al instante y se recuerda al reabrir; Sistema vuelve a seguir al del sistema.
- [ ] Un test del modelo cubre las tres opciones.

## Files

`app/crates/gvsd-app/src/` (modelo, vista y preferencia), `docs/marca.md`, `docs/handoff.md`.

## Change log

—

## Verification

—

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
