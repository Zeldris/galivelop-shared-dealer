"""`gvsd fetch`: traer al Origen los archivos de una Entrega, comprobados (`docs/design/h3-cli.md`, «Recibir»).

Los datos vienen de otro repo: las rutas, el tamaño y el `sha256` de cada archivo se comprueban antes de tocar la
carpeta de destino, y la escritura es todo o nada.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import secrets
import shutil
import signal
import stat
import tempfile
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from gvsd import context, core, delivery, git, home as homes, ids
from gvsd.errors import GvsdError

FETCH_TIMEOUT = 600.0  # traer el commit entregado, con su árbol entero
READ_TIMEOUT = 600.0  # leer sus blobs
STATUSES = ("delivered", "closed")
_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_CHUNK = 1 << 16
_BAD_CHARACTERS = set('<>:"|?*\\')
_RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])", re.IGNORECASE)
_LINK_TAGS = (0xA000000C, 0xA0000003)  # enlace simbólico y junction de Windows


@dataclass
class _Item:
    """Un archivo de la Entrega, dónde cae y qué se hace con él."""
    file: Dict[str, Any]
    target: Path
    status: str = "written"

    @property
    def path(self) -> str:
        return self.file["path"]


def fetch(message: core.Message, cwd: str | os.PathLike, into: str, *, pieces: Sequence[str] = (),
          force: bool = False, learn: Callable[[str], None] = lambda text: None) -> Dict[str, Any]:
    """Escribe en `into` los archivos de la Entrega de `message` (todos, o los de `pieces`) y devuelve el documento.

    `cwd` tiene que ser un checkout del Origen. `learn` recibe el remoto del Destino antes de usarlo: puede llevar
    credenciales, y ningún mensaje las enseña.
    """
    top, origin = _checkout(message, cwd)
    sha = _available(message)
    chosen = _chosen(message, pieces)
    check_paths([file["path"] for file in message.files])
    base = _into(into, cwd, top)
    strip = _common_depth([file["path"] for file in message.files])
    items = [_Item(file, base.joinpath(*file["path"].split("/")[strip:])) for file in chosen]
    try:
        _inspect(items, top, force)  # antes de la red: lo que ya se sabe que no vale no descarga nada
        with _workspace() as work:
            remote = homes.complete_short(origin, message.to)
            learn(remote)
            blobs = _bring(remote, message.to, sha, items, work)
            _inspect(items, top, force)
            _write([(item, blobs[item.path]) for item in items if item.status != "same"], top)
    except OSError as exc:
        raise GvsdError("git", f"cannot write the files of the delivery: {exc}; nothing was changed") from exc
    return {"id": message.id, "commit": sha, "into": _shown(base, top), "files": [
        {"path": item.path, "to": _shown(item.target, top), "status": item.status,
         **{key: item.file[key] for key in ("piece", "candidate") if key in item.file}} for item in items]}


def lines(message: core.Message, document: Dict[str, Any]) -> List[str]:
    """El texto para personas de un documento de `fetch`."""
    counts = [sum(1 for file in document["files"] if file["status"] == status)
              for status in ("written", "replaced", "same")]
    rows = [f"gvsd: {ids.short_id(message.channel, message.id)} fetched from {message.to} (commit "
            f"{document['commit'][:7]}) into {document['into']}: {counts[0]} written, {counts[1]} replaced, "
            f"{counts[2]} already there"]
    for file in document["files"]:
        tag = f"  [{'candidate of' if file.get('candidate') else 'piece'} {file['piece']}]" if "piece" in file else ""
        rows.append(f"  {file['status']:<8}  {file['to']}{tag}")
    return rows


# --- lo que se pide ---

def _checkout(message: core.Message, cwd: str | os.PathLike) -> Tuple[Path, str]:
    """La raíz del checkout del Origen en `cwd` y su `origin` sin alias; `not_in_repo` si no lo es."""
    origin = delivery._raw_origin(cwd)
    try:
        here = context.repo_of_origin(origin)
    except GvsdError as exc:
        raise GvsdError("not_in_repo", f"the files go to a checkout of {message.origin}, and this folder has no git "
                                       f"origin that names a repo: run `fetch` from a checkout of it") from exc
    if here != message.origin:
        raise GvsdError("not_in_repo", f"the files go to a checkout of {message.origin}, and this folder is a "
                                       f"checkout of {here}: run `fetch` from {message.origin}")
    found = git.run("rev-parse", "--show-toplevel", cwd=cwd, check=False)
    top = found.stdout.rstrip("\r\n")
    if found.returncode != 0 or not top:
        raise GvsdError("not_in_repo", f"this folder is not inside a working tree of {message.origin}: "
                                       f"{found.stderr.strip()}")
    return Path(top).resolve(), origin


def _available(message: core.Message) -> str:
    """El commit de la Entrega vigente; `not_available` si la Petición no tiene archivos que traer."""
    short = ids.short_id(message.channel, message.id)
    if message.effective_status not in STATUSES:
        raise GvsdError("not_available", f"{short} is {message.effective_status}, not delivered: there is nothing to "
                                         f"fetch")
    if not message.files:
        raise GvsdError("not_available", f"the delivery of {short} carries no files (`gvsd show {short}` says what "
                                         f"was delivered)")
    sha = (message.delivery or {}).get("commit", "")
    if not _SHA.fullmatch(sha):  # viene de un evento: solo un sha entero llega a git
        raise GvsdError("not_available", f"the delivery of {short} does not carry a full commit id: {sha!r}")
    return sha


def _chosen(message: core.Message, pieces: Sequence[str]) -> List[Dict[str, Any]]:
    known = {file["piece"] for file in message.files if "piece" in file}
    unknown = [key for key in dict.fromkeys(pieces) if key not in known]
    if unknown:
        raise GvsdError("usage", f"the delivery has no files for the piece {', '.join(map(repr, unknown))} (pieces "
                                 f"with files: {', '.join(sorted(known)) or 'none'})")
    return [file for file in message.files if not pieces or file.get("piece") in pieces]


# --- rutas ---

def check_paths(paths: Sequence[str]) -> None:
    """`unsafe_path` si alguna ruta entregada no puede escribirse en cualquier plataforma, o si dos chocan."""
    for path in paths:
        reason = _unsafe(path)
        if reason:
            raise GvsdError("unsafe_path", f"the delivered path {path!r} is not safe to write: {reason}")
    files: Dict[str, str] = {}
    for path in paths:
        other = files.setdefault(_folded(path), path)
        if other is not path:
            raise GvsdError("unsafe_path", f"the delivered paths {other!r} and {path!r} are the same file where case "
                                           f"or Unicode form do not count")
    for path in paths:
        parts = path.split("/")
        for depth in range(1, len(parts)):
            other = files.get(_folded("/".join(parts[:depth])))
            if other is not None:
                raise GvsdError("unsafe_path", f"the delivered path {other!r} is a file and {path!r} needs a folder "
                                               f"with that name")


def _folded(text: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text).casefold())


def _unsafe(path: str) -> Optional[str]:
    """Por qué no se puede escribir una ruta entregada, o `None`."""
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return "it is not valid Unicode"
    for segment in path.split("/"):
        if segment in ("", ".", ".."):
            return "it must be relative, with no empty, . or .. segments"
        bad = [c for c in segment if c in _BAD_CHARACTERS or unicodedata.category(c) == "Cc"]
        if bad:
            return f"it has the character {bad[0]!r}"
        if segment[-1] in ". ":
            return f"{segment!r} ends in a dot or a space"
        if _RESERVED.fullmatch(segment.split(".")[0].rstrip(" ")):
            return f"{segment!r} is a reserved name in Windows"
        # Lo que macOS ignora en un nombre (caracteres de formato) y el nombre corto que Windows da a `.git`.
        plain = "".join(c for c in segment if unicodedata.category(c) != "Cf").casefold()
        if plain in (".git", "git~1"):
            return f"{segment!r} is the folder of git"
    return None


def _common_depth(paths: Sequence[str]) -> int:
    """Cuántas carpetas comparten todas las rutas desde la raíz."""
    folders = [path.split("/")[:-1] for path in paths]
    depth = 0
    while all(len(folder) > depth for folder in folders) and len({folder[depth] for folder in folders}) == 1:
        depth += 1
    return depth


def _into(into: str, cwd: str | os.PathLike, top: Path) -> Path:
    """La carpeta de destino sin enlaces; `usage` si queda fuera del checkout o dentro de su `.git`."""
    if not into.strip():
        raise GvsdError("usage", "--into is empty")
    try:
        base = Path(os.path.abspath(cwd), into).resolve()
        inside = base.relative_to(top)
    except (OSError, RuntimeError) as exc:  # un bucle de enlaces
        raise GvsdError("usage", f"cannot use --into {into!r}: {exc}") from exc
    except ValueError:
        raise GvsdError("usage", f"--into {into!r} is outside the checkout {top}") from None
    found = git.run("rev-parse", "--absolute-git-dir", "--git-common-dir", cwd=top).stdout.splitlines()
    folders = [(top / line).resolve() for line in found]
    if any(part.casefold() == ".git" for part in inside.parts) or \
            any(base == folder or folder in base.parents for folder in folders):
        raise GvsdError("usage", f"--into {into!r} is inside the git folder of the checkout")
    return base


def _shown(path: Path, top: Path) -> str:
    return path.relative_to(top).as_posix()


# --- lo que ya hay en el disco ---

def _kind(path: Path) -> str:
    """`absent`, `link` (también una junction), `folder`, `file` u `other`, sin seguir enlaces."""
    try:
        found = os.lstat(path)
    except FileNotFoundError:
        return "absent"
    if stat.S_ISLNK(found.st_mode) or getattr(found, "st_reparse_tag", 0) in _LINK_TAGS:
        return "link"
    if stat.S_ISDIR(found.st_mode):
        return "folder"
    return "file" if stat.S_ISREG(found.st_mode) else "other"


def _inspect(items: Sequence[_Item], top: Path, force: bool) -> None:
    """Pone el `status` de cada archivo según lo que hay en su sitio; `unsafe_path` o `exists` si no puede ir ahí."""
    kinds: Dict[Path, str] = {}
    blocked: List[str] = []
    different: List[str] = []

    def kind(path: Path) -> str:
        if path not in kinds:
            kinds[path] = _kind(path)
            if kinds[path] == "link":
                raise GvsdError("unsafe_path", f"{_shown(path, top)} is a link: a delivery is not written through "
                                               f"links")
        return kinds[path]

    for item in items:
        item.status = "written"
        folder, obstacle = top, None
        for part in item.target.relative_to(top).parts[:-1]:
            folder = folder / part
            if kind(folder) != "folder":
                obstacle = folder
                break
        if obstacle is not None:
            if kind(obstacle) != "absent":
                blocked.append(f"{_shown(obstacle, top)} (not a folder)")
            continue
        there = kind(item.target)
        if there == "file":
            if os.lstat(item.target).st_size == item.file["size"] and _sha256(item.target) == item.file["sha256"]:
                item.status = "same"
            else:
                item.status = "replaced"
                different.append(_shown(item.target, top))
        elif there != "absent":
            blocked.append(f"{_shown(item.target, top)} (not a file)")
    if blocked:
        raise GvsdError("exists", f"something else is where the delivery goes: {', '.join(dict.fromkeys(blocked))}; "
                                  f"move it away (--force does not replace it). Nothing was written")
    if different and not force:
        raise GvsdError("exists", f"already there with other content: {', '.join(different)}; --force replaces "
                                  f"them. Nothing was written")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --- traer y comprobar ---

@contextlib.contextmanager
def _workspace() -> Iterator[Path]:
    """Una carpeta temporal que se borra siempre, también con los objetos de git, de solo lectura en Windows."""
    folder = tempfile.TemporaryDirectory(prefix="gvsd-fetch-", ignore_cleanup_errors=True)
    try:
        yield Path(folder.name)
    finally:
        with _uninterrupted():
            folder.cleanup()


@contextlib.contextmanager
def _uninterrupted() -> Iterator[None]:
    """Sin Ctrl-C mientras se limpia: uno segundo, impaciente, dejaría a medias lo que el primero mandó deshacer."""
    previous = signal.getsignal(signal.SIGINT)
    if threading.current_thread() is not threading.main_thread() or previous is None:
        yield
        return
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


def _bring(remote: str, repo: str, sha: str, items: Sequence[_Item], work: Path) -> Dict[str, Path]:
    """Trae el commit a un repo temporal y deja en `work` los bytes de cada archivo, ya comprobados."""
    bare, hooks, blobs = work / "repo.git", work / "no-hooks", work / "blobs"
    hooks.mkdir()
    blobs.mkdir()
    # Ni plantilla ni `core.hooksPath` de la máquina: ningún gancho corre aquí.
    config = (f"core.hooksPath={hooks}", "protocol.version=2", *git.NO_MAINTENANCE)
    git.run("init", "--quiet", "--bare", "--template=", f"--object-format={'sha256' if len(sha) == 64 else 'sha1'}",
            str(bare), config=config)
    what = f"commit {sha[:7]} of {repo}"
    try:
        found = git.run("fetch", "--quiet", "--depth=1", "--no-tags", "--no-recurse-submodules", "--", remote, sha,
                        cwd=bare, config=config, timeout=FETCH_TIMEOUT, check=False)
    except git.GitError as exc:
        if exc.timed_out:
            raise GvsdError("network", f"{exc.message}: cannot fetch the {what}") from exc
        raise
    if found.returncode != 0:
        raise GvsdError("not_available", f"cannot fetch the {what}: the repo does not answer, you have no access to "
                                         f"it or the commit is no longer there: {found.stderr.strip()}")
    commit = git.run("rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}", cwd=bare, check=False)
    if commit.returncode != 0 or commit.stdout.strip() != sha:
        raise GvsdError("not_available", f"{sha[:7]} is not a commit of {repo}")
    oids = _entries(bare, sha, repo, [item.path for item in items])
    digests = git.blob_digests(list(oids.values()), cwd=bare, timeout=READ_TIMEOUT, into=blobs)
    wrong = []
    for item in items:
        digest = digests[oids[item.path]]
        if (digest.size, digest.sha256) != (item.file["size"], item.file["sha256"]):
            wrong.append(item.path)
    if wrong:
        raise GvsdError("checksum", f"the size or the sha256 in the {what} is not the one of the delivery: "
                                    f"{', '.join(wrong)}. Nothing was written")
    return {path: blobs / oid for path, oid in oids.items()}


def _entries(bare: Path, sha: str, repo: str, paths: Sequence[str]) -> Dict[str, str]:
    """El blob de cada ruta en el commit; `not_available` si alguna no es en él un archivo normal."""
    # El árbol entero y no `-- <rutas>`: mil rutas no caben en una línea de órdenes de Windows.
    listed = git.run("ls-tree", "-r", "-z", "--full-tree", sha, cwd=bare, timeout=READ_TIMEOUT, text=False)
    wanted = {path.encode("utf-8"): path for path in paths}
    found: Dict[str, Tuple[str, str]] = {}
    for record in filter(None, listed.stdout.split(b"\0")):
        meta, _, raw = record.partition(b"\t")
        if raw in wanted:
            mode, _, oid = meta.decode("ascii").split(None, 2)
            found[wanted[raw]] = (mode, oid)
    names = {"120000": "is a symbolic link", "160000": "is a submodule"}
    for path in paths:
        mode = found[path][0] if path in found else None
        if mode not in ("100644", "100755"):
            why = "is not a file" if mode is None else names.get(mode, "is not a regular file")
            raise GvsdError("not_available", f"{path} {why} in the commit {sha[:7]} of {repo}")
    return {path: found[path][1] for path in paths}


# --- escribir: todo o nada ---

def _write(pending: Sequence[Tuple[_Item, Path]], top: Path) -> None:
    """Copia cada archivo a un temporal a su lado y, con todos copiados, los pone en su sitio; si algo falla, lo deshace.

    Cada paso se apunta antes de darlo: un Ctrl-C en medio también se deshace.
    """
    folders: List[Path] = []
    temps: List[Path] = []
    staged: List[Tuple[_Item, Path, Optional[Path]]] = []
    placed: List[Tuple[_Item, Path, Optional[Path]]] = []
    try:
        for item, blob in pending:
            _make_folders(item.target.parent, folders)
            temp = _beside(item.target, temps)
            _copy(blob, temp)
            backup = None
            if item.status == "replaced":
                backup = _beside(item.target, temps)
                shutil.copy2(item.target, backup, follow_symlinks=False)
            staged.append((item, temp, backup))
        for step in staged:
            item, temp, _ = step
            if item.status == "written" and os.path.lexists(item.target):
                raise GvsdError("exists", f"{_shown(item.target, top)} appeared while fetching; nothing was changed")
            placed.append(step)
            os.replace(temp, item.target)
    except BaseException as exc:
        with _uninterrupted():
            lost = _undo(placed, temps)
            _discard(temps)
            for folder in reversed(folders):
                with contextlib.suppress(OSError):  # alguien puso algo dentro mientras tanto: se queda
                    folder.rmdir()
        if lost:
            raise GvsdError("git", f"cannot write the files of the delivery: {exc}; and could not undo it all: "
                                   f"{'; '.join(lost)}") from exc
        raise
    with _uninterrupted():
        _discard(temps)


def _undo(placed: Sequence[Tuple[_Item, Path, Optional[Path]]], temps: List[Path]) -> List[str]:
    """Quita los archivos nuevos y devuelve a los sustituidos su contenido; lo que no pudo, dicho con su copia."""
    lost = []
    for item, temp, backup in reversed(placed):
        if os.path.lexists(temp):
            continue  # apuntado, pero no llegó a ponerse: lo que haya en su sitio no es nuestro
        try:
            if backup is None:
                _unlink(item.target)
            else:
                os.replace(backup, item.target)
        except OSError as exc:
            if backup is None:
                lost.append(f"{item.target} stays ({exc})")
            else:
                temps.remove(backup)
                lost.append(f"the previous content of {item.target} is in {backup} ({exc})")
    return lost


def _make_folders(folder: Path, made: List[Path]) -> None:
    """Crea `folder` y las que falten por encima, apuntando en `made` solo las que crea."""
    missing = []
    while not os.path.lexists(folder):
        missing.append(folder)
        folder = folder.parent
    for path in reversed(missing):
        made.append(path)
        try:
            path.mkdir()
        except BaseException as exc:
            if isinstance(exc, OSError):
                made.pop()
            raise


def _beside(target: Path, temps: List[Path]) -> Path:
    temp = target.with_name(f".gvsd-{secrets.token_hex(8)}.tmp")
    temps.append(temp)
    return temp


def _copy(source: Path, temp: Path) -> None:
    # `open` y no `mkstemp`, que crea 0600: el archivo queda con los permisos normales de la persona.
    with open(source, "rb") as reader, open(temp, "xb") as writer:
        shutil.copyfileobj(reader, writer, _CHUNK)


def _discard(temps: Sequence[Path]) -> None:
    for temp in temps:
        with contextlib.suppress(OSError):
            _unlink(temp)


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except PermissionError:  # en Windows, un archivo de solo lectura (la copia de uno que lo era)
        os.chmod(path, stat.S_IWRITE)
        path.unlink()
