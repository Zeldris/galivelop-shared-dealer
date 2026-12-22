"""Ejecutar `git` con un entorno fijo y tiempo límite; las opciones de commit del clon."""

from __future__ import annotations

import contextlib
import hashlib
import os
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Mapping, Sequence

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
SLICE = 0.2  # la espera del hilo principal se corta en trozos para que un Ctrl-C la interrumpa también en Windows
_local = threading.local()  # `.cancel`: el aviso de `cancel_with`, solo en los hilos que lo pidieron
# Sin mantenimiento automático: seguiría en segundo plano con el candado del clon ya suelto.
NO_MAINTENANCE = ("gc.auto=0", "maintenance.auto=false")


@dataclass(frozen=True)
class GitResult:
    returncode: int
    stdout: str | bytes  # bytes solo con `run(..., text=False)`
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
    """El entorno de todo git de gvsd: sin redirecciones heredadas, sin pedir credenciales, con mensajes en C y sin
    los `refs/replace/*` locales (lo que se lee es el objeto, no su sustituto)."""
    env = dict(os.environ if base is None else base)
    for name in _LOCATION_VARIABLES:
        env.pop(name, None)
    env.update(GIT_TERMINAL_PROMPT="0", LC_ALL="C", LANGUAGE="C", GIT_NO_REPLACE_OBJECTS="1")
    return env


def cancel_with(cancel: threading.Event) -> None:
    """Desde aquí, activar `cancel` mata el git que `run` tenga en marcha en este hilo, y ya no lanza otro.

    Un Ctrl-C solo llega al hilo principal: es como este para los git de los demás, que `run` espera en trozos de
    `SLICE`. Cada hilo mata el suyo, igual que al vencer el tiempo límite. No vale para `blob_digests`.
    """
    _local.cancel = cancel


def _communicate(process: subprocess.Popen, timeout: float | None) -> tuple[str | bytes, str | bytes]:
    """`process.communicate`, atento al aviso de `cancel_with` si este hilo tiene uno."""
    cancel = getattr(_local, "cancel", None)
    if cancel is None:
        return process.communicate(timeout=timeout)
    deadline = float("inf") if timeout is None else time.monotonic() + timeout
    while True:
        if cancel.is_set():  # también antes de la primera espera: pudo activarse mientras se lanzaba
            raise GitError("git: cancelled")
        try:
            return process.communicate(timeout=max(0.0, min(SLICE, deadline - time.monotonic())))
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                raise


def run(*args: str, cwd: str | os.PathLike | None = None, timeout: float | None = None,
        config: Sequence[str] = (), check: bool = True, text: bool = True,
        git_dir: str | os.PathLike | None = None, without: Sequence[str] = ()) -> GitResult:
    """`git -c <config>... <args>`. Con `check`, una salida distinta de 0 lanza `GitError`.

    `git_dir` nombra el repositorio con `--git-dir` en vez de buscarlo desde `cwd`: un repo `--bare` lo necesita donde
    la persona tiene `safe.bareRepository=explicit`.

    `without` son variables que, solo en esta llamada, git no hereda.

    Con `text=False`, `stdout` son los bytes tal cual (nombres que no son UTF-8); `stderr` sigue siendo texto.
    Pasado `timeout` (segundos) mata el grupo de procesos entero y lanza `GitError`, con o sin `check`.
    """
    command = [GIT, *_git_dir_options(git_dir)]
    for option in config:
        command += ["-c", option]
    command += args
    env = environment()
    for name in without:
        env.pop(name, None)
    label = "git " + " ".join(args[:2])
    if cwd is not None and not os.path.isdir(cwd):
        raise GitError(f"{label}: no such directory: {os.fspath(cwd)}")
    cancel = getattr(_local, "cancel", None)
    if cancel is not None and cancel.is_set():
        raise GitError(f"{label}: cancelled")
    try:
        process = subprocess.Popen(
            command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, **_text_options(text), **_group_options(sys.platform))
    except OSError as exc:
        raise GitError(f"cannot run git: {exc}") from exc
    try:
        stdout, stderr = _communicate(process, timeout)
        stderr = _as_text(stderr)
    except subprocess.TimeoutExpired as exc:
        # `_stop` devuelve `str` si un hijo escapado retuvo las tuberías y bytes si pudo leerlas.
        stdout, stderr = (_as_text(part) for part in _stop(process))
        raise GitError(f"{label}: timed out after {timeout} s", stdout=stdout, stderr=stderr,
                       timed_out=True) from exc
    except BaseException:
        # El hijo está en su propio grupo: un Ctrl-C no le llega, hay que matarlo aquí (también si se canceló).
        _stop(process)
        raise
    if check and process.returncode != 0:
        raise GitError(f"{label} failed ({process.returncode}): {stderr.strip()}", returncode=process.returncode,
                       stdout=stdout, stderr=stderr)
    return GitResult(process.returncode, stdout, stderr)


