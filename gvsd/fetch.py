"""`gvsd fetch`: traer al Origen los archivos de una Entrega, comprobados (`docs/design/h3-cli.md`, «Recibir»).

Los datos vienen de otro repo: las rutas, el tamaño y el `sha256` de cada archivo se comprueban antes de tocar la
carpeta de destino, y la escritura es todo o nada.
"""

from __future__ import annotations

import contextlib
import hashlib
import math
import os
import re
import secrets
import shutil
import signal
import stat
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from gvsd import context, core, delivery, git, home as homes, ids, paths
from gvsd.errors import GvsdError

FETCH_TIMEOUT = 600.0  # traer del Destino, entre todas las veces que haga falta
READ_TIMEOUT = 600.0  # leer sus blobs
STATUSES = ("delivered", "closed")
_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_CHUNK = 1 << 16
_WANTS = 400  # blobs que se piden de una vez: más no caben en una línea de órdenes de Windows
_LINK_TAGS = (0xA000000C, 0xA0000003)  # enlace simbólico y junction de Windows


class Verbatim(str):
    """Una ruta del checkout que la CLI enseña tal cual: tapar en ella un secreto parecido daría otro archivo."""


# Una línea para personas, en trozos: solo los `Verbatim` se libran del `Redactor`.
Line = Tuple[str, ...]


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
    paths.check_paths([file["path"] for file in message.files])
    base = _into(into, cwd, top)
    strip = _common_depth([file["path"] for file in message.files])
    items = [_Item(file, base.joinpath(*file["path"].split("/")[strip:])) for file in chosen]
    _outside_git(items, top)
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
    return {"id": message.id, "commit": sha, "into": Verbatim(_shown(base, top)), "files": [
        {"path": Verbatim(item.path), "to": Verbatim(_shown(item.target, top)), "status": item.status,
         **{key: item.file[key] for key in ("piece", "candidate") if key in item.file}} for item in items]}


def lines(message: core.Message, document: Dict[str, Any]) -> List[Line]:
    """El texto para personas de un documento de `fetch`."""
    counts = [sum(1 for file in document["files"] if file["status"] == status)
              for status in ("written", "replaced", "same")]
    rows: List[Line] = [
        (f"gvsd: {ids.short_id(message.channel, message.id)} fetched from {message.to} (commit "
         f"{document['commit'][:7]}) into ", document["into"],
         f": {counts[0]} written, {counts[1]} replaced, {counts[2]} already there")]
    for file in document["files"]:
        tag = f"  [{'candidate of' if file.get('candidate') else 'piece'} {file['piece']}]" if "piece" in file else ""
        rows.append((f"  {file['status']:<8}  ", file["to"], tag))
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

def _common_depth(files: Sequence[str]) -> int:
    """Cuántas carpetas comparten todas las rutas desde la raíz."""
    folders = [path.split("/")[:-1] for path in files]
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
    if any(part.casefold() == ".git" for part in inside.parts) or _in_git(inside, top, _git_folders(top)):
        raise GvsdError("usage", f"--into {into!r} is inside the git folder of the checkout")
    return base


def _git_folders(top: Path) -> List[Path]:
    """Las carpetas de git que están dentro del checkout, relativas a `top` y sin repetir.

    Pueden no llamarse `.git`. Una que está fuera no cuenta, aunque contenga el checkout (un worktree dentro de un
    repo bare). `samefile`, y no los nombres, dice si está dentro: git puede dar la misma carpeta con otras mayúsculas.
    """
    found = git.run("rev-parse", "--absolute-git-dir", "--git-common-dir", cwd=top).stdout.splitlines()
    inside: List[Path] = []
    for folder in ((top / line).resolve() for line in found):
        root = next((parent for parent in (folder, *folder.parents) if os.path.samefile(parent, top)), None)
        if root is not None:
            inside.append(folder.relative_to(root))
    return list(dict.fromkeys(inside))


