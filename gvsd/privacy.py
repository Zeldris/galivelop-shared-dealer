"""Comprobar que el Repo de datos no es público: consulta a la API de GitHub, solo para `github.com`.

La consulta sale sin credenciales, pero un proxy puede añadirlas (el de las sesiones en la nube): por eso un 200 no
basta para darlo por público y se lee el campo `private` de la respuesta.
"""

from __future__ import annotations

import http.client
import json
import re
import sys
import urllib.error
import urllib.request
from typing import Callable, Mapping
from urllib.parse import unquote, urlsplit

from gvsd import git
from gvsd.errors import GvsdError

PUBLIC = "public"
PRIVATE = "private"
UNKNOWN = "unknown"
API = "https://api.github.com/repos/"
TIMEOUT = 10.0
HEADERS = {"User-Agent": "gvsd", "Accept": "application/vnd.github+json"}
_HOSTS = {"github.com", "www.github.com", "ssh.github.com"}
_SCHEMES = {"https", "http", "ssh", "git", "git+ssh", "ssh+git"}
_COMPONENT = re.compile(r"(?!\.\.?$)[A-Za-z0-9_.-]+")

MAX_BODY = 1 << 20

# (url, cabeceras, tiempo límite) -> (estado HTTP, cuerpo); lanza OSError si no hay respuesta.
Query = Callable[[str, Mapping[str, str], float], "tuple[int, bytes]"]


def http_get(url: str, headers: Mapping[str, str], timeout: float) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers=dict(headers), method="GET")
    try:
        with urllib.request.build_opener().open(request, timeout=timeout) as response:
            return response.status, response.read(MAX_BODY)
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, b""


def github_path(remote: str) -> str | None:
    """La ruta de un remoto de GitHub (`owner/nombre.git`, tal como venga), o `None` si es de otro sitio."""
    if "://" in remote:
        try:
            parts = urlsplit(remote)
            host = parts.hostname
        except ValueError:
            return None
        if parts.scheme.lower() not in _SCHEMES:
            return None
        path = parts.path
    else:
        match = re.fullmatch(r"(?:[^/\\:@]+@)?([^/\\:@]{2,}):(.*)", remote)
        if not match:
            return None
        host, path = match.groups()
    if not host or host.lower().rstrip(".") not in _HOSTS:
        return None
    return path.strip("/")


def github_repo(remote: str) -> tuple[str, str] | None:
    """`(owner, nombre)` de un remoto de GitHub; `None` si no es de GitHub o su ruta no es `owner/nombre`."""
    path = github_path(remote)
    if path is None:
        return None
    parts = [part for part in path.split("/") if part]
    if len(parts) != 2:
        return None
    owner, name = parts
    if name.lower().endswith(".git"):
        name = name[:-4]
    if not (_COMPONENT.fullmatch(owner) and _COMPONENT.fullmatch(name)):
        return None
    return owner, name


def same_repo(first: str, second: str) -> bool:
    """Si dos URL nombran el mismo repositorio: iguales; de GitHub con el mismo `owner/nombre` (sin mayúsculas); o
    con el mismo host y la misma ruta, sea cual sea el protocolo (`ssh`, `https`, `git@host:`, `file://`).

    Lo que se normaliza no cambia de repositorio: el usuario y el puerto de la URL, las mayúsculas del host, la barra
    final, el `.git` final en un host (no en una ruta local, donde `x` y `x.git` son carpetas distintas) y `\\` por
    `/` en una ruta local. Un host, un owner o una ruta distintos nunca casan.
    """
    if first == second:
        return True
    one, other = github_repo(first), github_repo(second)
    if one is not None or other is not None:
        return one is not None and other is not None and \
            tuple(part.lower() for part in one) == tuple(part.lower() for part in other)
    here, there = _location(first), _location(second)
    return here is not None and here == there


