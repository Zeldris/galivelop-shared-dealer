# galivelop-shared-dealer

**GVSDealer** (Galivelop Share Dealer): coordinación entre repos. Cuando un repo necesita algo de otro, se lo pide
por GVSDealer, que guarda el mensaje, lo hace llegar al destino y sigue su estado hasta cerrarlo. En diseño: ver
[`docs/design/ddd.md`](docs/design/ddd.md); esquemas y núcleo de H1 en
[`docs/design/h1-nucleo.md`](docs/design/h1-nucleo.md).

## Uso

Desde la raíz de este repo (ponerlo en el PATH llegará más adelante):

    python3 -m gvsd init [--data <remoto>] [--create] [--json]

`init` prepara el **Repo de datos** (un repo git privado): lo clona en la carpeta de gvsd, crea su marca si está
vacío y guarda el remoto. `--create` lo crea en GitHub, siempre privado, con `gh`. Cómo se elige el remoto sin
`--data`, las carpetas y los errores: [`docs/design/h2-repo-datos.md`](docs/design/h2-repo-datos.md). Si el remoto
lleva un token, `gvsd` no lo muestra, pero lo guarda en su carpeta, como hace git en su configuración.

## Instalar en la nube

En los ajustes del entorno de la nube de Claude Code, como script de preparación (fijado a una etiqueta: se cambia a
mano en cada versión):

```bash
#!/bin/bash
set -e
SRC="git+https://github.com/Zeldris/galivelop-shared-dealer@v0.1.0-a1"
# un Python «externally managed» (PEP 668) rechaza --user sin --break-system-packages
python3 -m pip install --quiet --user "$SRC" \
  || python3 -m pip install --quiet --user --break-system-packages "$SRC"
grep -q '.local/bin' ~/.bashrc 2>/dev/null || echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
python3 -c "import gvsd; print('gvsd', gvsd.__version__)"
```

Además, el entorno necesita `Zeldris/gvsd-data` entre sus repositorios con permiso de escritura; sin él, `gvsd` falla al
clonar o al subir. Sin `gvsd` en el PATH, el gancho de inicio del flujo calla y la sesión sigue.

## Desarrollo

- Paquete `gvsd` (núcleo puro: esquemas, ids, estado de los mensajes y Buzón; Repo de datos y CLI): Python ≥3.10,
  sin dependencias.
- Tests: `python3 -B -m unittest discover -s tests -t .`
- App de escritorio (Rust, en `app/`): cómo compilarla y probarla en [`docs/build.md`](docs/build.md).

## Licencia

- Código: [MIT](LICENSE).
- Contenido (documentos, datos, textos): [CC BY-NC-SA 4.0](LICENSE-content.md).
- Material de terceros, con su propia licencia: [THIRD-PARTY.md](THIRD-PARTY.md).