def _in_git(path: Path, top: Path, folders: Sequence[Path]) -> bool:
    """Si `path` cae en una de `folders`, las tres rutas vistas desde `top`: por el nombre o por ser la misma carpeta.

    El nombre solo no basta: Windows da a `gitmetadata` otro corto (`GITMET~1`) que lleva al mismo sitio.
    """
    parts = _comparable(path)
    if any(parts[:len(folder.parts)] == _comparable(folder) for folder in folders):
        return True
    here = top
    for part in path.parts if folders else ():
        here = here / part
        try:
            if any(os.path.samefile(here, top / folder) for folder in folders):
                return True
        except OSError:  # no existe, y lo de debajo tampoco; si es que no se puede mirar, `_inspect` falla ahí
            return False
    return False


def _comparable(path: Path) -> Tuple[str, ...]:
    # Sin mayúsculas ni forma Unicode: donde no cuentan, `META/config` es `meta/config`.
    return tuple(paths.folded(part) for part in path.parts)


def _outside_git(items: Sequence[_Item], top: Path) -> None:
    """`unsafe_path` si un archivo caería en la carpeta de git, aunque `--into` esté fuera de ella."""
    folders = _git_folders(top)
    for item in items:
        if _in_git(item.target.relative_to(top), top, folders):
            raise GvsdError("unsafe_path", f"the delivered path {item.path!r} goes to {_shown(item.target, top)}, "
                                           f"inside the git folder of the checkout")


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


@dataclass(frozen=True)
class _Source:
    """El remoto del Destino, para traer de él a repos temporales dentro de `work`, con un solo plazo para todo."""
    remote: str
    sha: str
    what: str
    work: Path
    config: Tuple[str, ...]
    deadline: float

    def repo(self, name: str) -> Path:
        bare = self.work / name
        # `--object-format` pide git 2.29: solo con sha256. Sin ella, que no mande el formato por defecto de la máquina,
        # ni por su configuración ni por el entorno, que puede más.
        wide = ["--object-format=sha256"] if len(self.sha) == 64 else []
        git.run("init", "--quiet", "--bare", "--template=", *wide, str(bare),
                config=(*self.config, "init.defaultObjectFormat=sha1"), without=("GIT_DEFAULT_HASH",))
        return bare

    def fetch(self, bare: Path, *options: str, wants: Sequence[str]) -> git.GitResult:
        # El remoto va con nombre (el de la carpeta, al azar) y no por su URL: con `--filter`, git apunta el remoto en la
        # configuración del repo. Así no queda escrita una URL con credenciales, y un git que más tarde quisiera traer
        # por su cuenta un objeto que falta no sabe de dónde: falla sin salir a la red.
        name = self.work.name
        try:
            return git.run("fetch", "--quiet", "--no-tags", "--no-recurse-submodules", *options, "--", name, *wants,
                           cwd=bare, git_dir=bare, config=(*self.config, f"remote.{name}.url={self.remote}"),
                           timeout=max(1, math.ceil(self.deadline - time.monotonic())), check=False)
        except git.GitError as exc:
            if exc.timed_out:
                raise GvsdError("network", f"{exc.message}: cannot fetch the {self.what}") from exc
            raise


def _bring(remote: str, repo: str, sha: str, items: Sequence[_Item], work: Path) -> Dict[str, Path]:
    """Trae los archivos del commit a un repo temporal y deja en `work` los bytes de cada uno, ya comprobados."""
    hooks, blobs = work / "no-hooks", work / "blobs"
    hooks.mkdir()
    blobs.mkdir()
    what = f"commit {sha[:7]} of {repo}"
    # Ni plantilla ni `core.hooksPath` de la máquina: ningún gancho corre aquí.
    config = (f"core.hooksPath={hooks}", "protocol.version=2", *git.NO_MAINTENANCE)
    source = _Source(remote, sha, what, work, config, time.monotonic() + FETCH_TIMEOUT)
    wanted = [item.path for item in items]
    bare, entries, sizes = _only_listed(source, repo, wanted) or _whole(source, repo, wanted)
    # El tamaño, antes de volcar nada: un blob mucho mayor de lo que dice la Entrega llenaría el disco.
    _same(what, [item.path for item in items if sizes.get(entries[item.path].oid) != item.file["size"]])
    digests = git.blob_digests([entry.oid for entry in entries.values()], cwd=bare, git_dir=bare,
                               timeout=READ_TIMEOUT, into=blobs)
    _same(what, [item.path for item in items if digests[entries[item.path].oid].sha256 != item.file["sha256"]])
    return {path: blobs / entry.oid for path, entry in entries.items()}


