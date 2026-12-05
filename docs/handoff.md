<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/actualizar-siguiente-i2mnhq` (sesión en la nube del 2026-12-05, al día con `claude/h2-repo-datos` = `bb605ff` por avance rápido; sale de `version/0.1.0` = `fa1a762`, con H1 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H2 (repo de datos y sincronización), [`docs/design/h2-repo-datos.md`](design/h2-repo-datos.md): implementado, Q-26 a Q-29 cerrados; sin PR todavía. Presupuesto de compactaciones: 1 |
| **Último punto estable** | este commit: Q-26 en la nube; la comprobación de privacidad lee `private` de la respuesta (un proxy que pone credenciales daba un 200 con el repo privado); 227 tests y check en verde |
| **Siguiente paso** | PR de `claude/actualizar-siguiente-i2mnhq` (con H2) a `version/0.1.0` (Q-32): fases antes de la rama de versión (revisión del diff contra `origin/version/0.1.0`, `gw-opt-tokens`, retro presentada a la persona) y skill `pr`; después, H3 |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — H2 (Q-26) en la nube: con acceso de la app y `add_repo`, `init` daba `public_repo` con `Zeldris/gvsd-data` privado, porque el proxy de la sesión pone credenciales y la API responde 200; `gvsd/privacy.py` lee ahora el campo `private` (200 sin él: desconocido). Después, `init` clona el repo (`private: true`) y repetirlo no cambia nada; el permiso de escritura, comprobado con `git push --dry-run` desde el clon, sin subir nada.
2. 2026-12-05 — H2 (Q-26): desde local, `python3 -m gvsd init --create` creó el Repo de datos privado `Zeldris/gvsd-data` y dejó `config.json`; un segundo `init` da `created: false`.
3. 2026-12-05 — H2: Q-27 (no se guarda en `config.json` un remoto con credenciales del `origin`), Q-28 (`owner/nombre` en minúsculas en esquemas, Repo de datos, núcleo y derivación) y Q-29 (se conserva el prefijo del `origin`, p. ej. `/git/`); revisión con 3 hallazgos arreglados; 223 tests.
4. 2026-12-05 — H2: repo de datos y sincronización implementados (errors, git, lock, home, privacy, datarepo, esquema gvsd.data.1, cli con init), revisados por trozos y fusionados; 216 tests, cierre de escrituras simultáneas incluido.
5. 2026-12-05 — H2: especificación `docs/design/h2-repo-datos.md`, ADR 0004 (escritura solo en el remoto, reintento rehaciendo la operación), «Repo de datos» en el glosario.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
