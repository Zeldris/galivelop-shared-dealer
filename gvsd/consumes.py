"""Los Consumos: qué contratos con identificador consume cada Repo (`docs/design/v0.6.md`, «Contratos»; ADR 0008).

Cada Repo declara los suyos en `consumes/<owner>__<nombre>.json` (`gvsd.consumes/1`). Aquí está lo que no toca el
Repo de datos: la forma del identificador, el nombre del archivo y `scan`, que busca identificadores en los archivos
con seguimiento de un checkout. `gart/namespaces.json` dice de qué Repo es cada namespace.
"""

from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import gart
from gart.kind_id import KindId, KindIdError
from gvsd import git
from gvsd.errors import GvsdError

FOLDER = "consumes"
MAX_BYTES = 1 << 20  # un archivo más grande no se lee: `scan` lo dice en `skipped`
_BINARY_PROBE = 8192
_DOC_SUFFIXES = (".md", ".markdown")
_VENDORED = "gart/"  # la copia ajena de galivelop-artifacts: sus esquemas nombran a todos los namespaces
_SYMLINK, _SUBMODULE = "120000", "160000"


def namespaces() -> Dict[str, str]:
    """Namespace -> nombre del Repo dueño (sin `owner/`), de `gart/namespaces.json`."""
    table = Path(gart.__file__).parent / "namespaces.json"
    try:
        entries = json.loads(table.read_text(encoding="utf-8"))["namespaces"]
        return {name: entry["repo"] for name, entry in entries.items()}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise GvsdError("git", f"cannot read the namespaces table {table}: {exc}") from exc


def parse_id(text: str) -> str:
    """El identificador `<namespace>.<nombre>/<versión>` tal cual; si está mal formado, `usage`."""
    try:
        KindId.parse(text)
    except KindIdError as exc:
        raise GvsdError("usage", f"not a contract id (expected <namespace>.<name>/<version>, e.g. grun.lock/1): "
                                 f"{text!r}") from exc
    return text


def namespace_of(contract: str) -> str:
    return contract.split(".", 1)[0]


def is_own(contract: str, repo: str, owners: Optional[Mapping[str, str]] = None) -> bool:
    """Si el namespace del contrato es del Repo `owner/nombre` (la tabla guarda solo el nombre)."""
    owners = namespaces() if owners is None else owners
    return owners.get(namespace_of(contract)) == repo.split("/", 1)[1]


def path(repo: str) -> str:
    """`consumes/<owner>__<nombre>.json`: el mismo nombre de archivo que `repos/` (y la misma regla de Windows)."""
    from gvsd import datarepo  # `datarepo` importa este módulo
    return f"{FOLDER}/{datarepo.repo_path(repo)[len('repos/'):]}"


def declared(document: Optional[Mapping]) -> List[str]:
    return [entry["id"] for entry in document["contracts"]] if document else []


def duplicated(document: Mapping) -> bool:
    """Un identificador repetido: el esquema lo admite, la lectura no (sería ambiguo qué `where` vale)."""
    found = declared(document)
    return len(found) != len(set(found))


# --- scan ---

@dataclass(frozen=True)
class Scan:
    found: Dict[str, List[str]]  # identificador -> rutas (no .md)
    docs: Dict[str, List[str]]  # identificador -> rutas, solo .md y solo los que no están en `found`
    skipped: List[str]  # demasiado grandes
    unreadable: List[Tuple[str, str]]  # (ruta, motivo): con seguimiento, en el disco y que no se pudo leer


def pattern(owners: Iterable[str]) -> "re.Pattern[bytes]":
    """El identificador de un namespace dado, entero: ni dentro de otro nombre (`xgrun.lock/1`) ni con más versión
    (`grun.lock/1.5`, `gworld.pack/01`)."""
    names = "|".join(re.escape(name) for name in sorted(owners, key=lambda name: (-len(name), name)))
    return re.compile(rb"(?<![A-Za-z0-9_.])((?:" + names.encode("ascii") + rb")\.[a-z][a-z0-9_.]*/(?:0|[1-9][0-9]*))"
                      rb"(?![A-Za-z0-9_]|\.[0-9])")


def tracked(root: str | os.PathLike) -> List[Tuple[str, str]]:
    """`(modo, ruta)` de los archivos con seguimiento de git bajo `root`, con la salida de NUL: un nombre con espacios,
    saltos de línea o que no es ASCII llega entero."""
    out = git.run("ls-files", "-s", "-z", cwd=root).stdout
    entries = []
    seen = set()
    for entry in out.split("\0"):
        if entry:
            info, _, name = entry.partition("\t")
            if name not in seen:  # en un conflicto de merge, `ls-files -s` da una entrada por versión
                seen.add(name)
                entries.append((info.split(" ", 1)[0], name))
    return entries


