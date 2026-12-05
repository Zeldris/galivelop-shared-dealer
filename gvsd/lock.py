"""Candado exclusivo de archivo, con espera: `fcntl.flock` en POSIX y `msvcrt.locking` en Windows."""

from __future__ import annotations

import errno
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from gvsd.errors import GvsdError

TIMEOUT = 30.0
_BUSY = {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK}


class PosixBackend:
    def __init__(self, module: Any = None) -> None:
        if module is None:
            import fcntl as module
        self.fcntl = module

    def acquire(self, fd: int) -> None:
        self.fcntl.flock(fd, self.fcntl.LOCK_EX | self.fcntl.LOCK_NB)

    def release(self, fd: int) -> None:
        self.fcntl.flock(fd, self.fcntl.LOCK_UN)


class WindowsBackend:
    """`msvcrt.locking` bloquea desde la posición del archivo: siempre el primer byte."""

    def __init__(self, module: Any = None) -> None:
        if module is None:
            import msvcrt as module
        self.msvcrt = module

    def acquire(self, fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        self.msvcrt.locking(fd, self.msvcrt.LK_NBLCK, 1)

    def release(self, fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        self.msvcrt.locking(fd, self.msvcrt.LK_UNLCK, 1)


def default_backend(platform: str = sys.platform) -> PosixBackend | WindowsBackend:
    return WindowsBackend() if platform == "win32" else PosixBackend()


@contextmanager
def file_lock(path: str | os.PathLike, timeout: float = TIMEOUT, *, interval: float = 0.05, backend: Any = None,
              clock: Callable[[], float] = time.monotonic,
              sleep: Callable[[float], None] = time.sleep) -> Iterator[None]:
    """Toma el candado de `path` (lo crea, y su carpeta) esperando hasta `timeout` s; si no, `GvsdError('locked')`.

    No es reentrante. El archivo no se borra al soltarlo: borrarlo permitiría dos candados distintos.
    """
    backend = backend or default_backend()
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        raise GvsdError("locked", f"cannot open the lock file {path}: {exc}") from exc
    try:
        deadline = clock() + timeout
        while True:
            try:
                backend.acquire(fd)
                break
            except OSError as exc:
                if exc.errno not in _BUSY:
                    raise GvsdError("locked", f"cannot lock {path}: {exc}") from exc
                remaining = deadline - clock()
                if remaining <= 0:
                    raise GvsdError("locked", f"another gvsd holds {path} (waited {timeout} s)") from exc
                sleep(min(interval, remaining))
        try:
            yield
        finally:
            backend.release(fd)
    finally:
        os.close(fd)