# El repo con los blobs, lo que hay en cada ruta y lo que ocupa cada blob del repo.
_Brought = Tuple[Path, Dict[str, "_Entry"], Dict[str, int]]


def _only_listed(source: _Source, repo: str, wanted: Sequence[str]) -> Optional[_Brought]:
    """Trae las carpetas del commit y luego, por su id, solo los blobs de `wanted`.

    `None` si el remoto o el git de la máquina no dan para tanto (sin filtros, o sin servir un blob suelto). Un remoto
    que no conoce los filtros los pasa por alto y lo manda todo: entonces no hay nada más que traer.
    """
    trees = source.repo("trees.git")
    if source.fetch(trees, "--depth=1", "--filter=blob:none", wants=[source.sha]).returncode != 0:
        return None
    _check_commit(trees, source.sha, repo)
    try:
        entries = _entries(trees, source.sha, repo, wanted)
    except git.GitError as exc:
        if exc.timed_out:
            raise
        return None  # faltan carpetas: el remoto filtró más de lo pedido
    oids = list(dict.fromkeys(entry.oid for entry in entries.values()))
    sizes = _blob_sizes(trees)
    if all(oid in sizes for oid in oids):
        return trees, entries, sizes
    # En otro repo, vacío: en el de las carpetas, git diría al remoto que ya tiene el commit y con él sus blobs.
    files = source.repo("files.git")
    for start in range(0, len(oids), _WANTS):
        if source.fetch(files, wants=oids[start:start + _WANTS]).returncode != 0:
            return None
    sizes = _blob_sizes(files)
    return (files, entries, sizes) if all(oid in sizes for oid in oids) else None


def _whole(source: _Source, repo: str, wanted: Sequence[str]) -> _Brought:
    """Trae el commit con todos sus archivos, lo que sabe hacer cualquier remoto."""
    bare = source.repo("repo.git")
    found = source.fetch(bare, "--depth=1", wants=[source.sha])
    if found.returncode != 0:
        raise GvsdError("not_available", f"cannot fetch the {source.what}: the repo does not answer, you have no "
                                         f"access to it or the commit is no longer there: {found.stderr.strip()}")
    _check_commit(bare, source.sha, repo)
    return bare, _entries(bare, source.sha, repo, wanted), _blob_sizes(bare)


def _check_commit(bare: Path, sha: str, repo: str) -> None:
    commit = git.run("rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}", cwd=bare, git_dir=bare,
                     check=False)
    if commit.returncode != 0 or commit.stdout.strip() != sha:
        raise GvsdError("not_available", f"{sha[:7]} is not a commit of {repo}")


def _blob_sizes(bare: Path) -> Dict[str, int]:
    """Lo que ocupa cada blob que está de verdad en `bare`; preguntar por uno que falta haría que git saliera a por él."""
    listed = git.run("cat-file", "--batch-all-objects", "--batch-check", cwd=bare, git_dir=bare, timeout=READ_TIMEOUT)
    records = (line.split() for line in listed.stdout.splitlines())
    return {oid: int(size) for oid, kind, size in records if kind == "blob"}


def _same(what: str, wrong: Sequence[str]) -> None:
    if wrong:
        raise GvsdError("checksum", f"the size or the sha256 in the {what} is not the one of the delivery: "
                                    f"{', '.join(wrong)}. Nothing was written")


@dataclass(frozen=True)
class _Entry:
    """Un archivo del commit: su modo y su objeto."""
    mode: str
    oid: str


