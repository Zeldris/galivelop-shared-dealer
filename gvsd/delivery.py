"""Comprobar una Entrega en el repo de la carpeta actual (`docs/design/h3-cli.md`, «Entrega»).

La carpeta tiene que ser un checkout del Destino (el que da la Entrega). Un commit o un archivo que no está en el
remoto, `not_pushed` (la regla P2 del DDD); `--version` no se comprueba. El núcleo valida la transición antes: esto
solo corre cuando `deliver` valdría (`ops.transition` llama a `confirm`).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from gvsd import context, core, git, home as homes, paths
from gvsd.datarepo import Snapshot
from gvsd.errors import GvsdError

MAX_FILES = 1000
READ_TIMEOUT = 600.0  # leer los blobs de la Entrega
_LFS_VERSION = "version https://git-lfs.github.com/spec/v1"
REMOTE_TIMEOUT = 60.0  # `git fetch` y `git remote set-head`
_SHA = re.compile(r"[0-9A-Fa-f]{4,64}")
_VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")


def parse(commit: Optional[str], version: Optional[str], file: Optional[str]) -> Dict[str, str]:
    """La Entrega pedida, con lo que se puede comprobar sin git; `usage` si no se da exactamente una o está mal."""
    given = {key: value for key, value in (("commit", commit), ("version", version), ("file", file))
             if value is not None}
    if len(given) != 1:
        raise GvsdError("usage", "give exactly one of --commit, --version, --file, --answer and --answer-file")
    (kind, value), = given.items()
    value = value.strip()
    if kind == "commit":
        if not _SHA.fullmatch(value):
            raise GvsdError("usage", f"not a commit id (4 to 64 hexadecimal digits): {value!r}")
        # Provisional: `ops.transition` lo cambia por el sha entero que confirma `Checker`.
        return {"commit": value.lower()}
    if kind == "version":
        if not _VERSION.fullmatch(value):
            raise GvsdError("usage", f"not a version (digits and dots, with no v): {value!r}")
        return {"version": value}
    return {"file": _relative(value)}


@dataclass(frozen=True)
class Selection:
    """Los archivos que pide `deliver`: rutas de `--files` y `(clave, ruta, candidato)` de `--piece` y `--candidate`."""
    files: Tuple[str, ...] = ()
    pieces: Tuple[Tuple[str, str, bool], ...] = ()
    without: Tuple[str, ...] = ()

    @property
    def given(self) -> bool:
        return bool(self.files or self.pieces or self.without)

    def piece_keys(self) -> Dict[str, str]:
        """Cada clave con archivos y la primera ruta con que se dio."""
        keys: Dict[str, str] = {}
        for key, path, _ in self.pieces:
            keys.setdefault(key, path)
        return keys


def _key_path(option: str, text: str) -> Tuple[str, str]:
    key, equals, path = text.partition("=")
    if not equals or not key:
        raise GvsdError("usage", f"{option} takes <key>=<path>, and this has no key before an `=`: {text!r}")
    return key, _relative(path)


def parse_selection(files: Sequence[str], pieces: Sequence[str], candidates: Sequence[str],
                    without: Sequence[str], commit: bool) -> Selection:
    """Las opciones de archivos de `deliver`, sin git; `usage` si faltan `--commit` o hay solo `--without`."""
    if not (files or pieces or candidates or without):
        return Selection()
    if not commit:
        raise GvsdError("usage", "--files, --piece, --candidate and --without need --commit")
    if not (files or pieces or candidates):
        raise GvsdError("usage", "--without needs at least one of --files, --piece and --candidate")
    pairs = [(*_key_path("--piece", text), False) for text in pieces] + \
            [(*_key_path("--candidate", text), True) for text in candidates]
    return Selection(tuple(_relative(path) for path in files), tuple(pairs), tuple(without))


def _relative(path: str) -> str:
    text = path.replace("\\", "/")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if not parts or text.startswith("/") or ".." in parts or re.match(r"[A-Za-z]:", text):
        raise GvsdError("usage", f"not a path relative to the root of the repo: {path!r}")
    return "/".join(parts)


def _raw_origin(cwd: str | os.PathLike) -> Optional[str]:
    """El `origin` configurado, sin los alias `insteadOf` (los de la configuración de la máquina no son el Repo)."""
    result = git.run("config", "--get", "remote.origin.url", cwd=cwd, check=False)
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else homes.origin_url(cwd)


def _remote(*args: str, cwd: str | os.PathLike) -> git.GitResult:
    """Un git que habla con el remoto: sin respuesta a tiempo es `network`; cualquier otro fallo lo ve quien llama."""
    try:
        return git.run(*args, cwd=cwd, timeout=REMOTE_TIMEOUT, check=False)
    except git.GitError as exc:
        if exc.timed_out:
            raise GvsdError("network", f"{exc.message}: cannot check it against the remote") from exc
        raise


def _is_lfs_pointer(digest: git.BlobDigest) -> bool:
    if digest.size > 1024:
        return False
    try:
        text = digest.head.decode("utf-8")
    except UnicodeDecodeError:
        return False
    lines = text.split("\n")
    return (lines[0] == _LFS_VERSION and any(re.fullmatch(r"oid sha256:[0-9a-f]{64}", line) for line in lines)
            and any(re.fullmatch(r"size [0-9]+", line) for line in lines))


def read_files(selection: Selection, sha: str, cwd: str | os.PathLike) -> List[Dict[str, object]]:
    """Los archivos de `data.files`, leídos del commit `sha` (nunca del disco), en orden de ruta."""
    wanted = list(dict.fromkeys([*selection.files, *(path for _, path, _ in selection.pieces)]))
    listed = git.run("--literal-pathspecs", "ls-tree", "-r", "-z", "--full-tree", sha, "--", *wanted,
                     cwd=cwd, timeout=READ_TIMEOUT, text=False)
    entries: Dict[str, Tuple[str, str]] = {}  # ruta -> (modo, objeto)
    for record in filter(None, listed.stdout.split(b"\0")):
        meta, _, raw = record.partition(b"\t")
        try:
            path = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise GvsdError("usage", f"a file name under the delivered paths is not UTF-8: {raw!r}") from None
        mode, kind, oid = meta.decode("ascii").split(None, 2)
        if mode == "120000":
            raise GvsdError("usage", f"{path} is a symbolic link: deliver real files")
        if mode == "160000" or kind == "commit":
            raise GvsdError("usage", f"{path} is a submodule: deliver real files")
        if kind != "blob" or mode not in ("100644", "100755"):
            raise GvsdError("usage", f"{path} is not a regular file of the commit")
        if not core._is_relative_path(path):
            raise GvsdError("usage", f"{path} is not a path a delivery can carry (it must be relative, with / and "
                                     f"no empty, . or .. segments)")
        entries[path] = (mode, oid)

    def under(spec: str) -> List[str]:
        return [path for path in entries if path == spec or path.startswith(spec + "/")]

    chosen: Dict[str, Tuple[Optional[str], bool]] = {}  # ruta -> (pieza, candidato)
    for spec in selection.files:
        found = under(spec)
        if not found:
            raise GvsdError("usage", f"{spec} is not in the commit {sha[:7]}: commit and push it first")
        for path in found:
            chosen.setdefault(path, (None, False))
    for key, spec, candidate in selection.pieces:
        found = under(spec)
        if not found:
            raise GvsdError("usage", f"{spec} is not in the commit {sha[:7]}: commit and push it first")
        for path in found:
            before = chosen.get(path)
            if before is not None and before[0] is not None and before != (key, candidate):
                def given(piece: Optional[str], candidate: bool) -> str:
                    return f"the piece {piece!r} ({'--candidate' if candidate else '--piece'})"
                raise GvsdError("usage", f"{path} is given for {given(key, candidate)} and for "
                                         f"{given(before[0], before[1])}: a file is for one piece")
            chosen[path] = (key, candidate)
    if not chosen:
        raise GvsdError("usage", "no files to deliver")
    if len(chosen) > MAX_FILES:
        raise GvsdError("usage", f"{len(chosen)} files: a delivery carries at most {MAX_FILES}")
    paths.check_paths(sorted(chosen), "usage")  # lo que `fetch` rechazaría siempre no se entrega
    digests = git.blob_digests([entries[path][1] for path in chosen], cwd=cwd, timeout=READ_TIMEOUT)
    files: List[Dict[str, object]] = []
    for path in sorted(chosen):
        digest = digests[entries[path][1]]
        if _is_lfs_pointer(digest):
            raise GvsdError("usage", f"{path} is a Git LFS pointer, not the file: deliver the real file")
        item: Dict[str, object] = {"path": path, "size": digest.size, "sha256": digest.sha256}
        piece, candidate = chosen[path]
        if piece is not None:
            item["piece"] = piece
            if candidate:
                item["candidate"] = True
        files.append(item)
    return files


class Checker:
    """`ops.Confirm` de una Entrega: comprueba una vez (un reintento de la escritura no repite git ni el aviso)."""

    what = "the delivery"  # qué se comprueba, para los mensajes (`gvsd/change.py` comprueba así un borrador)

    def __init__(self, delivery: Dict[str, str], cwd: str | os.PathLike, warn: Callable[[str], None],
                 selection: Optional[Selection] = None) -> None:
        self.delivery, self.cwd, self.warn = delivery, cwd, warn
        self.selection = selection if selection is not None and selection.given else None
        self.files: Optional[List[Dict[str, object]]] = None  # los de `selection`, leídos del commit de la Entrega
        self._done: Optional[Dict[str, str]] = None
        self.failed: Optional[GvsdError] = None

    def __call__(self, repo: str, snapshot: Snapshot) -> Dict[str, str]:
        if self._done is None:
            try:
                self._done = self._check(repo, snapshot)
            except GvsdError as exc:
                self.failed = exc
                raise
        return self._done

    def _check(self, repo: str, snapshot: Snapshot) -> Dict[str, str]:
        if "version" in self.delivery:
            announced = core.compute(snapshot.events).published.get(repo, ())
            if not any(core.version_key(v) == core.version_key(self.delivery["version"]) for v in announced):
                self.warn(f"{repo} has not announced version {self.delivery['version']} yet "
                          f"(`gvsd announce {self.delivery['version']}`)")
            return self.delivery
        here = context.repo_of_origin(_raw_origin(self.cwd))
        if here != repo:
            raise GvsdError("not_in_repo", f"{self.what} is checked in a checkout of {repo}, and this folder is a "
                                           f"checkout of {here}: run it from {repo}")
        if "commit" not in self.delivery:
            return {"file": self._file()}
        sha = self._commit()
        if self.selection is not None:
            self.files = read_files(self.selection, sha, self.cwd)
        return {"commit": sha}

    def _fetch(self) -> None:
        result = _remote("fetch", "--prune", "origin", cwd=self.cwd)
        if result.returncode != 0:
            raise GvsdError("not_pushed", f"cannot fetch origin, so nothing proves it is pushed: "
                                          f"{result.stderr.strip() or 'git fetch failed'}")

    def _commit(self) -> str:
        wanted = self.delivery["commit"]
        self._fetch()
        found = git.run("rev-parse", "--verify", "--quiet", f"{wanted}^{{commit}}", cwd=self.cwd, check=False)
        sha = found.stdout.strip()
        if found.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", sha):
            raise GvsdError("not_pushed", f"{wanted} is not a commit of this repo (or the id is ambiguous): push it "
                                          f"and use its full id")
        if not sha.startswith(wanted.lower()):  # una etiqueta o rama con nombre de hexadecimal gana al sha abreviado
            raise GvsdError("usage", f"{wanted} names a ref, not a commit id (or is ambiguous): give the full commit id")
        contained = git.run("branch", "-r", "--list", "origin/*", "--contains", sha, cwd=self.cwd, check=False)
        if contained.returncode != 0 or not contained.stdout.strip():
            raise GvsdError("not_pushed", f"commit {sha[:7]} is not on any branch of origin: push it first")
        return sha

    def _file(self) -> str:
        path = self.delivery["file"]
        self._fetch()
        head = git.run("rev-parse", "--verify", "--quiet", "origin/HEAD", cwd=self.cwd, check=False)
        if head.returncode != 0:  # un checkout sin `origin/HEAD` (no es un clon): se pide al remoto
            _remote("remote", "set-head", "origin", "--auto", cwd=self.cwd)
        found = git.run("cat-file", "-e", f"origin/HEAD:{path}", cwd=self.cwd, check=False)
        if found.returncode != 0:
            raise GvsdError("not_pushed", f"{path} is not in the default branch of origin: push it first")
        return path