def scan(root: str | os.PathLike, repo: str, *, owners: Optional[Mapping[str, str]] = None,
         declared: Iterable[str] = ()) -> Scan:
    """Los identificadores de namespaces ajenos a `repo` que salen en los archivos con seguimiento de `root`.

    También busca los de los namespaces de `declared` (lo que `repo` ya declara), estén o no en la tabla de gart: lo
    declarado de un namespace que la tabla no conoce no puede darse por perdido solo porque no se buscó.

    No sigue enlaces ni entra en submódulos ni en `gart/`; salta lo binario y lo que pasa de `MAX_BYTES`, y un archivo
    que ya no está en el disco (borrado sin `git rm`) no es un fallo; el que no se pudo leer sale en `unreadable`.
    """
    owners = namespaces() if owners is None else owners
    others = [name for name, owner in owners.items() if owner != repo.split("/", 1)[1]]
    found: Dict[str, set] = {}
    docs: Dict[str, set] = {}
    skipped: List[str] = []
    unreadable: List[Tuple[str, str]] = []
    others = sorted({*others, *(namespace_of(contract) for contract in declared)})
    if not others:
        return Scan({}, {}, [], [])
    regex = pattern(others)
    base = Path(root)
    for mode, name in tracked(root):
        if mode in (_SYMLINK, _SUBMODULE) or name.startswith(_VENDORED):
            continue
        target = base.joinpath(*name.split("/"))
        try:
            info = os.lstat(target)
            if not stat.S_ISREG(info.st_mode):
                continue
            if info.st_size > MAX_BYTES:
                skipped.append(name)
                continue
            with open(target, "rb") as handle:
                content = handle.read(MAX_BYTES + 1)
        except FileNotFoundError:
            continue  # borrado del disco sin `git rm`
        except OSError as exc:
            unreadable.append((name, exc.strerror or type(exc).__name__))
            continue
        if b"\0" in content[:_BINARY_PROBE]:
            continue
        bucket = docs if name.lower().endswith(_DOC_SUFFIXES) else found
        for match in regex.finditer(content):
            bucket.setdefault(match.group(1).decode("ascii"), set()).add(name)
    return Scan({key: sorted(value) for key, value in sorted(found.items())},
                {key: sorted(value) for key, value in sorted(docs.items()) if key not in found},
                sorted(set(skipped)), sorted(set(unreadable)))


def scan_document(repo: str, result: Scan, current: Optional[Mapping]) -> Dict[str, object]:
    """El documento `gvsd.consumes.scan/1`; `current` es lo declarado por `repo` (`gvsd.consumes/1`) o `None`."""
    have = {entry["id"]: entry for entry in (current["contracts"] if current else [])}
    gone = []
    for contract in sorted(set(have) - set(result.found)):
        entry = {"id": contract}
        if "where" in have[contract]:
            entry["where"] = have[contract]["where"]
        gone.append(entry)
    return {"kind": "gvsd.consumes.scan/1", "repo": repo,
            "found": [{"id": key, "paths": paths, "declared": key in have} for key, paths in result.found.items()],
            "docs": [{"id": key, "paths": paths} for key, paths in result.docs.items()],
            "gone": gone, "skipped": result.skipped,
            "unreadable": [{"path": name, "reason": reason} for name, reason in result.unreadable]}


def list_document(consumes: Mapping[str, Mapping], contract: Optional[str] = None) -> Dict[str, object]:
    """El documento `gvsd.consumes.list/1`: lo declarado, por Repo; con `contract`, solo los Repos que lo declaran y
    solo ese contrato."""
    rows = []
    for repo, document in sorted(consumes.items()):
        entries = [dict(entry) for entry in document["contracts"] if contract in (None, entry["id"])]
        if entries or contract is None:
            rows.append({"kind": "gvsd.consumes/1", "repo": repo, "contracts": entries})
    return {"kind": "gvsd.consumes.list/1", "consumes": rows}


def show(name: str) -> str:
    """Una ruta para una línea de texto: con un salto de línea o un carácter de control, entre comillas."""
    return json.dumps(name, ensure_ascii=False) if any(ord(char) < 32 or ord(char) == 127 for char in name) else name


def preview(paths: Sequence[str], limit: int = 3) -> str:
    shown = ", ".join(show(name) for name in paths[:limit])
    return shown + (f" (+{len(paths) - limit} more)" if len(paths) > limit else "")
