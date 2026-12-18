# H4: skills, instalación y enganche con el flujo

Especificación de H4 de la v0.1 ([`ddd.md`](ddd.md) §4 y §6): las skills `gvsd-send` y `gvsd-inbox`, cómo llega
`gvsd` a cada Repo, y las dos primeras Peticiones reales. Usa los términos de [`GLOSSARY.md`](../../GLOSSARY.md). Las
decisiones de la persona están en Q-36 a Q-39 de [`docs/questions.md`](../questions.md); las marcadas
**(por defecto)** las tomó el agente y son revisables hasta publicar la v0.1.

**Cumple su «cierra cuando» el 2026-12-06** (P-xva4sd y P-d0qbrn enviadas); faltan la revisión del bloque y el PR. **Cierra cuando:** las dos Peticiones (al flujo y a gart) están enviadas con `gvsd send` y se ven en el Repo de
datos, y `gvsd skills install` deja las dos skills en un Repo de prueba.

## Skills (Q-36)

- La fuente vive en el paquete, `gvsd/skills/gvsd-send/SKILL.md` y `gvsd/skills/gvsd-inbox/SKILL.md`, para que viaje
  con `pip install`. **(por defecto)**
- `gvsd skills install [--target <carpeta>] [--json]` las copia a `.claude/skills/` del Repo de la carpeta actual
  (o de `--target`). Cada copia lleva en su cabecera la versión de `gvsd` que la escribió. Repetirla con la misma
  versión no cambia nada (`unchanged`); con una anterior en la marca, la reescribe (`updated`); con una posterior, la
  deja como está (`newer`). Una skill con el mismo nombre que no escribió `gvsd` no se pisa: `conflict`, sin tocar
  nada. No toca el Repo de datos ni la red.
- Una skill con la marca editada a mano vuelve al texto del paquete, pero no se pierde: si el texto anterior (sin
  contar la marca) difiere del que se escribe, queda en `SKILL.md.bak` (`.bak.1`, … si ya hay otra copia distinta) y
  `--json` da su ruta en `backup`. También se copia cuando el cambio es solo del paquete entre dos versiones: la marca
  no permite distinguirlo. **(por defecto)**
- El flujo no reparte las skills: solo llama a `gvsd skills install` (lo pide la Petición al flujo).
- **`gvsd-send`:** cuándo crear una Petición (algo que otro Repo tiene que hacer y entregar) o un Aviso (que otro
  Repo sepa algo); que se crea sin preguntar a la persona (Q-4); elegir el Tipo de petición; `gvsd send`/`notify`
  con `--json`; apuntar el id corto en la bitácora; nunca escribir `peticion-*.md` ni abrir un issue en su lugar;
  cerrar con `gvsd close` tras comprobar la Entrega. Desde v0.5: `--pieces-file` en una Petición `activo` (array JSON de
  Piezas, `path` solo informativa); traer la Entrega con `gvsd fetch <id> --into <carpeta>` (`--piece`, `--force`, todo
  o nada, no cierra); si no vale, `gvsd return <id> --reason` nombrando la Pieza, y la Petición vuelve a `accepted`;
  la elección entre Candidatas es de la persona; ambos repos con `gvsd` 0.5 o posterior.
- **`gvsd-inbox`:** al empezar, leer el Buzón (`gvsd inbox --json`); el Acuse ya lo dio el gancho; la Aceptación y el
  Rechazo son de la persona (pregunta numerada, luego `gvsd accept|reject --person`); lo aceptado se vuelve tarea del
  Repo; entregar con `gvsd deliver` (solo lo subido); responder en el Hilo con `gvsd reply`.
  Desde v0.5: `deliver` con `--files`, `--piece`, `--candidate` y `--without` (cada Pieza, con archivo o `--without`:
  `missing_piece`; sin entregas parciales); una Entrega devuelta vuelve al Buzón con `action: deliver` y su motivo en
  `returns`; la que no vale se devuelve con `gvsd return`, no con `reply`; la rama entregada no se borra hasta cerrar
  (`not_available` en `fetch`).
