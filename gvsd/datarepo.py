"""El Repo de datos: leerlo y escribirlo a través de un clon local sincronizado (`docs/design/h2-repo-datos.md`).

El clon es una caché: cada sesión (con el candado tomado) lo deja igual que la rama remota que conoce, y no queda
en él ningún commit sin subir. Los archivos se listan desde el índice de git, nunca recorriendo la carpeta.
"""

from __future__ import annotations

import json
import os
import random
import re
import shutil
import stat
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Tuple

from gvsd import consumes as consumption, core, git, home as homes, ids, lock, members as team, privacy, schemas
from gvsd.errors import GvsdError

MARK = "gvsd-data.json"
SETTINGS = "gvsd-settings.json"
IDLE_DAYS = 7  # días sin moverse para el Retraso cuando SETTINGS no dice otra cosa
README = "README.md"
README_TEXT = """# gvsd-data

Repo de datos de GVSDealer: los mensajes entre Repos y las altas de cada uno.

Solo lo escribe la CLI `gvsd`. **No lo edites a mano.**
"""
DEFAULT_BRANCH = "main"
FETCH_TIMEOUT = 20.0
PUSH_TIMEOUT = 60.0
ATTEMPTS = 5
BACKOFF = 0.2

# Problemas de lectura.
BAD_JSON = "bad_json"
MISPLACED = "misplaced"
INVALID = "invalid"
UNKNOWN_FILE = "unknown_file"
_CHECKED_KEY = "gvsd.checkedTarget"  # en el clon: el destino de `remote` cuando se comprobó su privacidad

_SYNCED = "gvsd-synced"
_REGULAR = ("100644", "100755")
_EMPTY_REPO_FILES = frozenset({README, ".gitignore"})
_REPO = re.compile(r"[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*")
_ULID = ids.ULID_PATTERN.strip("^$")
_EVENT_PATH = re.compile(rf"messages/{_ULID}/{_ULID}-[a-z]+\.json")
_REPO_PATH = re.compile(r"repos/[A-Za-z0-9][A-Za-z0-9._-]*\.json")
_MEMBER_PATH = re.compile(r"members/[^/\\]+\.json")
_CONSUMES_PATH = re.compile(r"consumes/[A-Za-z0-9][A-Za-z0-9._-]*\.json")
# Nombres de dispositivo de Windows: reservados también con cualquier extensión.
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", re.IGNORECASE)
_MAX_NAME = 255


@dataclass(frozen=True)
class Snapshot:
    events: List[dict]
    repos: Dict[str, dict]  # `owner/nombre` -> documento gvsd.repo/1
    members: Dict[str, dict]  # correo -> documento gvsd.member/1 (vacío en los Repos de datos de antes de la v0.4)
    problems: List[Tuple[str, str]]  # (ruta, motivo)
    synced: Optional[str]
    stale: bool
    head: Optional[str]  # `None`: el remoto no tiene commits
    consumes: Dict[str, dict] = field(default_factory=dict)  # `owner/nombre` -> gvsd.consumes/1 (vacío antes de la v0.6)
    idle_days: int = IDLE_DAYS  # de `gvsd-settings.json`
    idle_default: bool = True  # sin ese archivo, o ilegible


@dataclass(frozen=True)
class Write:
    files: Mapping[str, Any]  # ruta relativa -> documento
    message: str


@dataclass(frozen=True)
class WriteResult:
    commit: Optional[str]
    paths: Tuple[str, ...]  # vacío si el remoto ya tenía exactamente eso: no hay commit nuevo
    attempts: int


@dataclass(frozen=True)
class InitResult:
    created: bool  # se creó la marca
    private: Optional[bool]
    branch: str
    clone: Path


def event_path(message: str, event_id: str, event: str) -> str:
    """`messages/<id del mensaje>/<id del evento>-<event>.json`."""
    path = f"messages/{message}/{event_id}-{event}.json"
    if not _EVENT_PATH.fullmatch(path):
        raise ValueError(f"not an event path: {path!r}")
    return path


def _member_path_or_none(email: str) -> Optional[str]:
    try:
        return team.path(email)
    except ValueError:
        return None