def _entries(bare: Path, sha: str, repo: str, wanted: Sequence[str]) -> Dict[str, _Entry]:
    """Lo que hay en cada ruta del commit; `not_available` si alguna no es en él un archivo normal."""
    # Sin `-l`: pediría al remoto cada blob que falta. El árbol entero y no `-- <rutas>`: mil rutas no caben en una
    # línea de órdenes de Windows.
    listed = git.run("ls-tree", "-r", "-z", "--full-tree", sha, cwd=bare, git_dir=bare, timeout=READ_TIMEOUT,
                     text=False)
    names = {path.encode("utf-8"): path for path in wanted}
    found: Dict[str, _Entry] = {}
    for record in filter(None, listed.stdout.split(b"\0")):
        meta, _, raw = record.partition(b"\t")
        if raw in names:
            mode, _, oid = meta.decode("ascii").split()
            found[names[raw]] = _Entry(mode, oid)
    links = {"120000": "is a symbolic link", "160000": "is a submodule"}
    for path in wanted:
        mode = found[path].mode if path in found else None
        if mode not in ("100644", "100755"):
            why = "is not a file" if mode is None else links.get(mode, "is not a regular file")
            raise GvsdError("not_available", f"{path} {why} in the commit {sha[:7]} of {repo}")
    return {path: found[path] for path in wanted}


# --- escribir: todo o nada ---

def _write(pending: Sequence[Tuple[_Item, Path]], top: Path) -> None:
    """Copia cada archivo a un temporal a su lado y, con todos copiados, los pone en su sitio; si algo falla, lo deshace.

    Cada paso se apunta antes de darlo: un Ctrl-C en medio también se deshace. Con todos en su sitio ya no hay vuelta
    atrás (las copias de lo sustituido se borran): desde ahí, un Ctrl-C termina la limpieza y deja todo hecho.
    """
    folders: List[Path] = []
    temps: List[Path] = []
    staged: List[Tuple[_Item, Path, Optional[Path]]] = []
    placed: List[Tuple[_Item, Path, Optional[Path]]] = []
    done = False
    try:
        for item, blob in pending:
            _make_folders(item.target.parent, folders)
            temp = _beside(item.target, temps)
            _copy(blob, temp, _permissions(item.target) if item.status == "replaced" else None)
            backup = None
            if item.status == "replaced":
                backup = _beside(item.target, temps)
                _back_up(item.target, backup)
            staged.append((item, temp, backup))
        for step in staged:
            item, temp, _ = step
            if item.status == "written" and os.path.lexists(item.target):
                raise GvsdError("exists", f"{_shown(item.target, top)} appeared while fetching; nothing was changed")
            placed.append(step)
            os.replace(temp, item.target)
        done = True
        with _uninterrupted():
            _discard(temps)
    except BaseException as exc:
        with _uninterrupted():
            lost = [] if done else _undo(placed, temps)
            _discard(temps)
            for folder in reversed([] if done else folders):
                with contextlib.suppress(OSError):  # alguien puso algo dentro mientras tanto: se queda
                    folder.rmdir()
        if lost:
            raise GvsdError("git", f"cannot write the files of the delivery: {exc}; and could not undo it all: "
                                   f"{'; '.join(lost)}") from exc
        raise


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


def _permissions(path: Path) -> int:
    """Los del archivo que se sustituye, sin setuid ni setgid: el contenido nuevo viene de otro repo."""
    return stat.S_IMODE(os.lstat(path).st_mode) & 0o777


def _copy(source: Path, temp: Path, mode: Optional[int] = None) -> None:
    """Copia `source` en `temp`, que no puede existir; sin `mode`, con los permisos normales de la persona."""
    # Con `mode`, nace 0600: quien lo abriera antes del `chmod` leería después todo lo que se escriba.
    with open(source, "rb") as reader, open(temp, "xb", opener=None if mode is None else _private) as writer:
        if mode is not None:
            os.chmod(temp, mode)
        shutil.copyfileobj(reader, writer, _CHUNK)


def _private(path: str, flags: int) -> int:
    """El `opener` de un archivo 0600; `open` ya pone en `flags` la creación exclusiva y, en Windows, `O_BINARY`."""
    return os.open(path, flags, 0o600)


def _back_up(target: Path, backup: Path) -> None:
    """Como `shutil.copy2`, que crea la copia con los permisos del umask, pero 0600 hasta tener los de `target`."""
    if _kind(target) != "file":  # cambió después de `_inspect`: un enlace se copia como enlace y una tubería falla
        shutil.copy2(target, backup, follow_symlinks=False)
        return
    _copy(target, backup, 0o600)
    shutil.copystat(target, backup, follow_symlinks=False)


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