- **Desde v0.6 (Cambios de contrato, [`v0.6.md`](v0.6.md)):** `gvsd-send` gana «Consumos» (`consumes scan` al empezar o
  dejar de usar un contrato ajeno; `consumes add --where`, `remove`, `list`, sin preguntar a la persona) y «Cambio de
  contrato» del Dueño (`change`, contestar Objeciones con `reply --objection`, `publish` con `--without` o, solo por
  decisión de la persona, `--despite-objections --reason --person`; `close --person --reason` y `withdraw`).
  `gvsd-inbox` gana la sección del Consumidor: con `action: decide` el agente prepara la respuesta leyendo el código
  que consume el contrato (el `where`, `consumes scan`) y presenta Conforme u Objetar con su recomendación; `agree` y
  `object --reason` solo con la decisión explícita de la persona; con `action: adapt`, adaptar y `gvsd adapt
  --commit|--version`, o `--dropped` tras `consumes remove`. Un test comprueba que cada orden y opción nombrada en las
  skills existe en su `--help` (`NamedOrdersExistTest` en `tests/test_skills.py`).

## Instalación (Q-37)

- `pyproject.toml` gana `[build-system]` (setuptools), los paquetes `gvsd` y `gart` con sus datos (esquemas y
  skills) y el punto de entrada `gvsd = "gvsd.cli:main"`. El código sigue usando solo la biblioteca estándar.
- La copia vendorizada de gart se instala como `gvsd._vendor.gart` (no como `gart` de primer nivel) para no chocar
  con el gart real; `gvsd/__init__.py` pone `gvsd/_vendor` en `sys.path` si existe, y en el checkout se usa `gart/`.
- En la nube: `pip install "git+https://github.com/zeldris/galivelop-shared-dealer@<etiqueta>"` en el script de
  preparación del entorno; la sesión necesita acceso de lectura a este repo y de escritura a `gvsd-data`
  ([`h3-cli.md`](h3-cli.md) §Lo que no se prueba aquí). En local, el instalador de H6.
- Sin `gvsd` en el PATH, el gancho del flujo calla y da una línea de pista.

## Gancho de inicio (Q-38)

- Con la clave opcional de `.claude/gw.json` y `gvsd` en el PATH, `session-start` del flujo corre
  `gvsd inbox --ack --json` con un tope de 15 s y enseña una línea por mensaje del Buzón (id corto, Tipo, Origen,
  asunto, estado).
- Sin red, sin acceso o pasado el tope: una línea de aviso y la sesión sigue; nunca bloquea el arranque.
- Arreglo previo en `gvsd` (pendiente H3 B4): `inbox --ack` desde un Repo sin alta no da `unknown_repo` si no hay
  Acuses que escribir.

## Las dos Peticiones (Q-39)

- Alta con `gvsd repo add` de `zeldris/galivelop-workflow` y `zeldris/galivelop-artifacts`.
- Al flujo, Tipo `integracion`: la clave en `gw.json`, el gancho de §Gancho de inicio y la llamada a
  `gvsd skills install` (en `gw-init`/`gw-update`).
- A gart, Tipo `alta`: el namespace `gvsd` con los esquemas de `gvsd/schemas/`.
- Los ids cortos se apuntan en la bitácora; las respuestas llegan por el Buzón de este Repo.

## Bloques

| Bloque | Qué | Cierra con |
|---|---|---|
| B1 | Empaquetado (`pyproject.toml`), arreglo H3 B4, `gvsd skills install` con tests | tests y `pip install .` en un venv temporal da la orden `gvsd` |
| B2 | Texto de las dos skills | revisión de la sesión principal |
| B3 | Alta de los dos Repos y las dos Peticiones enviadas | ids cortos en la bitácora, eventos en el remoto |
