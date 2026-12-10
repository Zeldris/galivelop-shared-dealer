"""`gvsd skills install`: copia las skills del paquete (`gvsd/skills/<nombre>/SKILL.md`) a `.claude/skills/`.

Cada copia lleva, tras el frontmatter, la marca `<!-- gvsd-skill: version=<versión> -->`: con ella se sabe que la
escribió `gvsd` y con qué versión (`docs/design/h4-skills.md`, «Skills»). No toca la red ni el Repo de datos.
"""

from __future__ import annotations

import os
import re
from importlib import resources
from pathlib import Path
from typing import Dict, List, Tuple

import gvsd
from gvsd import core, git
from gvsd.errors import GvsdError

SKILLS_DIR = Path(".claude") / "skills"
MARK = re.compile(r"^<!-- gvsd-skill: version=(\S+) -->[ \t]*$", re.MULTILINE)
_FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(?:.*?\r?\n)??---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_VERSION = re.compile(r"([0-9]+(?:\.[0-9]+)*)(?:(\.dev|a|b|rc)([0-9]+))?")
_STAGES = {".dev": 0, "a": 1, "b": 2, "rc": 3, None: 4}


def mark(version: str) -> str:
    return f"<!-- gvsd-skill: version={version} -->"


def packaged() -> Dict[str, str]:
    """Nombre de cada skill del paquete -> su `SKILL.md`, por orden de nombre."""
    root = resources.files("gvsd").joinpath("skills")
    found: Dict[str, str] = {}
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        source = entry.joinpath("SKILL.md")
        if entry.is_dir() and source.is_file():
            found[entry.name] = source.read_text(encoding="utf-8")
    return found


def stamped(text: str, version: str) -> str:
    """El texto con la marca de versión en la línea que sigue al frontmatter (o al principio, sin él)."""
    text = text.replace("\r\n", "\n")
    found = _FRONTMATTER.match(text)
    head = found.end() if found else 0
    prefix = text[:head] if text[:head].endswith("\n") else text[:head] + "\n"
    return f"{prefix}{mark(version)}\n{text[head:]}"


def repo_root(cwd: str | os.PathLike) -> Path:
    """La raíz del repo git de `cwd`; fuera de un checkout, `usage` (hay que pasar `--target`)."""
    try:
        result = git.run("rev-parse", "--show-toplevel", cwd=cwd, check=False)
    except git.GitError:
        result = None
    top = result.stdout.strip() if result is not None and result.returncode == 0 else ""
    if not top:
        raise GvsdError("usage", "the current folder is not inside a git checkout: pass --target <folder>")
    return Path(top)


def _blocked(path: Path) -> bool:
    """Algo que no es del tipo esperado ocupa el sitio: un archivo donde iría una carpeta, o una carpeta donde `SKILL.md`."""
    for parent in path.parents:
        if parent.exists() or parent.is_symlink():
            if not parent.is_dir():
                return True
            break
    return (path.exists() or path.is_symlink()) and not path.is_file()


def _release_key(version: str) -> Tuple:
    """Orden de `X.Y.Z` con sufijo opcional: dev < a < b < rc < final. Lo que no tenga esa forma, `ValueError`."""
    found = _VERSION.fullmatch(version)
    if not found:
        raise ValueError(f"unrecognised version {version!r}")
    base, stage, number = found.groups()
    return core.version_key(base), _STAGES[stage], int(number or 0)


def _newer(found: str, ours: str) -> bool:
    """La versión de la marca es posterior a la de este `gvsd`; una que no se entiende no cuenta como posterior."""
    try:
        return _release_key(found) > _release_key(ours)
    except ValueError:
        return False


def _backup(path: Path, content: bytes) -> Path:
    """Guarda `content` junto a `path` sin pisar otra copia: `SKILL.md.bak`, `SKILL.md.bak.1`, …"""
    number = 0
    while True:
        copy = path.with_name(f"{path.name}.bak" + (f".{number}" if number else ""))
        if not (copy.exists() or copy.is_symlink()):
            copy.write_bytes(content)
            return copy
        if copy.is_file() and copy.read_bytes() == content:
            return copy
        number += 1


def install(target: Path, version: str = gvsd.__version__) -> List[Dict[str, str]]:
    """Copia las skills a `<target>/.claude/skills/<nombre>/SKILL.md`; el resultado de cada una.

    `installed` (no existía), `unchanged` (mismo contenido), `updated` (la escribió `gvsd`, con otra versión u otro
    contenido), `newer` (la marca es de un `gvsd` posterior: no se toca), `conflict` (existe sin la marca, o es de otro
    tipo: no se toca). Con algún `conflict` no se escribe ninguna y falla con `conflict`. Al reescribir una cuyo texto
    (sin contar la marca) difiere del que se va a poner, el anterior queda en una copia y su ruta va en `backup`.
    """
    plan = []
    for name, text in packaged().items():
        path = target / SKILLS_DIR / name / "SKILL.md"
        wanted = stamped(text, version)
        if _blocked(path):
            result = "conflict"
        elif not path.exists():
            result = "installed"
        else:
            current = path.read_text(encoding="utf-8", errors="replace")
            found = MARK.search(current)
            if not found:
                result = "conflict"
            elif _newer(found.group(1), version):
                result = "newer"
            else:
                result = "unchanged" if current == wanted else "updated"
        plan.append((name, path, wanted, result))
    clashes = [str(path) for _, path, _, result in plan if result == "conflict"]
    if clashes:
        raise GvsdError("conflict", "not written by gvsd (no gvsd-skill mark) or not a regular file/folder, left untouched; move or remove "
                                    "them and run again: " + ", ".join(clashes))
    done = []
    for name, path, wanted, result in plan:
        item = {"name": name, "path": str(path), "result": result}
        if result in ("installed", "updated"):
            path.parent.mkdir(parents=True, exist_ok=True)
            if result == "updated":
                old = path.read_bytes()
                if MARK.sub("", old.decode("utf-8", errors="replace").replace("\r\n", "\n")) != MARK.sub("", wanted):
                    item["backup"] = str(_backup(path, old))
            path.write_text(wanted, encoding="utf-8", newline="\n")
        done.append(item)
    return done
