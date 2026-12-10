"""`GVSD_HOME`, su `config.json`, qué Repo de datos se usa y dónde va su clon."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Mapping
from urllib.parse import urlsplit

from gvsd import git
from gvsd.errors import GvsdError

DATA_NAME = "gvsd-data"
DEFAULT_HOST = "https://github.com/"
# `owner/nombre` a secas; una ruta local con esa forma se escribe `./owner/nombre`.
_SHORT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*/(?!\.\.?$)[A-Za-z0-9_.-]+")
_SCP_HOST = re.compile(r"(?:[^/\\:]+@)?(?:\[[^\]]*\]|[^/\\:]{2,}):")


def home_dir(env: Mapping[str, str] | None = None, platform: str = sys.platform) -> Path:
    """La carpeta de gvsd: `GVSD_HOME` (hecha absoluta) o la del sistema."""
    env = os.environ if env is None else env
    if env.get("GVSD_HOME"):
        return Path(os.path.abspath(os.path.expanduser(env["GVSD_HOME"])))
    if platform == "win32":
        base = env.get("LOCALAPPDATA")
        return (Path(base) if base else _user_dir(env, "USERPROFILE") / "AppData" / "Local") / "gvsd"
    return _user_dir(env, "HOME") / ".local" / "share" / "gvsd"


def _user_dir(env: Mapping[str, str], variable: str) -> Path:
    return Path(env.get(variable) or os.path.expanduser("~"))


def config_path(home: Path) -> Path:
    return home / "config.json"


def read_config(home: Path) -> dict:
    """El `config.json`; `{}` si no existe. Uno roto es un error: no se cambia de Repo de datos sin avisar."""
    path = config_path(home)
    try:
        document = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as exc:
        raise _bad_config(path, str(exc)) from exc
    if not isinstance(document, dict):
        raise _bad_config(path, "it is not a JSON object")
    if "data" in document and not (isinstance(document["data"], str) and document["data"].strip()):
        raise _bad_config(path, '"data" must be a non-empty string')
    return document


def _bad_config(path: Path, reason: str) -> GvsdError:
    return GvsdError("no_data_repo", f"cannot use {path}: {reason}; fix it or delete it and run gvsd init")


def write_config(home: Path, data: str) -> None:
    """Guarda `data`, conservando las demás claves de un `config.json` legible; reemplaza el archivo de una vez."""
    try:
        document = read_config(home)
    except GvsdError:
        document = {}
    document["data"] = data
    home.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=home, prefix="config.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
        os.replace(temporary, config_path(home))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def resolve_remote(data: str | None = None, *, env: Mapping[str, str] | None = None, home: Path | None = None,
                   cwd: str | os.PathLike | None = None) -> str:
    """El remoto del Repo de datos: `data` (`--data`), `GVSD_DATA`, `config.json` o el derivado del `origin`.

    `owner/nombre` a secas se completa y una ruta local relativa se hace absoluta (git correrá en otra carpeta).
    """
    return resolve(data, env=env, home=home, cwd=cwd)[0]


def resolve(data: str | None = None, *, env: Mapping[str, str] | None = None, home: Path | None = None,
            cwd: str | os.PathLike | None = None) -> tuple[str, str]:
    """`(remoto, fuente)`, con fuente `data`, `env`, `config` u `origin`: el paso de la resolución que lo dio."""
    env = os.environ if env is None else env
    cwd = os.path.abspath(os.getcwd() if cwd is None else cwd)
    if data is not None:
        if not data.strip():
            raise GvsdError("no_data_repo", "--data is empty")
        return _given(data, cwd, "data")
    if env.get("GVSD_DATA", "").strip():
        return _given(env["GVSD_DATA"], cwd, "env")
    stored = read_config(home_dir(env) if home is None else home).get("data")
    if stored:
        return complete_remote(stored, cwd), "config"
    origin = origin_url(cwd)
    derived = derive_remote(origin) if origin else None
    if derived:
        if _kind(derived) == "local":
            derived = _absolute(derived, _toplevel(cwd))
        return derived, "origin"
    raise GvsdError("no_data_repo", "no data repo: pass --data <remote>, set GVSD_DATA, run gvsd init, "
                                    "or run gvsd inside a repo with an origin remote")


def _given(remote: str, cwd: str, source: str) -> tuple[str, str]:
    """Un `owner/nombre` corto que toma credenciales del `origin` cuenta como derivado: fuente `origin`, no se guarda."""
    completed = complete_remote(remote, cwd)
    if has_credentials(completed) and not has_credentials(remote.strip()):
        return completed, "origin"
    return completed, source


def has_credentials(remote: str) -> bool:
    """Si la URL lleva credenciales: `usuario:contraseña@` en cualquier esquema, o cualquier `usuario@` en http(s)."""
    if _kind(remote) != "url":
        return False
    parts = urlsplit(remote)
    if "@" not in parts.netloc:
        return False
    userinfo = parts.netloc.rpartition("@")[0]
    return ":" in userinfo or parts.scheme.lower() in ("http", "https")


def complete_remote(remote: str, cwd: str) -> str:
    """`owner/nombre` a secas, en minúsculas, en el sitio del `owner/nombre` del `origin`; una ruta local, absoluta."""
    remote = remote.strip()
    if _SHORT.fullmatch(remote):
        return complete_short(origin_url(cwd), remote.lower())
    if _kind(remote) == "local":
        return _absolute(remote, cwd)
    return remote


def origin_url(cwd: str | os.PathLike) -> str | None:
    """El `origin` del Repo en `cwd`, o `None` si no hay Repo o no tiene `origin`."""
    result = git.run("remote", "get-url", "origin", cwd=cwd, check=False)
    return (result.stdout.strip() or None) if result.returncode == 0 else None


def derive_remote(origin: str) -> str | None:
    """El `origin` con su último componente cambiado por `gvsd-data` (conserva protocolo, host y proxy).

    En url y scp con owner, el owner va en minúsculas, como al completar `owner/nombre`: los dos caminos dan la
    misma cadena, y con ella el mismo clon y candado.
    """
    kind = _kind(origin)
    if kind in ("url", "scp"):
        owner = _owner(origin)
        if owner is not None:
            return complete_short(origin, f"{owner.lower()}/{DATA_NAME}")
    trimmed = origin.rstrip("/\\" if kind == "local" else "/")
    if kind == "url" and not urlsplit(trimmed).path.strip("/"):
        return None
    if kind == "url" and urlsplit(trimmed).netloc and urlsplit(trimmed).scheme != "file" \
            and "/" not in urlsplit(trimmed).path.strip("/"):
        raise GvsdError("no_data_repo", f"the origin {origin} has no owner (expected .../owner/name): "
                                        "pass --data <remote>")
    # Lo que separa el último componente: en scp también el `:` (`host:repo.git`).
    pattern = {"url": r"[^/]+$", "scp": r"[^/:]+$", "local": r"[^/\\]+$"}[kind]
    match = re.search(pattern, trimmed)
    if not match:
        return None
    return trimmed[:match.start()] + DATA_NAME + (".git" if match.group().endswith(".git") else "")


def _owner(origin: str) -> str | None:
    """El penúltimo componente de la ruta de un `origin` url o scp con host, o `None`."""
    if _kind(origin) == "url":
        parts = urlsplit(origin)
        if not parts.netloc or parts.scheme == "file":
            return None
        path = parts.path
    else:
        path = origin[len(_SCP_HOST.match(origin).group()):]
    components = [c for c in path.split("/") if c]
    return components[-2] if len(components) >= 2 else None


def clone_name(remote: str) -> str:
    """`<nombre>-<hash>`: último componente sin `.git` y 8 hexadecimales del sha256 del remoto."""
    last = re.split(r"[/\\:]", remote.rstrip("/\\"))[-1]
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", last[:-4] if last.endswith(".git") else last)
    if not name.strip("."):
        name = "data"
    digest = hashlib.sha256(remote.encode("utf-8", "surrogateescape")).hexdigest()
    return f"{name}-{digest[:8]}"


def clone_path(home: Path, remote: str) -> Path:
    return home / "clones" / clone_name(remote)


def lock_path(home: Path, remote: str) -> Path:
    return home / "clones" / f"{clone_name(remote)}.lock"


def hooks_path(home: Path) -> Path:
    """La carpeta vacía que se pasa como `core.hooksPath`."""
    return home / "no-hooks"


def _kind(remote: str) -> str:
    """`url` (con esquema), `scp` (`[usuario@]host:ruta`) o `local`, como los distingue git."""
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", remote):
        return "url"
    # Una sola letra antes de `:` es una unidad de Windows; con una `/` antes de `:`, una ruta.
    return "scp" if _SCP_HOST.match(remote) else "local"


def complete_short(origin: str | None, short: str) -> str:
    """`short` (`owner/nombre`) en lugar de los dos últimos componentes de la ruta del `origin`.

    Conserva protocolo, host y lo que haya antes (un proxy `http://proxy/git/o/r` da `http://proxy/git/<short>`), y
    `.git` si el `origin` lo llevaba, como `derive_remote`. Con menos de dos componentes, solo protocolo y host; sin
    host, GitHub por https.
    """
    if origin:
        kind = _kind(origin)
        prefix = path = None
        if kind == "url":
            parts = urlsplit(origin)
            if parts.netloc and parts.scheme != "file":
                prefix = f"{parts.scheme}://{parts.netloc}/"
                path = parts.path
        elif kind == "scp":
            prefix = _SCP_HOST.match(origin).group()
            path = origin[len(prefix):]
            if path.startswith("/"):
                prefix += "/"
        if prefix is not None:
            components = [c for c in path.split("/") if c]
            if len(components) >= 2:
                suffix = ".git" if components[-1].endswith(".git") else ""
                return prefix + "".join(c + "/" for c in components[:-2]) + short + suffix
            return prefix + short
    return DEFAULT_HOST + short


def _absolute(path: str, base: str) -> str:
    expanded = os.path.expanduser(path)
    # Una ruta con unidad de Windows o UNC ya es absoluta, se lea en el sistema que se lea.
    if os.path.isabs(expanded) or re.match(r"[A-Za-z]:[/\\]|\\\\", expanded):
        return expanded
    return os.path.normpath(os.path.join(base, expanded))


def _toplevel(cwd: str) -> str:
    result = git.run("rev-parse", "--show-toplevel", cwd=cwd, check=False)
    return (result.stdout.strip() if result.returncode == 0 else "") or cwd