def _location(url: str) -> tuple[str, str] | None:
    """`(host, ruta)` de una URL de git, para compararla; host vacío para una ruta local. `None` si no se entiende."""
    if "://" in url:
        try:
            parts = urlsplit(url)
            host = parts.hostname or ""
        except ValueError:
            return None
        scheme = parts.scheme.lower()
        if scheme == "file":
            return ("", _local_path(unquote(parts.path))) if host in ("", "localhost") else None
        if scheme not in _SCHEMES or not host:
            return None
        path = unquote(parts.path)
    else:
        match = re.fullmatch(r"(?:[^/\\:@]+@)?([^/\\:@]{2,}):(.*)", url)
        if not match:
            return "", _local_path(url)
        host, path = match.groups()
    segments = [segment for segment in path.split("/") if segment]
    if not segments or any(segment in (".", "..") for segment in segments):
        return None
    if segments[-1].lower().endswith(".git"):
        segments[-1] = segments[-1][:-4]
        if not segments[-1]:
            return None
    return host.lower().rstrip("."), "/".join(segments)


def _local_path(path: str) -> str:
    """Una ruta local con `/`, sin barras repetidas ni la final, y la letra de unidad de Windows en minúscula."""
    path = path.replace("\\", "/")
    if re.match(r"/[A-Za-z]:/", path):  # `file:///C:/x`
        path = path[1:]
    if re.match(r"[A-Za-z]:", path):
        path = path[0].lower() + path[1:]
    lead = "//" if path.startswith("//") else "/" if path.startswith("/") else ""
    segments = [segment for segment in path.split("/") if segment and segment != "."]
    return lead + "/".join(segments)


def resolve_alias(remote: str) -> str:
    """El remoto tal como lo usará git, con los alias `url.<x>.insteadOf` aplicados; si git no lo dice, el mismo."""
    if remote.startswith("-"):
        return remote
    try:
        result = git.run("ls-remote", "--get-url", remote, check=False, timeout=10.0)
    except GvsdError:
        return remote
    return result.stdout.strip() or remote if result.returncode == 0 else remote


def check(remote: str, query: Query = http_get) -> str | None:
    """`public`, `private` (o inexistente: lo distingue el clon) o `unknown`; `None`, sin consulta, si no es de GitHub.

    Se comprueba el remoto que usará git, con los alias `insteadOf` aplicados, aunque el dado ya sea de GitHub: un
    alias puede llevar `github.com/acme/x` a otro owner, y entonces la consulta por el original diría lo que no es.
    """
    resolved = resolve_alias(remote)
    if github_path(resolved) is None:
        return None
    repo = github_repo(resolved)
    if repo is None:
        return UNKNOWN
    try:
        status, body = query(f"{API}{repo[0]}/{repo[1]}", dict(HEADERS), TIMEOUT)
    except (OSError, http.client.HTTPException, ValueError):
        return UNKNOWN
    if status == 404:
        return PRIVATE
    if status != 200:
        return UNKNOWN
    return _visibility(body)


def _visibility(body: bytes) -> str:
    """El campo `private` de la respuesta: un 200 llega también con un proxy que pone credenciales."""
    try:
        flag = json.loads(body).get("private")
    except (ValueError, AttributeError, RecursionError):
        return UNKNOWN
    if flag is True:
        return PRIVATE
    if flag is False:
        return PUBLIC
    return UNKNOWN


def _warn(message: str) -> None:
    print(f"gvsd: warning: {message}", file=sys.stderr)


def require_private(remote: str, *, strict: bool, query: Query = http_get,
                    warn: Callable[[str], None] = _warn) -> bool | None:
    """Falla con `public_repo`; si es desconocido, con `strict` (`init`) falla y sin él (clon nuevo) avisa.

    Devuelve `True` si es privado y `None` si no se comprobó o no se pudo saber.
    """
    result = check(remote, query)
    if result == PUBLIC:
        raise GvsdError("public_repo", f"the data repo {remote} is public: gvsd will not use it; make it private")
    if result == UNKNOWN:
        message = f"cannot tell whether the data repo {remote} is private (GitHub did not answer as expected)"
        if strict:
            raise GvsdError("privacy_unknown", message)
        warn(message)
    return True if result == PRIVATE else None
