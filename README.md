# galivelop-shared-dealer

**GVSDealer** (Galivelop Share Dealer) coordinates work between repositories. When one repo needs something from
another, it asks through GVSDealer, which stores the message, delivers it to the target repo and tracks its state
until it is closed.

Status: beta (v0.6); version 1.0.0 will end it. Design and internal documentation are written in Spanish; start with
[`docs/design/ddd.md`](docs/design/ddd.md) and the schemas and core in
[`docs/design/h1-nucleo.md`](docs/design/h1-nucleo.md).

## Usage

From the root of this repo (installing it on the PATH comes later):

    python3 -m gvsd init [--data <remote>] [--create] [--json]

`init` prepares the **data repo** (a private git repo): it clones it into gvsd's folder, writes its marker if the repo
is empty and saves the remote. `--create` creates it on GitHub, always private, with `gh`. How the remote is chosen
without `--data`, the folders and the errors: [`docs/design/h2-repo-datos.md`](docs/design/h2-repo-datos.md). If the
remote URL carries a token, `gvsd` never prints it, but it does store it in its folder, as git does in its config.

## Install in the cloud

In the Claude Code cloud environment settings, as the setup script (pinned to a tag: change it by hand on each
release):

```bash
#!/bin/bash
set -e
SRC="git+https://github.com/Zeldris/galivelop-shared-dealer@v0.6.0"
# an "externally managed" Python (PEP 668) refuses --user without --break-system-packages
python3 -m pip install --quiet --user "$SRC" \
  || python3 -m pip install --quiet --user --break-system-packages "$SRC"
grep -q '.local/bin' ~/.bashrc 2>/dev/null || echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
python3 -c "import gvsd; print('gvsd', gvsd.__version__)"
```

The environment also needs `Zeldris/gvsd-data` among its repositories, with write access; without it, `gvsd` fails
to clone or push. Without `gvsd` on the PATH, the workflow's session-start hook stays quiet and the session goes on.

## Desktop app on Linux

The AppImage lives at `~/Desktop/galivelop-apps/GVSD-linux.AppImage`, always under that name. This command downloads it
from the latest GitHub Release, and running it again updates it in place:

```bash
dir=~/Desktop/galivelop-apps && mkdir -p "$dir" \
  && gh release download -R Zeldris/galivelop-shared-dealer -p '*.AppImage' -O "$dir/GVSD-linux.AppImage.new" --clobber \
  && chmod +x "$dir/GVSD-linux.AppImage.new" && mv "$dir/GVSD-linux.AppImage.new" "$dir/GVSD-linux.AppImage"
```

## Development

- `gvsd` package (pure core: schemas, ids, message state and inbox; data repo and CLI): Python ≥3.10, no
  dependencies.
- Tests: `python3 -B -m unittest discover -s tests -t .`
- Desktop app (Rust, in `app/`): how to build and test it in [`docs/build.md`](docs/build.md).

## License

- Code: [MIT](LICENSE).
- Content (documents, data, texts): [CC BY-NC-SA 4.0](LICENSE-content.md).
- Third-party material, under its own license: [THIRD-PARTY.md](THIRD-PARTY.md).
