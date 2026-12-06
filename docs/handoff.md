<!-- galivelop-workflow v0.10.1 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/h2-repo-datos` (sesión en local del 2026-12-05, con `claude/actualizar-siguiente-i2mnhq` = `5c5d29f` traída por avance rápido; sale de `version/0.1.0` = `fa1a762`, con H1 fusionado); PR a `version/0.1.0`, y de ahí a `main` al cerrar la v0.1 |
| **Fase / tarea** | v0.1, H2 (repo de datos y sincronización), [`docs/design/h2-repo-datos.md`](design/h2-repo-datos.md): implementado, con Q-27 a Q-29 aplicados y revisados; sin PR todavía. Presupuesto de compactaciones: 1 |
| **Último punto estable** | `6fd5292`: Q-27, Q-28 y Q-29 aplicados (`63dc1c2`) y revisados, con los 3 hallazgos arreglados (`Findings: 3`); 223 tests y check en verde, también en local |
| **Siguiente paso** | Esperando la respuesta a Q-33 (`docs/questions.md`): a) la persona hace Q-26 en la nube, o b) se sigue con el PR de H2 (Q-32) y Q-26 en la nube queda pendiente antes de H3. Plan original: Q-26, parte en la nube: `Zeldris/gvsd-data` ya existe (creado desde local); la persona da acceso a la app de Claude y en la nube se adjunta con `add_repo` (escritura), se repite `init` y se prueba la escritura (ver [`docs/records/pending.md`](records/pending.md)). La sesión en la nube parte de `claude/h2-repo-datos`. Hecho eso, PR de `claude/h2-repo-datos` a `version/0.1.0` (Q-32): fases antes de la rama de versión y skill `pr`; después, H3 |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

## Para la próxima publicación

v0.1 en `version/0.1.0`. Flujo de ramas: rama de trabajo → PR → rama de versión → PR → `main`.

## Hecho (5 últimas)

1. 2026-12-05 — H2 (Q-26): desde local, `python3 -m gvsd init --create` creó el Repo de datos privado `Zeldris/gvsd-data` y dejó `config.json`; un segundo `init` da `created: false`.
2. 2026-12-05 — H2: Q-27 (no se guarda en `config.json` un remoto con credenciales del `origin`), Q-28 (`owner/nombre` en minúsculas en esquemas, Repo de datos, núcleo y derivación) y Q-29 (se conserva el prefijo del `origin`, p. ej. `/git/`); revisión con 3 hallazgos arreglados; 223 tests.
3. 2026-12-05 — H2: repo de datos y sincronización implementados (errors, git, lock, home, privacy, datarepo, esquema gvsd.data.1, cli con init), revisados por trozos y fusionados; 216 tests, cierre de escrituras simultáneas incluido.
4. 2026-12-05 — H2: especificación `docs/design/h2-repo-datos.md`, ADR 0004 (escritura solo en el remoto, reintento rehaciendo la operación), «Repo de datos» en el glosario.
5. 2026-12-05 — H1: arreglados 3 hallazgos de la revisión de cierre (ULID de más de 48 bits rechazado en los esquemas, tests del Buzón, README).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