@dataclass(frozen=True)
class BlobDigest:
    """Lo que `blob_digests` lee de un objeto: bytes, `sha256` de esos bytes y el principio del contenido."""
    size: int
    sha256: str
    head: bytes


_CHUNK = 1 << 16
_HEAD = 1024
_ERROR_LIMIT = 1 << 16


def blob_digests(oids: Sequence[str], *, cwd: str | os.PathLike, timeout: float = 600.0,
                 into: str | os.PathLike | None = None,
                 git_dir: str | os.PathLike | None = None) -> Dict[str, BlobDigest]:
    """Tamaño y `sha256` de los bytes de cada blob (sin filtros: ni autocrlf ni smudge ni textconv), con un solo
    `git cat-file --batch` y leyendo por trozos. Mismo entorno, `git_dir`, grupo de procesos y `GitError` que `run`.

    Vuelve como mucho `timeout` más unos segundos después de empezar, aunque un nieto de git retenga una tubería.
    Si se leyeron todos los blobs y solo `stderr` sigue retenido, devuelve el resultado.

    Con `into` (una carpeta vacía de quien llama), los bytes de cada blob quedan además en `<into>/<oid>`, escritos según
    se leen; si falla, lo que haya a medias lo borra quien llama, con su carpeta."""
    unique = list(dict.fromkeys(oids))
    if not unique:
        return {}
    if cwd is not None and not os.path.isdir(cwd):
        raise GitError(f"git cat-file: no such directory: {os.fspath(cwd)}")
    try:
        process = subprocess.Popen(
            [GIT, *_git_dir_options(git_dir), "cat-file", "--batch"], cwd=cwd, env=environment(),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            **_group_options(sys.platform))
    except OSError as exc:
        raise GitError(f"cannot run git: {exc}") from exc
    errors: list[bytes] = []
    result: Dict[str, BlobDigest] = {}
    outcome: Dict[str, object] = {"failure": "", "error": None}
    finished = threading.Event()

    def feed() -> None:
        try:
            process.stdin.write(("\n".join(unique) + "\n").encode("ascii"))
            process.stdin.close()
        except (OSError, ValueError):
            pass  # git murió o lo mataron: lo cuenta quien lee

    def drain() -> None:
        kept = 0
        try:
            for chunk in iter(lambda: process.stderr.read(_CHUNK), b""):
                if kept < _ERROR_LIMIT:
                    errors.append(chunk)
                    kept += len(chunk)
        except (OSError, ValueError):
            pass
        finally:
            _close(process.stderr)  # lo cierra su hilo: nadie más puede, mientras siga dentro de `read`

    def read() -> None:
        try:
            outcome["failure"] = _read_blobs(process.stdout, unique, result, into)
        except BaseException as exc:  # llega a quien llama como `GitError`, no se pierde en el hilo
            outcome["error"] = exc
        finally:
            _close(process.stdout)
            finished.set()

    # Todo lo que bloquea (leer la salida de git) va en hilos daemon: ni un nieto que escape del grupo reteniendo
    # una tubería puede dejar al hilo principal esperando más allá del plazo.
    threads = [threading.Thread(target=target, daemon=True) for target in (feed, drain, read)]
    deadline = time.monotonic() + timeout
    timed_out = False
    try:
        for thread in threads:
            thread.start()
        while not finished.wait(max(0.0, min(SLICE, deadline - time.monotonic()))):
            if time.monotonic() >= deadline:
                timed_out = True
                break
    except BaseException:
        # El hijo está en su propio grupo: un Ctrl-C no le llega, hay que matarlo aquí.
        _kill_group(process, sys.platform)
        try:
            process.wait(timeout=_REAP_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        if into is not None and threads[2].ident is not None:
            threads[2].join(timeout=_REAP_SECONDS)  # que suelte su archivo: quien llama va a borrar la carpeta
        raise
    failure, error = str(outcome["failure"]), outcome["error"]
    if timed_out or failure or error is not None or len(result) != len(unique):
        _kill_group(process, sys.platform)
    reap_end = time.monotonic() + _REAP_SECONDS
    try:
        process.wait(timeout=_REAP_SECONDS)
    except subprocess.TimeoutExpired:
        _kill_group(process, sys.platform)
    for thread in threads:
        thread.join(timeout=max(0.0, reap_end - time.monotonic()))
    # Una tubería con su hilo vivo no se cierra: el cierre esperaría el cerrojo que el hilo tiene dentro de `read`.
    for pipe, thread in ((process.stdin, threads[0]), (process.stderr, threads[1]), (process.stdout, threads[2])):
        if not thread.is_alive():
            _close(pipe)
    stderr = b"".join(list(errors)).decode("utf-8", "replace")
    if timed_out:
        raise GitError(f"git cat-file: timed out after {timeout} s", stderr=stderr, timed_out=True)
    if error is not None:
        raise GitError(f"git cat-file failed: cannot read the blobs: {error}", stderr=stderr) from error
    if failure:
        raise GitError(f"git cat-file failed: {failure}{': ' + stderr.strip() if stderr.strip() else ''}",
                       returncode=process.returncode, stderr=stderr)
    return result


def _read_blobs(stream, oids: Sequence[str], result: Dict[str, BlobDigest],
                into: str | os.PathLike | None = None) -> str:
    """Lee de `stream` (sin búfer) la respuesta de `cat-file --batch` a `oids`; devuelve el fallo o `""`."""
    buffer = b""

    def more() -> bool:
        nonlocal buffer
        chunk = stream.read(_CHUNK)
        buffer += chunk
        return bool(chunk)

    for oid in oids:
        while b"\n" not in buffer:
            if not more():
                break
        line, _, buffer = buffer.partition(b"\n")
        header = line.split()
        if len(header) != 3 or header[1] != b"blob":
            return f"cannot read the blob {oid}: {b' '.join(header).decode('utf-8', 'replace') or 'no answer'}"
        remaining, digest, head = int(header[2]), hashlib.sha256(), b""
        size = remaining
        with contextlib.nullcontext() if into is None else open(os.path.join(into, oid), "xb") as copy:
            while remaining:
                if not buffer and not more():
                    return f"the blob {oid} ended early"
                part, buffer = buffer[:remaining], buffer[remaining:]
                if len(head) < _HEAD:
                    head = (head + part)[:_HEAD]
                digest.update(part)
                if copy is not None:
                    copy.write(part)
                remaining -= len(part)
        if not buffer and not more() or buffer[:1] != b"\n":
            return f"the blob {oid} ended early"
        buffer = buffer[1:]
        result[oid] = BlobDigest(size, digest.hexdigest(), head)
    return ""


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


def _close(pipe) -> None:
    try:
        pipe.close()
    except (OSError, ValueError):
        pass


def _as_text(value: str | bytes) -> str:
    return value if isinstance(value, str) else value.decode("utf-8", "replace")


def _git_dir_options(git_dir: str | os.PathLike | None) -> list[str]:
    return [] if git_dir is None else [f"--git-dir={os.fspath(git_dir)}"]


def _text_options(text: bool) -> dict:
    return {"text": True, "encoding": "utf-8", "errors": "replace"} if text else {}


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


def _stop(process: subprocess.Popen) -> tuple[str | bytes, str | bytes]:
    """Mata el grupo y recoge lo que hubiera escrito, sin quedarse esperando a un hijo que se haya escapado."""
    _kill_group(process, sys.platform)
    try:
        return process.communicate(timeout=_REAP_SECONDS)
    except subprocess.TimeoutExpired:
        for pipe in (process.stdout, process.stderr):
            pipe.close()
        return "", ""
