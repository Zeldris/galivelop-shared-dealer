"""Ejecutar `git` con un entorno fijo y tiempo límite; las opciones de commit del clon."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from gvsd.errors import GvsdError

GIT = "git"
FALLBACK_NAME = "gvsd"
FALLBACK_EMAIL = "gvsd@invalid"
# Las que llevan a git a otro repositorio, índice u objetos (los ganchos de git las exportan). La configuración
# heredada (GIT_CONFIG_*, GIT_SSH_COMMAND...) se respeta: de ella dependen credenciales y proxies.
_LOCATION_VARIABLES = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX", "GIT_IMPLICIT_WORK_TREE",
    "GIT_GRAFT_FILE", "GIT_SHALLOW_FILE", "GIT_REPLACE_REF_BASE", "GIT_QUARANTINE_PATH",
)
_REAP_SECONDS = 5
# Sin mantenimiento automático: seguiría en segundo plano con el candado del clon ya suelto.
NO_MAINTENANCE = ("gc.auto=0", "maintenance.auto=false")


@dataclass(frozen=True)
class GitResult:
    returncode: int
    stdout: str
    stderr: str


class GitError(GvsdError):
    """git falló. `returncode` es `None` si no llegó a terminar (sin binario o sin carpeta, o tiempo agotado)."""

    def __init__(self, message: str, *, returncode: int | None = None, stdout: str = "", stderr: str = "",
                 timed_out: bool = False) -> None:
        super().__init__("git", message)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.timed_out = timed_out


def environment(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """El entorno de todo git de gvsd: sin redirecciones heredadas, sin pedir credenciales y con mensajes en C."""
    env = dict(os.environ if base is None else base)
    for name in _LOCATION_VARIABLES:
        env.pop(name, None)
    env.update(GIT_TERMINAL_PROMPT="0", LC_ALL="C", LANGUAGE="C")
    return env


def run(*args: str, cwd: str | os.PathLike | None = None, timeout: float | None = None,
        config: Sequence[str] = (), check: bool = True) -> GitResult:
    """`git -c <config>... <args>`. Con `check`, una salida distinta de 0 lanza `GitError`.

    Pasado `timeout` (segundos) mata el grupo de procesos entero y lanza `GitError`, con o sin `check`.
    """
    command = [GIT]
    for option in config:
        command += ["-c", option]
    command += args
    label = "git " + " ".join(args[:2])
    if cwd is not None and not os.path.isdir(cwd):
        raise GitError(f"{label}: no such directory: {os.fspath(cwd)}")
    try:
        process = subprocess.Popen(
            command, cwd=cwd, env=environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **_group_options(sys.platform))
    except OSError as exc:
        raise GitError(f"cannot run git: {exc}") from exc
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        stdout, stderr = _stop(process)
        raise GitError(f"{label}: timed out after {timeout} s", stdout=stdout, stderr=stderr,
                       timed_out=True) from exc
    except BaseException:
        # El hijo está en su propio grupo: un Ctrl-C no le llega, hay que matarlo aquí.
        _stop(process)
        raise
    if check and process.returncode != 0:
        raise GitError(f"{label} failed ({process.returncode}): {stderr.strip()}", returncode=process.returncode,
                       stdout=stdout, stderr=stderr)
    return GitResult(process.returncode, stdout, stderr)


def commit_options(cwd: str | os.PathLike, hooks_dir: str | os.PathLike) -> list[str]:
    """Las opciones (`config` de `run`) para hacer commit en un clon: sin firma, sin ganchos y con identidad.

    `hooks_dir` se crea y tiene que estar vacía. Lo que falte de `user.name` y `user.email` se completa con
    `gvsd <gvsd@invalid>`; las variables `GIT_AUTHOR_*` y `GIT_COMMITTER_*` siguen mandando.
    """
    folder = Path(hooks_dir).absolute()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        occupied = any(folder.iterdir())
    except OSError as exc:
        raise GvsdError("git", f"cannot prepare the empty hooks folder {folder}: {exc}") from exc
    if occupied:
        raise GvsdError("git", f"the hooks folder must be empty: {folder}")
    options = ["commit.gpgsign=false", f"core.hooksPath={folder}", *NO_MAINTENANCE]
    for key, fallback in (("user.name", FALLBACK_NAME), ("user.email", FALLBACK_EMAIL)):
        result = run("config", "--get", key, cwd=cwd, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            options.append(f"{key}={fallback}")
    return options


def _group_options(platform: str) -> dict:
    if platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)}
    return {"start_new_session": True}


def _kill_group(process: subprocess.Popen, platform: str) -> None:
    try:
        if platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except OSError:
        process.kill()


def _stop(process: subprocess.Popen) -> tuple[str, str]:
    """Mata el grupo y recoge lo que hubiera escrito, sin quedarse esperando a un hijo que se haya escapado."""
    _kill_group(process, sys.platform)
    try:
        return process.communicate(timeout=_REAP_SECONDS)
    except subprocess.TimeoutExpired:
        for pipe in (process.stdout, process.stderr):
            pipe.close()
        return "", ""
