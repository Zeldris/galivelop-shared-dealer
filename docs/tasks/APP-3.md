# APP-3 · Leves de los lanzadores del primer arranque

## Goal

Cerrar los leves de H6 que siguen abiertos en el primer arranque (`gvsd-setup`) antes de que VIG-1 añada ahí el
registro del Vigía: rutas que salen relativas sin `HOME`, lanzadores sin bit de ejecución dados por buenos y
escrituras atómicas que chocan entre hilos. Diseño: [`docs/design/v0.3.md`](../design/v0.3.md) (Q-87).

## Scope

Los leves marcados `APP-3` en [`docs/records/pending.md`](../records/pending.md), más los dos de `home.rs` con la
misma raíz:

1. `launcher_dir` (`gvsd-setup/src/launcher.rs`) sin `HOME` (Linux) o sin `LOCALAPPDATA` ni `USERPROFILE`
   (Windows): se niega con un error en vez de dar una ruta relativa.
2. Un lanzador con el contenido bueno pero sin bit de ejecución se reescribe o recibe el modo (no se da por `Ok`).
3. `find_on_path` en Unix exige `mode & 0o111`.
4. En Windows, `find_on_path` busca con `PATHEXT` (cmd, PowerShell) y sin extensión (Git Bash) por separado, e
   informa del conflicto de cada una.
5. `write_atomic`: temporal único por llamada (contador o `create_new`), no solo el pid.
6. `gvsd_home` (`home.rs`) sin `HOME`/`USERPROFILE` o vacío: el mismo respaldo que Python y siempre absoluto.
7. `home.rs` acepta `~\` solo con `Os::Windows`.

Fuera: el resto de leves de H6 que no llevan `APP-3`.

## Acceptance

- [ ] Cada punto tiene un test que falla sin su arreglo (`red-without-fix.sh`) y comprueba el motivo, no solo el
      resultado.
- [ ] Las siete entradas salen de `docs/records/pending.md` en el mismo commit que su arreglo.
- [ ] El check completo en verde.

## Files

`app/crates/gvsd-setup/src/launcher.rs`, `app/crates/gvsd-setup/src/home.rs`, sus tests en
`app/crates/gvsd-setup/tests/`, `docs/records/pending.md`.

## Change log

- 2026-12-11: la sesión de diseño de la v0.3, con la marca de APP-3, abrió también los registros de VIG-1, VER-1 y
  MKT-1 y `docs/design/v0.3.md`; no son parte del alcance de esta tarea.

## Verification

Tests de Rust en Linux. La búsqueda con `PATHEXT` (punto 4) se prueba con tests de la lógica separada del sistema;
en una máquina Windows real queda para la persona, con la prueba de la 0.3 en Windows.

Preguntas abiertas: van a [docs/questions.md](../questions.md), no aquí.
