"""Versiones publicadas por las etiquetas del remoto de los Repos esperados (`docs/design/h3-cli.md`, Q-35).

Solo se leen los Repos con una Espera de versión pendiente (en una Petición no final) y que los Anuncios aún no
cumplen: una Espera es rara y cada consulta cuesta red. La consulta (`Tags`) es inyectable; la de verdad es
`git ls-remote --tags` con tiempo límite. Lo que no responde se deja fuera con un aviso, y las versiones de los
Anuncios las cuenta siempre el núcleo.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from gvsd import context, core, git, home as homes, ops
from gvsd.datarepo import Snapshot
from gvsd.errors import GvsdError

TIMEOUT = 10.0
MAX_PARALLEL = 8  # consultas de etiquetas a la vez
_PREFIX = "refs/tags/"

# (remoto, tiempo límite en segundos) -> nombres de las etiquetas; lanza `GvsdError` si no responde.
Tags = Callable[[str, float], List[str]]


def ls_remote_tags(remote: str, timeout: float) -> List[str]:
    """Los nombres de las etiquetas del remoto, con `git ls-remote --tags`."""
    result = git.run("ls-remote", "--tags", "--refs", remote, timeout=timeout)
    names = []
    for line in result.stdout.splitlines():
        _, _, ref = line.partition("\t")
        if ref.startswith(_PREFIX):
            names.append(ref[len(_PREFIX):])
    return names


def tag_versions(names: Iterable[str]) -> List[str]:
    """Las etiquetas que son una versión (`0.4` o `v0.4`, el patrón de h1), sin la `v`; el resto se descarta."""
    found = (core.normalize_published(name) for name in names)
    return [version for version in found if version is not None]


def expected_repos(snapshot: Snapshot, extra: Iterable[str] = ()) -> List[str]:
    """Los Repos de los que alguien espera, o esperó, una versión que los Anuncios aún no dan.

    Cuentan todas las Esperas de versión de una Petición no final, también las cambiadas o quitadas: si una se cumplía
    solo por etiquetas, el Acuse y la aceptación que dejó pasar dependen de volver a leerlas.

    `extra` son Esperas que se van a escribir (`repo@versión`, con el Repo como `owner/nombre` o corto): también
    cuentan, para que `send --wait` sobre una versión ya etiquetada no deje la Petición en `waiting`.
    """
    result = core.compute(snapshot.events)
    pending: Dict[str, None] = {}
    for message in result.messages.values():
        if message.channel != "request" or message.is_final:
            continue
        for wait in message.version_waits:
            if wait["repo"] in snapshot.repos and \
                    not any(core.version_at_least(v, wait["version"]) for v in result.published.get(wait["repo"], ())):
                pending[wait["repo"]] = None  # un Repo sin alta no se consulta (`check` lo informa)
    for text in extra:
        try:
            reference, version = ops.parse_wait(text)
            repo = context.resolve_repo(reference, snapshot.repos)
        except GvsdError:
            continue  # lo dirá quien escribe el evento, con su código
        if repo in snapshot.repos and \
                not any(core.version_at_least(v, version) for v in result.published.get(repo, ())):
            pending[repo] = None
    return list(pending)


def published(origin: Optional[str], warn: Callable[[str], None], *, refresh: bool = True, tags: Tags = ls_remote_tags,
              waits: Sequence[str] = (), timeout: float = TIMEOUT,
              remote_of: Optional[Callable[[str], str]] = None) -> ops.Versions:
    """Las `versions` que se pasan al núcleo: las etiquetas de los Repos esperados.

    El remoto de cada uno sale de `owner/nombre` sobre el `origin` de la carpeta (`home.complete_short`), como el
    del Repo de datos; `remote_of` lo sustituye (tests). Sin `refresh` (`--no-refresh`) no se consulta nada. Cada Repo
    se consulta una sola vez por orden, aunque la escritura se reintente; el que no responde cuenta como sin
    versiones, con un aviso. Los que faltan se consultan a la vez (hasta `MAX_PARALLEL`, cada uno con su tiempo
    límite); `tags` y `remote_of` corren entonces en otros hilos, y `warn` siempre en el de quien llama, en el orden de
    `expected_repos`.
    """
    cache: Dict[str, List[str]] = {}
    frozen = False

    def remote(repo: str) -> str:
        return remote_of(repo) if remote_of else homes.complete_short(origin, repo)

    def read(repo: str) -> Tuple[List[str], Optional[str]]:
        """Las versiones de `repo`, o ninguna y por qué no se pudieron leer."""
        try:
            return tag_versions(tags(remote(repo), timeout)), None
        except GvsdError as exc:
            return [], f"timed out after {timeout:g} s" if getattr(exc, "timed_out", False) else exc.message

    def read_all(repos: Sequence[str]) -> List[Tuple[List[str], Optional[str]]]:
        if len(repos) < 2:  # en este hilo: un Ctrl-C mata su git al momento
            return [read(repo) for repo in repos]
        cancel = threading.Event()
        with ThreadPoolExecutor(min(len(repos), MAX_PARALLEL), initializer=git.cancel_with,
                                initargs=(cancel,)) as pool:
            try:
                futures = [pool.submit(read, repo) for repo in repos]
                for future in futures:
                    while not future.done():
                        wait([future], timeout=git.SLICE)  # en trozos: en Windows, si no, un Ctrl-C no la corta
                return [future.result() for future in futures]
            except BaseException:  # un Ctrl-C solo llega a este hilo, y salir del `with` espera a los demás
                cancel.set()
                pool.shutdown(wait=False, cancel_futures=True)
                raise

    def versions(snapshot: Snapshot) -> Mapping[str, Iterable[str]]:
        if not refresh:
            return {}
        missing = [] if frozen else [repo for repo in expected_repos(snapshot, waits) if repo not in cache]
        for repo, (found, why) in zip(missing, read_all(missing)):
            cache[repo] = found
            if why is not None:
                warn(f"cannot read the tags of {repo}: {why}; it counts as having published nothing")
        return {repo: list(found) for repo, found in cache.items()}

    def freeze() -> None:
        """Desde aquí no se consulta la red (la escritura corre con el candado): lo no leído cuenta como sin versiones."""
        nonlocal frozen
        frozen = True

    versions.freeze = freeze  # type: ignore[attr-defined]
    return versions
