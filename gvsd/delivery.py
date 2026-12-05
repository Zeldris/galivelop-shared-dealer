"""Comprobar una Entrega en el repo de la carpeta actual (`docs/design/h3-cli.md`, «Entrega»).

La carpeta tiene que ser un checkout del Destino (el que da la Entrega). Un commit o un archivo que no está en el
remoto, `not_pushed` (la regla P2 del DDD); `--version` no se comprueba. El núcleo valida la transición antes: esto
solo corre cuando `deliver` valdría (`ops.transition` llama a `confirm`).
"""

from __future__ import annotations

import os
import re
from typing import Callable, Dict, Optional

from gvsd import context, core, git, home as homes
from gvsd.datarepo import Snapshot
from gvsd.errors import GvsdError

REMOTE_TIMEOUT = 60.0  # `git fetch` y `git remote set-head`
_SHA = re.compile(r"[0-9A-Fa-f]{4,64}")
_VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")


def parse(commit: Optional[str], version: Optional[str], file: Optional[str]) -> Dict[str, str]:
    """La Entrega pedida, con lo que se puede comprobar sin git; `usage` si no se da exactamente una o está mal."""
    given = {key: value for key, value in (("commit", commit), ("version", version), ("file", file))
             if value is not None}
    if len(given) != 1:
        raise GvsdError("usage", "give exactly one of --commit, --version and --file")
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
            raise GvsdError("network", f"{exc.message}: cannot check the delivery against the remote") from exc
        raise


class Checker:
    """`ops.Confirm` de una Entrega: comprueba una vez (un reintento de la escritura no repite git ni el aviso)."""

    def __init__(self, delivery: Dict[str, str], cwd: str | os.PathLike, warn: Callable[[str], None]) -> None:
        self.delivery, self.cwd, self.warn = delivery, cwd, warn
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
            raise GvsdError("not_in_repo", f"the delivery is checked in a checkout of {repo}, and this folder is a "
                                           f"checkout of {here}: run it from {repo}")
        return {"commit": self._commit()} if "commit" in self.delivery else {"file": self._file()}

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