def repo_path(repo: str) -> str:
    """`repos/<owner>__<nombre>.json`, en minúsculas: dos grafías del mismo Repo dan el mismo archivo (Q-28)."""
    repo = repo.lower()
    if not _REPO.fullmatch(repo):
        raise ValueError(f"not a repo (owner/name): {repo!r}")
    owner, name = repo.split("/")
    file_name = f"{owner}__{name}.json"
    if _DEVICE.fullmatch(file_name) or len(file_name) > _MAX_NAME:
        raise ValueError(f"the repo {repo!r} gives a file name that Windows cannot use: {file_name!r}")
    return f"repos/{file_name}"


class DataRepo:
    """Un Repo de datos (`remote`) y su clon dentro de la carpeta de gvsd (`home`)."""

    def __init__(self, remote: str, home: str | os.PathLike, *, query: privacy.Query = privacy.http_get,
                 warn: Optional[Callable[[str], None]] = None, sleep: Callable[[float], None] = time.sleep,
                 lock_timeout: float = lock.TIMEOUT, source: str = "data") -> None:
        if not remote or remote.startswith("-"):
            raise GvsdError("no_data_repo", f"not a usable data repo remote: {remote!r}")
        self.remote = remote
        self.source = source  # el paso de la resolución que dio el remoto (`homes.resolve`)
        self.home = Path(home).absolute()
        self.clone = homes.clone_path(self.home, remote)
        self._lock_file = homes.lock_path(self.home, remote)
        self._query = query
        self._warn = warn
        self._sleep = sleep
        self._lock_timeout = lock_timeout

    @classmethod
    def open(cls, data: Optional[str] = None, *, env: Optional[Mapping[str, str]] = None,
             cwd: str | os.PathLike | None = None, **options: Any) -> "DataRepo":
        """Resuelve la carpeta de gvsd y el remoto. No toca la red: el clon se hace en la primera lectura o escritura."""
        folder = homes.home_dir(env)
        remote, source = homes.resolve(data, env=env, home=folder, cwd=cwd)
        return cls(remote, folder, source=source, **options)

    def reachable(self) -> bool:
        """Si el remoto responde a `git ls-remote`."""
        try:
            git.run("ls-remote", "--", self.remote, timeout=FETCH_TIMEOUT)
        except git.GitError:
            return False
        return True

    def read(self, refresh: bool = True) -> Snapshot:
        """El contenido del Repo de datos; con `refresh`, antes trae el remoto (si no puede, `stale`).

        Sin clon todavía no hay nada local que leer: sin red (o sin `refresh`), error `network`.
        """
        with self._session():
            stale = False
            if not refresh and not self._usable():
                raise GvsdError("network", f"there is no local clone of {self.remote} yet: read it with refresh")
            if not self._ensure_clone():
                self._restore()
                if refresh:
                    try:
                        self._sync()
                    except _FetchFailed:
                        stale = True
            tree = self._tree()
            self._require_mark(tree)
            return self._snapshot(tree, stale)

    def write(self, op: Callable[[Snapshot], Write], attempts: int = ATTEMPTS) -> WriteResult:
        """Aplica `op` sobre el estado del remoto y sube el resultado; si el remoto avanzó, repite con el estado nuevo.

        `op` corre con el candado tomado, que no es reentrante: no puede llamar a `read` ni a `write` de este clon.
        """
        def prepare(tree: Dict[str, str]) -> Write:
            self._require_mark(tree)
            snapshot = self._snapshot(tree, False)
            return self._checked(op(snapshot), tree, snapshot)

        return self._write(prepare, attempts)

    def init(self, attempts: int = ATTEMPTS) -> InitResult:
        """Para `gvsd init`: exige privacidad conocida, clona o sincroniza y, en un repo vacío, crea la marca."""
        private = self._require_private(strict=True)
        created = False

        def prepare(tree: Dict[str, str]) -> Optional[Write]:
            nonlocal created
            created = False
            if MARK in tree:
                self._require_mark(tree)
                return None
            others = sorted(path for path, mode in tree.items()
                            if path not in _EMPTY_REPO_FILES or mode not in _REGULAR)
            if others:
                raise GvsdError("not_a_data_repo", f"{self.remote} has no {MARK} and is not empty "
                                                   f"({', '.join(others[:5])}): gvsd will not use it")
            created = True
            return Write({MARK: {"kind": "gvsd.data/1", "created": ids.now_instant()}, README: README_TEXT},
                         "gvsd init")

        self._write(prepare, attempts, privacy_checked=True)
        with self._session():
            branch = self._branch()
        return InitResult(created, private, branch, self.clone)

    # --- escritura ---

    def _write(self, prepare: Callable[[Dict[str, str]], Optional[Write]], attempts: int, *,
               privacy_checked: bool = False) -> WriteResult:
        if attempts < 1:
            raise ValueError(f"attempts must be at least 1: {attempts}")
        for attempt in range(1, attempts + 1):
            with self._session():
                result = self._attempt(prepare, attempt, privacy_checked)
            if result is not None:
                return result
            if attempt < attempts:
                self._sleep(BACKOFF * 2 ** (attempt - 1) * (1 + random.random() * 0.5))
        raise GvsdError("push_rejected", f"the data repo kept moving: push rejected {attempts} times")

    def _attempt(self, prepare: Callable[[Dict[str, str]], Optional[Write]], attempt: int,
                 privacy_checked: bool) -> Optional[WriteResult]:
        """Un intento entero; `None` si el remoto avanzó y hay que repetirlo."""
        if not self._ensure_clone(privacy_checked=privacy_checked):
            if privacy_checked:
                self._remember_target()  # `init` acaba de comprobar la privacidad con el clon que ya había
            self._restore()
            try:
                self._sync()
            except _FetchFailed as exc:
                raise GvsdError("network", f"cannot fetch the data repo, nothing written: {exc}") from exc
        try:
            base = self._tip()
            write = prepare(self._tree())
            if write is None:
                return WriteResult(base, (), attempt)
            files = _serialize(write)
            paths = tuple(sorted(files))
            self._restore()  # por si `op` dejó algo en el clon
            self._store(files)
            self._git("add", "-f", "--", *paths)
            changed = self._git("diff", "--cached", "--quiet", check=False)
            if changed.returncode == 0:
                return WriteResult(base, (), attempt)
            if changed.returncode != 1:
                raise GvsdError("git", f"git diff --cached failed ({changed.returncode}): {changed.stderr.strip()}")
            self._git("commit", "-q", "-m", write.message,
                      config=git.commit_options(self.clone, homes.hooks_path(self.home)))
            commit = self._git("rev-parse", "HEAD").stdout.strip()
            if not self._push(commit, base):
                self._restore()
                return None
            try:
                self._mark_synced()
            except GvsdError as exc:
                # El commit ya está en el remoto: un fallo aquí no puede decir «no se escribió» (reintentar duplicaría).
                self._notify(f"the write reached the data repo, but {exc.message}")
            return WriteResult(commit, paths, attempt)
        except BaseException:
            self._restore_quietly()
            raise

    def _push(self, commit: str, base: Optional[str]) -> bool:
        """`True` si el remoto tiene el commit; `False` si se rechazó porque el remoto avanzó; si no, `network`."""
        self._check_push_target()
        refused = ""
        try:
            result = self._git("push", "--porcelain", "origin", f"HEAD:refs/heads/{self._branch()}", check=False,
                               timeout=PUSH_TIMEOUT)
            if result.returncode == 0:
                return True
            refused = "\n".join(line for line in result.stdout.splitlines() if line.startswith("!"))
            detail = f"{refused}\n{result.stderr}".strip()
        except git.GitError as exc:
            detail = str(exc)
        if re.search(r"\[rejected\] \((?:fetch first|non-fast-forward|stale info)\)", refused):
            return False
        # Otro fallo: se mira el remoto. Pudo aceptar el commit antes de cortarse, o rechazarlo por otra subida a la vez.
        try:
            self._sync()
        except _FetchFailed:
            pass
        else:
            tip = self._tip()
            if tip and self._git("merge-base", "--is-ancestor", commit, tip, check=False).returncode == 0:
                return True
            if refused and tip != base:
                return False
        raise GvsdError("network", f"cannot push to the data repo and cannot tell whether the push arrived: the remote "
                                   f"state is unknown, read it again before retrying: {detail}")

    def _check_push_target(self) -> None:
        """Cada URL de push de `origin` es el Repo de datos cuya privacidad se comprobó.

        El destino es `self.remote` con los alias `url.<x>.insteadOf` aplicados en el clon, no la URL de fetch de
        `origin`: un `remote.origin.url` global se pone delante de la del clon y movería fetch y push juntos. Mueven
        el push `url.<x>.pushInsteadOf`, `remote.origin.pushurl` y `remote.origin.url` de cualquier configuración de
        git (global, del sistema, un `include`, `GIT_CONFIG_*`): eso se rechaza. Un `insteadOf` añadido después de la
        comprobación y que lleve a otro repositorio (`privacy.same_repo`) se rechaza sin subir ni apuntarlo, sea
        cual sea el host y aunque sea privado: un alias no cambia el Repo de datos, `gvsd init --data` sí. Un clon de
        antes de `gvsd.checkedTarget` apunta su destino sin consultar si es el remoto configurado (una API de GitHub
        sin respuesta clara no lo puede bloquear para siempre); si no, lo comprueba estricto.
        """
        pushes = self._git("remote", "get-url", "--push", "--all", "origin", check=False)
        if pushes.returncode != 0:
            raise GvsdError("git", f"the clone {self.clone} has no origin: nothing pushed")
        resolved = self._resolved_target()
        urls = [url.strip() for url in pushes.stdout.splitlines() if url.strip()]
        if not urls or any(not privacy.same_repo(url, resolved) for url in urls):
            raise GvsdError("privacy_unknown", f"the clone {self.clone} would push the data repo somewhere else than "
                                               f"{self.remote} (a url.*.pushInsteadOf, remote.origin.pushurl or "
                                               f"remote.origin.url in the git config; see git remote get-url --push "
                                               f"--all origin there): nothing pushed")
        checked = self._checked_target()
        if resolved == checked:
            return
        if checked is None:
            if not privacy.same_repo(resolved, self.remote):
                self._require_private(strict=True)
        elif not (privacy.same_repo(resolved, checked) or privacy.same_repo(resolved, self.remote)):
            # Sin URL en el mensaje: puede llevar credenciales.
            raise GvsdError("privacy_unknown", f"the clone {self.clone} would push the data repo to another repository "
                                               f"than the one whose privacy was checked (a url.*.insteadOf in the git "
                                               f"config moved it; see git ls-remote --get-url there): nothing pushed; "
                                               f"undo that redirect, or set the new data repo with gvsd init --data")
        self._remember_target(resolved)

    def _resolved_target(self, clone: Optional[Path] = None) -> str:
        """`self.remote` como lo usará git en el clon, con los `insteadOf` aplicados (no la URL de `origin`)."""
        result = self._git("ls-remote", "--get-url", self.remote, clone=clone, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            raise GvsdError("git", f"git cannot resolve the data repo remote in the clone {clone or self.clone}")
        return result.stdout.strip()

    def _checked_target(self) -> Optional[str]:
        """El destino que tenía el remoto cuando se comprobó su privacidad; `None` en un clon de antes de guardarlo."""
        result = self._git("config", "--local", "--get", _CHECKED_KEY, check=False)
        return result.stdout.rstrip("\n") if result.returncode == 0 else None

    def _remember_target(self, target: Optional[str] = None, clone: Optional[Path] = None) -> None:
        """Apunta en el clon el destino recién comprobado: si un alias lo mueve después, el push lo vuelve a comprobar."""
        self._git("config", "--local", _CHECKED_KEY, target or self._resolved_target(clone), clone=clone)

    def _checked(self, write: Any, tree: Mapping[str, str], snapshot: Snapshot) -> Write:
        """Lo que devolvió `op`, comprobado contra las reglas de escritura; si no, `bad_write`."""
        if not isinstance(write, Write) or not isinstance(write.files, Mapping):
            raise _bad_write("the operation must return a Write")
        if not write.files:
            raise _bad_write("a Write needs at least one file")
        names = _by_folded_name({*tree, *(path for path in write.files if isinstance(path, str))})
        broken = dict(snapshot.problems)
        for path, document in write.files.items():
            if not isinstance(path, str):
                raise _bad_write(f"not a path: {path!r}")
            if _EVENT_PATH.fullmatch(path):
                kind = "gvsd.event/1"
            elif _REPO_PATH.fullmatch(path):
                kind = "gvsd.repo/1"
            elif _MEMBER_PATH.fullmatch(path):
                kind = "gvsd.member/1"
            elif _CONSUMES_PATH.fullmatch(path):
                kind = "gvsd.consumes/1"
            elif path == SETTINGS:
                kind = "gvsd.settings/1"
            else:
                raise _bad_write(f"{path!r} is not a path an operation may write")
            problems = schemas.validate(document)
            if problems or document["kind"] != kind:
                raise _bad_write(f"{path}: not a valid {kind}: {'; '.join(problems) or document['kind']}")
            try:
                if kind == "gvsd.event/1":
                    expected = event_path(document["message"], document["id"], document["event"])
                elif kind == "gvsd.member/1":
                    expected = team.path(document["email"])
                elif kind == "gvsd.consumes/1":
                    expected = consumption.path(document["repo"])
                elif kind == "gvsd.settings/1":
                    expected = SETTINGS
                else:
                    expected = repo_path(document["repo"])
            except ValueError as exc:
                raise _bad_write(f"{path}: {exc}") from exc
            if path != expected:
                raise _bad_write(f"{path} does not match its document, which belongs in {expected}")
            twins = [other for other in names[path.casefold()] if other != path]
            if twins:
                raise _bad_write(f"{path} differs only in case from {twins[0]}: macOS and Windows see one file")
            if path in broken and kind != "gvsd.settings/1":  # sin historial que perder: se rehace entero
                # La lectura no lo entendió: reescribirlo perdería lo que tiene (el historial de un Miembro).
                raise _bad_write(f"{path} is {broken[path]} in the data repo: fix or remove it by hand first")
            if path in tree:
                if kind == "gvsd.event/1":
                    raise _bad_write(f"{path} already exists: an event is never rewritten")
                if tree[path] not in _REGULAR:
                    raise _bad_write(f"{path} is not a regular file in the data repo")
            if kind == "gvsd.repo/1":
                # `a__b/c` y `a/b__c` dan el mismo nombre de archivo.
                for other in snapshot.repos:
                    if other != document["repo"] and repo_path(other) == path:
                        raise _bad_write(f"{path} already belongs to {other}")
            if kind == "gvsd.consumes/1":
                if consumption.duplicated(document):
                    raise _bad_write(f"{path}: a contract is declared twice")
                for other in snapshot.consumes:
                    if other != document["repo"] and consumption.path(other) == path:
                        raise _bad_write(f"{path} already belongs to {other}")
            if kind == "gvsd.member/1":
                # `x@y__at__z` y `x__at__y@z` dan el mismo nombre de archivo.
                for other in snapshot.members:
                    if other != document["email"] and _member_path_or_none(other) == path:
                        raise _bad_write(f"{path} already belongs to {other}")
        return write

    def _store(self, files: Mapping[str, bytes]) -> None:
        targets = []
        for path, content in files.items():
            target = self.clone
            parts = path.split("/")
            for position, part in enumerate(parts, 1):
                target = target / part
                expected = stat.S_ISREG if position == len(parts) else stat.S_ISDIR
                try:
                    mode = os.lstat(target).st_mode
                except FileNotFoundError:
                    continue
                except OSError as exc:
                    raise _bad_write(f"cannot write {path}: {exc}") from exc
                if not expected(mode):
                    raise _bad_write(f"cannot write {path}: {part} is in the way in the data repo")
            targets.append((target, content))
        try:
            for target, content in targets:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
        except OSError as exc:
            raise _bad_write(f"cannot write in the clone: {exc}") from exc

    # --- lectura ---

    def _tree(self) -> Dict[str, str]:
        """Los archivos del clon según el índice: ruta -> modo de git."""
        entries = {}
        for entry in self._git("ls-files", "-s", "-z").stdout.split("\0"):
            if entry:
                info, path = entry.split("\t", 1)
                entries[path] = info.split(" ", 1)[0]
        return entries

    def _require_mark(self, tree: Mapping[str, str]) -> None:
        if tree.get(MARK) not in _REGULAR:
            raise GvsdError("not_a_data_repo", f"{self.remote} has no {MARK}: it is not a data repo (see gvsd init)")
        document, problem = self._load(MARK)
        problems = [problem] if problem else schemas.validate(document)
        if problems or document["kind"] != "gvsd.data/1":
            raise GvsdError("not_a_data_repo", f"{self.remote}: {MARK} is not a gvsd.data/1 mark this gvsd "
                                               f"understands {problems}")

    def _load(self, path: str) -> Tuple[Any, Optional[str]]:
        try:
            return json.loads(self.clone.joinpath(*path.split("/")).read_bytes().decode("utf-8-sig")), None
        except (OSError, ValueError, RecursionError):
            return None, BAD_JSON

    def _snapshot(self, tree: Mapping[str, str], stale: bool) -> Snapshot:
        events: List[dict] = []
        repos: Dict[str, dict] = {}
        people: Dict[str, dict] = {}
        declared: Dict[str, dict] = {}
        problems: List[Tuple[str, str]] = []
        names = _by_folded_name(tree)
        idle_days: Optional[int] = None
        for path in sorted(tree):
            if path == MARK or path in _EMPTY_REPO_FILES:
                continue
            if path == SETTINGS and tree[path] in _REGULAR:
                document, problem = self._load(path)
                if len(names[path.casefold()]) > 1:
                    problem = MISPLACED
                elif problem is None and (schemas.validate(document) or document["kind"] != "gvsd.settings/1"):
                    problem = INVALID
                if problem:
                    problems.append((path, problem))
                else:
                    idle_days = int(document["idle_days"])  # para el esquema, 3.0 es un entero
                continue
            parts = path.split("/")
            is_repo = len(parts) == 2 and parts[0] == "repos"
            is_event = len(parts) == 3 and parts[0] == "messages"
            is_member = len(parts) == 2 and parts[0] == "members"
            is_consumes = len(parts) == 2 and parts[0] == consumption.FOLDER
            # U+FFFD: un nombre que no es UTF-8.
            if not (is_repo or is_event or is_member or is_consumes) or not path.endswith(".json") or tree[path] not in _REGULAR \
                    or "�" in path:
                problems.append((path, UNKNOWN_FILE))
                continue
            # En macOS y Windows dos nombres que solo cambian en mayúsculas son un archivo: no se lee ninguno.
            if len(names[path.casefold()]) > 1:
                problems.append((path, MISPLACED))
                continue
            document, problem = self._load(path)
            if problem is None and is_event:
                if _belongs(document, parts[1], parts[2]):
                    events.append(document)
                else:
                    problem = MISPLACED
            elif problem is None and is_member:
                # El esquema da la forma de `at`; una fecha que no existe (mes 13) tampoco vale: `ops._after` la lee.
                if schemas.validate(document) or document["kind"] != "gvsd.member/1" \
                        or any(core.parse_instant(entry["at"]) is None for entry in document["history"]):
                    problem = INVALID
                elif path == team.path(document["email"]):
                    people[document["email"]] = document
                else:
                    problem = MISPLACED
            elif problem is None and is_consumes:
                # Un `consumes/` que no se entiende solo se informa: no cierra permisos ni esconde lo demás.
                if schemas.validate(document) or document["kind"] != "gvsd.consumes/1" \
                        or consumption.duplicated(document) \
                        or any(core.parse_instant(entry["added"]) is None for entry in document["contracts"]):
                    problem = INVALID
                elif path == _consumes_path_or_none(document["repo"]):
                    declared[document["repo"]] = document
                else:
                    problem = MISPLACED
            elif problem is None:
                if schemas.validate(document) or document["kind"] != "gvsd.repo/1":
                    problem = INVALID
                elif path == _repo_path_or_none(document["repo"]):
                    repos[document["repo"]] = document
                else:
                    problem = MISPLACED
            if problem:
                problems.append((path, problem))
        return Snapshot(events, repos, people, problems, self._synced(), stale, self._tip(), declared,
                        IDLE_DAYS if idle_days is None else idle_days, idle_days is None)

    # --- el clon ---

    @contextmanager
    def _session(self) -> Iterator[None]:
        with lock.file_lock(self._lock_file, self._lock_timeout):
            yield

    def _git(self, *args: str, clone: Optional[Path] = None, config: Optional[List[str]] = None,
             check: bool = True, timeout: Optional[float] = None) -> git.GitResult:
        """git sobre el clon, nombrando su `.git`: nunca descubre un repositorio de una carpeta superior."""
        clone = clone or self.clone
        if config is None:
            config = [f"core.hooksPath={homes.hooks_path(self.home)}", "push.gpgsign=false", *git.NO_MAINTENANCE]
        return git.run(f"--git-dir={clone / '.git'}", f"--work-tree={clone}", *args, cwd=clone, config=config,
                       check=check, timeout=timeout)

    def _notify(self, message: str) -> None:
        """Un aviso: al `warn` del DataRepo o, sin él, a stderr como los de `privacy`."""
        if self._warn is not None:
            self._warn(message)
        else:
            print(f"gvsd: warning: {message}", file=sys.stderr)

    def _require_private(self, *, strict: bool) -> Optional[bool]:
        options = {} if self._warn is None else {"warn": self._warn}
        return privacy.require_private(self.remote, strict=strict, query=self._query, **options)

    def _usable(self) -> bool:
        """Si hay un clon de este remoto al que se le pueda pedir algo."""
        folder = self.clone / ".git"
        if self.clone.is_symlink() or folder.is_symlink() or not folder.is_dir():
            return False
        self._clear_locks(self.clone)
        result = self._git("config", "--local", "--get", "remote.origin.url", check=False)
        return result.returncode == 0 and result.stdout.rstrip("\n") == self.remote \
            and self._git("symbolic-ref", "-q", "HEAD", check=False).returncode == 0

    def _ensure_clone(self, *, privacy_checked: bool = False) -> bool:
        """Deja un clon utilizable. `True` si lo acaba de hacer (ya está sincronizado).

        Se monta aparte y se renombra al final: una interrupción no deja un clon a medias con el nombre bueno.
        """
        if self._usable():
            return False
        if not privacy_checked:
            self._require_private(strict=False)
        partial = self.clone.with_name(self.clone.name + ".partial")
        try:
            _remove(self.clone)
            _remove(partial)
            partial.mkdir(parents=True)
            try:
                git.run("init", "-q", cwd=partial)
                for key, value in (("remote.origin.url", self.remote),
                                   ("remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"),
                                   ("core.autocrlf", "false"), ("core.eol", "lf"),
                                   # Un enlace simbólico del Repo de datos sale como archivo normal: no se sigue.
                                   ("core.symlinks", "false")):
                    self._git("config", key, value, clone=partial)
                self._remember_target(clone=partial)
                try:
                    self._sync(partial)
                except _FetchFailed as exc:
                    raise GvsdError("network", f"cannot clone the data repo {self.remote}: {exc}") from exc
                partial.rename(self.clone)
            except BaseException:
                _remove(partial)
                raise
        except OSError as exc:
            raise GvsdError("git", f"cannot make the clone {self.clone}: {exc}") from exc
        return True

    def _sync(self, clone: Optional[Path] = None) -> None:
        """Trae la rama por defecto del remoto y deja el clon igual. `_FetchFailed` si el remoto no responde."""
        clone = clone or self.clone
        try:
            listing = self._git("ls-remote", "--symref", "origin", clone=clone, timeout=FETCH_TIMEOUT).stdout
            branch, exists = _default_branch(listing)
            if exists:
                self._git("fetch", "-q", "--no-tags", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}",
                          clone=clone, timeout=FETCH_TIMEOUT)
        except git.GitError as exc:
            raise _FetchFailed(str(exc)) from exc
        if not exists:
            self._git("update-ref", "-d", f"refs/remotes/origin/{branch}", clone=clone)
        self._git("symbolic-ref", "HEAD", f"refs/heads/{branch}", clone=clone)
        self._restore(clone)
        self._mark_synced(clone)

    def _restore(self, clone: Optional[Path] = None) -> None:
        """Sin red: la rama local, el índice y la carpeta, iguales a lo último que se sabe del remoto."""
        clone = clone or self.clone
        self._clear_locks(clone)
        if self._tip(clone):
            self._git("reset", "-q", "--hard", f"refs/remotes/origin/{self._branch(clone)}", clone=clone)
        else:
            self._git("update-ref", "-d", f"refs/heads/{self._branch(clone)}", clone=clone)
            self._git("read-tree", "--empty", clone=clone)
        self._git("clean", "-q", "-f", "-f", "-d", "-x", clone=clone)

    def _restore_quietly(self) -> None:
        """Al salir con un error, sin taparlo; la siguiente sesión vuelve a restaurar antes de leer."""
        try:
            self._restore()
        except (GvsdError, OSError):
            pass

    @staticmethod
    def _clear_locks(clone: Path) -> None:
        """Los `*.lock` de un git que murió: con el candado del clon tomado, ningún otro git de gvsd los usa."""
        folder = clone / ".git"
        try:
            for found in [*folder.glob("*.lock"), *folder.glob("refs/**/*.lock")]:
                found.unlink(missing_ok=True)  # otro proceso pudo borrarlo entre el glob y aquí
        except OSError as exc:
            raise GvsdError("git", f"cannot remove a stale lock in {folder}: {exc}") from exc

    def _branch(self, clone: Optional[Path] = None) -> str:
        reference = self._git("symbolic-ref", "HEAD", clone=clone).stdout.rstrip("\n")
        return reference[len("refs/heads/"):]

    def _tip(self, clone: Optional[Path] = None) -> Optional[str]:
        """El commit conocido de la rama remota; `None` si el remoto está vacío."""
        result = self._git("rev-parse", "-q", "--verify", f"refs/remotes/origin/{self._branch(clone)}^{{commit}}",
                           clone=clone, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    def _mark_synced(self, clone: Optional[Path] = None) -> None:
        target = (clone or self.clone) / ".git" / _SYNCED
        try:
            target.write_text(ids.now_instant() + "\n", encoding="ascii")
        except OSError as exc:
            raise GvsdError("git", f"cannot write {target}: {exc}") from exc

    def _synced(self) -> Optional[str]:
        try:
            return (self.clone / ".git" / _SYNCED).read_text(encoding="ascii").strip() or None
        except (OSError, ValueError):
            return None


class _FetchFailed(Exception):
    """El remoto no respondió a `ls-remote` o `fetch`."""


def _default_branch(listing: str) -> Tuple[str, bool]:
    """De `ls-remote --symref`: la rama por defecto y si existe. Un remoto sin ramas, `main`."""
    heads = []
    target = None
    for line in listing.splitlines():
        value, _, name = line.partition("\t")
        if name == "HEAD" and value.startswith("ref: refs/heads/"):
            target = value[len("ref: refs/heads/"):]
        elif name.startswith("refs/heads/"):
            heads.append(name[len("refs/heads/"):])
    if not heads:
        return DEFAULT_BRANCH, False
    # Sin un HEAD válido (apunta a una rama que no existe): `main`, o la única que haya.
    for candidate in (target, DEFAULT_BRANCH, heads[0] if len(heads) == 1 else None):
        if candidate in heads:
            return candidate, True
    raise GvsdError("git", f"the data repo has no default branch: set its HEAD to one of {', '.join(sorted(heads))}")


def _belongs(document: Any, folder: str, name: str) -> bool:
    """Si el evento casa con su sitio: `message` es la carpeta, e `id` y `event` dan el nombre."""
    if not isinstance(document, dict):
        return False
    message, event_id, event = (document.get(key) for key in ("message", "id", "event"))
    return all(isinstance(value, str) for value in (message, event_id, event)) \
        and message == folder and name == f"{event_id}-{event}.json"


def _repo_path_or_none(repo: str) -> Optional[str]:
    try:
        return repo_path(repo)
    except ValueError:
        return None


def _consumes_path_or_none(repo: str) -> Optional[str]:
    try:
        return consumption.path(repo)
    except ValueError:
        return None


def _by_folded_name(paths: Iterable[str]) -> Dict[str, List[str]]:
    """Las rutas agrupadas por cómo las ve un sistema de archivos que no distingue mayúsculas."""
    names: Dict[str, List[str]] = {}
    for path in sorted(paths):
        names.setdefault(path.casefold(), []).append(path)
    return names


def _serialize(write: Write) -> Dict[str, bytes]:
    """Los bytes de cada archivo; todo se convierte antes de tocar el clon."""
    message = write.message
    if not isinstance(message, str) or not message.strip() or "\0" in message:
        raise _bad_write("a Write needs a commit message")
    try:
        message.encode("utf-8")
    except UnicodeError as exc:
        raise _bad_write(f"the commit message cannot be written as UTF-8: {exc}") from exc
    files = {}
    for path, document in write.files.items():
        try:
            text = document if path == README else \
                json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
            files[path] = text.encode("utf-8")
        except (TypeError, ValueError, RecursionError) as exc:
            raise _bad_write(f"{path}: cannot be written as UTF-8 JSON: {exc}") from exc
    return files


def _bad_write(message: str) -> GvsdError:
    return GvsdError("bad_write", message)


def _remove(path: Path) -> None:
    """Borra lo que haya en `path` (un clon que no sirve), sin seguir enlaces."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        for folder, _, files in os.walk(path):
            for name in files:
                # En Windows git deja los objetos de solo lectura, y así no se pueden borrar.
                item = os.path.join(folder, name)
                if not os.path.islink(item):
                    os.chmod(item, stat.S_IREAD | stat.S_IWRITE)
        shutil.rmtree(path)
