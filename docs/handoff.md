<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/v0.8-esp-1`, desde `claude/v0.8-ret-1` en `2608976` (`RET-1`, ya fusionada en `version/0.8.0` por el PR #40); su PR va a `version/0.8.0` |
| **Fase / tarea** | **v0.7 diseñada** ([`v0.7.md`](design/v0.7.md), Q-121 a Q-126 respondidas, todo «a»): `PRO-1`, `CON-1` y `PRO-2`. `CTR-4` fusionada en `version/0.7.0` (PR #36). v0.6 y v0.5 publicadas. Sin probar a mano: de la v0.4, `EQP-3` con dos personas y `VIG-2` en máquina real; de la v0.5, `fetch` y `deliver --files` en Windows y macOS |
| **Último punto estable** | `main` en `371c88f` (PR #31, confirmado por la persona): **v0.5.0 publicada** el 2026-12-16, etiqueta `v0.5.0`, Release verde con AppImage, `.deb`, instalador NSIS y `SHA256SUMS` (nombres iguales a `RELEASE_ASSETS`, sumas comprobadas) |
| **Siguiente paso** | **v0.8 diseñada** ([`v0.8.md`](design/v0.8.md), Q-135 a Q-142 respondidas, todo «a»): **`ALL-1` fusionada** (PR #39; falta solo medir, ver «ALL-1, relevo»). **`RET-1` fusionada** (PR #40). **En curso: `ESP-1`**, ver «ESP-1, relevo»; luego `DOC-1` y `APP-5`. Para cerrar la v0.7: entregar `P-azdz1g` (espera la Entrega del flujo, Anuncio `A-d6fxvk`) y responder una Consulta real; luego PR a `main` con las tres fases y confirmación de la persona. En las máquinas: instalar la 0.6, `consumes scan`, actualizar `gvsd` y la app. `P-r0td7b` bloqueada (`P-1xkevx` sin entregar). **Aparte, diseño abierto:** [`mensajes-con-contexto.md`](design/mensajes-con-contexto.md), será la 0.9; no frena la 0.8. |
| **Check** | `python3 -B -m unittest discover -s tests -t .` y los cuatro scripts del flujo (`check` de `.claude/gw.json`): verde |

### Mensajes con contexto (0.9), relevo

- Revisión de los hilos hecha y seis Avisos enviados el 2026-12-30 con el sí de la persona: `A-efcffr`, `A-10gazs`,
  `A-g4vyfb`, `A-0xftad`, `A-merdkr` y `A-0bny4f`. AppImage 0.6.0 en `~/Desktop/galivelop-apps/GVSD-linux.AppImage`.
- **Tercera ronda** (Q-159 a Q-163): `urgente`, Prioridad que sube con el Plazo e Interrupción de la sesión. **Falta:** probar
  en pequeño si un gancho `asyncRewake` despierta una sesión parada y, con el resultado, enviar la Petición a
  Galivelop-workflow (la persona ya la autorizó).
- `galivelop-client-center` tiene apagado el Buzón al iniciar sesión (`gvsd.enabled`): `A-efcffr` no se verá sin
  `gvsd inbox`.
- **Diseño decidido** (Q-144 a Q-163), con glosario y roadmap. **Falta:** partir la 0.9 en tareas (dos bloques, ver
  el diseño) cuando la 0.8 esté hecha. El Retraso por estado amplía `RET-1` sin cambiarlo.
- **No hacer commits durante una subida:** `push.sh` sube la punta de la rama aunque el check sea de otro commit
  (`P-qfgvzh`; pasó con `c227a19`, que luego salió verde en el CI).

### ESP-1, relevo

- Diseño en `docs/tasks/ESP-1.md` («Design»). Trozos en serie, cada uno con su revisión (`gw-reviewer`, opus medium) antes
  de fusionarse con `merge-branch.sh`.
- **A, núcleo: hecho, revisado y fusionado** en `claude/v0.8-esp-1` (`d0bc341`). Un hallazgo grave, arreglado: cambiar o
  quitar una Espera cumplida por etiqueta perdía la aceptación. Subido en `af19b5d` con el check completo en verde.
- **B1, Buzón, vistas y esquemas (Python): hecho, revisado y fusionado** (`8cc7d79`). Dos medios, arreglados en `dadfbe9`:
  `inbox --ack` borraba `wait_fell` sin enseñarlo y el texto de `inbox` no lo decía. La suite entera la pasa el `pre-push`:
  ya está en `origin` (`5a9344f`).
- **B2, lector de la app (Rust): hecho, revisado y subido** (`8257a05`). `wait_fell` en la app es `APP-5`.
- **C1, `gvsd wait`, `--clear` y permisos: escrito y revisado, faltan los arreglos** (`84267d2`, rama `agent/ESP-1-orden`,
  **solo en local**, en `.claude/worktrees/agent-acb48131c9eb3419f`; suite de Python en verde, 1167 tests). Hallazgos:
  1. **Grave:** `_pending` (`gvsd/versions.py`, 48) lee `event["data"]` sin comprobar que exista. Un `wait` sin `data` en el
     Repo de datos da `KeyError` en `check`, `inbox`, `show` y `ack`, también para otros mensajes; antes, `check` lo
     informaba como `invalid`. Arreglo: `event.get("data")` y un test por la CLI.
  2. **Medio:** `expected_repos` (`gvsd/versions.py`, 78) deja de leer las etiquetas de un Repo cuando este anuncia la
     versión. Espera de `c@1`, etiqueta `v1`, `ack`, `accept` y luego `announce 1` en `c`: los dos eventos pasan a
     ignorarse y la Petición vuelve a `open`. Arreglo probado en una copia: incluir también el Repo si la Petición tiene
     un evento ignorado con `core.WAITING` en el cálculo sin etiquetas. Falta el test de esa secuencia.
  3. Leve: un mensaje esperado que acabó con el reloj adelantado hace fallar todo `inbox --ack` (`gvsd/ops.py`, 1049), sin
     decir cuál es ni que es el reloj. Saltar ese item o dar su id corto y el motivo.
  4. Leve: otro mensaje creado en el mismo milisegundo con id mayor da «closes a cycle» sin ciclo (`gvsd/ops.py`, 649):
     comparar `(at, id)`, no solo el instante.
  5. Leve, para C2: `docs/design/h1-nucleo.md` (115 y 233) aún dice que las etiquetas se leen solo mientras la Petición no
     es final, y que `wait_fell` lleva siempre `short` y `status`.
  Además, `ops.restrict` ya solo lo usan los tests (`tests/test_members.py`): quitarlo o pasarlos a `compute_visible`.
  **Falta:** 1 a 4 con un subagente `opus medium` en ese worktree (tests rojos sin el arreglo) y `merge-branch.sh` con
  `Findings:`.
- **C2, skills y `h3-cli.md`: sin empezar, después de C1.** Archivos en `docs/tasks/ESP-1.md`; `.claude/skills/gvsd-*` son
  copias de `gvsd/skills/`. Cuenta la orden, `--clear`, `wait_fell` y que el estado es el mismo para todos.
- Por confirmar con la persona: `last_by` y `updated` del Buzón pueden nombrar el Repo y el instante del evento de un mensaje
  oculto que acabó una Espera. Lo dice el diseño y lo usa el Vigía; se deja así salvo que diga lo contrario.
- Trabajo pesado siempre con plaza de `gvrun` (regla en `AGENTS.md`); no hacer commits mientras haya una subida en curso.
- Presupuesto de compactaciones: 3 (era 1; ya gastado con el trozo A)
- Q-164 y Q-165 respondidas (2027-01-02), las dos «a»: hay `--clear`, y una Entrega devuelta devuelve la espera.

### RET-1, relevo

- **Hecho en `claude/v0.8-ret-1`:** los tres trozos, revisados y fusionados: Plazo en toda Petición (A), `gvsd settings` (B) y
  Retraso en Buzón, `show` y `list` con sus skills (C). Aceptación comprobada. Dos leves del B en
  `docs/records/pending.md`.
- **PR #40 fusionado** en `version/0.8.0` (`c181e16`, 2026-12-30, confirmado por la persona). Sigue `ESP-1`.
- **Por mirar (leve):** la subida de `2608976` repitió entero el check que `merge-branch.sh` acababa de pasar sobre ese mismo
  commit; `check.sh` debería evitarlo. Sin investigar.
- **CI rojo de `16d3d5f`:** era un test de la app, no `RET-1`. Tres tests compartían carpeta temporal y uno borraba el estado
  de otro; ahora cada uno tiene la suya (`Place::new`, `app/crates/gvsd-app/tests/views.rs`).
- **Por confirmar con la persona** (hechas por defecto): los días en un archivo aparte de la marca, el Plazo vence a las
  00:00 UTC del día siguiente, los Retrasos en una lista `late` aparte de `items` y, con una Espera cumplida, los días
  sin moverse cuentan desde el Anuncio que la cumple.
- **Para el flujo, sin proponer:** el gancho de inicio solo enseña `items`; un Repo que solo tiene Retrasos ajenos no los ve
  al abrir sesión, solo con `gvsd inbox`.
- **Memoria:** con varias sesiones abiertas, dos checks a la vez pueden agotarla (cortó una subida el 2026-12-30).

### ALL-1, relevo

- **Hecho:** A (`inbox --all`), B (`inboxes()` en `gvsd-client`), C (el Vigía), D (la ventana) y E (leves del Vigía),
  cada uno revisado y fusionado. El CI de `3993202` (A, B y C), en verde. Si `agent/ALL-1-leves` aún existe, la fusión de E
  se cortó: repetir `merge-branch.sh` sin `--defer-check`.
- **Revisión de cierre hecha** (`dbaa241...000d2b1`): sin nada grave ni medio, tres leves cerrados; aceptación marcada salvo
  la medida en la Deck. El check completo salió verde en la fusión de los cinco trozos, antes de esos leves.
- **Subida de `9f9d272` rechazada** por un test de la app que dependía de la carga de la máquina
  (`a_double_tap_does_not_confirm`: los dos clics tardaron más que `CONFIRM_DELAY`); arreglado el test, no la app.
- **PR #39 fusionado** en `version/0.8.0` (`73c309c`, 2026-12-22, confirmado por la persona). La rama `version/0.8.0`
  se creó con `gh api` sobre `a8f5d89`, sin `pre-push` y con su permiso (check local caído por la carga y por el
  `tools/cargo.sh` anterior a `ec610fc`). De `ALL-1` solo queda la medida en la Deck. **Siguiente:** `RET-1`, en rama
  nueva desde `claude/v0.8-all-1`. Las subidas, con `TMPDIR=~/.cache/gvsd-tmp` (cuota de `/tmp`).
- **Pregunta abierta para la persona:** (Q-143) si `GVSD_HOME` debe mover también el cerrojo, el estado y el registro del Vigía.
- **Para medir en la Deck** (la persona): la rama sigue en 0.7.0 y `install_cli` no recopia una versión ya presente; subir
  la versión, borrar esa copia o usar `GVSD_BIN`.

## Hecho (5 últimas)

1. 2026-12-21 — APP-4 entregada (P-91m9e7, ec610fc); prueba de humo de iconos en verde en el Release de ec610fc (AppImage, .deb, NSIS). Plan hasta la 1.0.0 rehecho desde la 0.8 (Q-128 a Q-134, según la recomendación): roadmap-1.0.md
2. 2026-12-21 — 2026-12-21: tools/cargo.sh vuelve a encontrar la box gvade-build (SIGPIPE con pipefail).
3. 2026-12-21 — CTR-4, PRO-1, CON-1 y PRO-2 en `version/0.7.0` (PR #37, `a8f5d89`, CI verde, versión 0.7.0, retro aplicada, `LEV-4` abierta); `APP-4` hecha: monograma en menú, ventana, `.exe` y paquetes, y carpeta de la AppImage.
4. 2026-12-19 — **`CTR-3` aceptada** (`d7c810a`, `dbe307a`): en la app, Conforme y Objetar (con motivo obligatorio y cambio de respuesta hasta publicar), Acuse del Canal y Detalle de un Cambio con contrato, borrador y Consumidores (1 y 20, claro y oscuro, anchura mínima); `h5-app.md` y `docs/marca.md` al día. Revisadas, 9 hallazgos arreglados, 1 leve a `records/pending.md`; check completo y CI en verde.
5. 2026-12-18 — **`CTR-3`, partes 1, 3 y 2a** (`9893009`, `dfe8bf9`, `dd27c4b`): `gvsd-client` lee el Canal `change` (fixtures de la CLI real); skills `gvsd-send` y `gvsd-inbox` con Cambios de contrato (test `NamedOrdersExistTest`); sello `(at, Repo)` por Consumidor en el Buzón y la Notificación del Vigía nombra el Canal. Revisadas, 5 hallazgos arreglados, 2 leves a `records/pending.md`; check completo en verde.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 .claude/gw/scripts/md-links.py`, `python3 .claude/gw/scripts/agent-map.py`, `python3 .claude/gw/scripts/ci-local.py --validate`, `python3 .claude/gw/scripts/handoff.py preflight`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
