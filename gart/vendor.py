"""The copy kit: `vendor_package`, `vendor_foreign` and `vendor_check` (gart-H11, DDD invariant 11).

A copy is a folder of read-only files with a `VENDOR.json` (`gart.vendor/0`) that holds `file_hash` of each of them:

- The package goes to `<dest>/gart/` (everything except `__pycache__` and `*.pyc`), role `package`.
- The schemas of another repo (its `*.schema.json` and `fingerprints.json`, no subfolders) go to `<dest>/<source>/`,
  role `foreign`; `source` is the name of the repo and must be a plain folder name.
- Both get a `.gitattributes` with `* -text`, which is part of `files`, so a checkout with autocrlf keeps the hashes.
- `VENDOR.json` is not in `files`. It is written with `json.dumps(indent=2, sort_keys=True)` and a final newline.
- A copy that already exists is never overwritten, unless `update=True`, which replaces it whole (no old file stays).

`write_vendor_test(path, copies)` writes the consumer's test (template `gart/templates/test_vendor.py.tmpl`, which only
imports `hashlib`, `json`, `os`, `stat` and `unittest`) with its `COPIES` list set to `copies` (folders of the copies,
relative to the test file, in POSIX form; `..` only at the start, as in `../gart`). `gart vendor --test <path> [--copy
FOLDER ...]` does it from the CLI; without `--copy`, `["gart"]`. An existing `path` is only replaced with `update=True`.
The template is part of the package, so it is in its copy and its hash; its name does not match `test_*.py`, so neither
the tests of gart nor pytest in a consumer collect it.

`vendor_check(path)` compares the files of a copy with its `VENDOR.json`; it never raises for the content of the copy.
Codes (the text of each is `schema.<code>` in the catalog): `vendor.manifest` (`VENDOR.json` unreadable or not a valid
`gart.vendor/0`; param `reason`), `vendor.modified`, `vendor.missing` and `vendor.extra` (param `file`, also the `path`).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Any

from gart.canon import CanonError, file_hash, loads_strict
from gart.registry import FINGERPRINTS, SUFFIX, Registry
from gart.schema import ValidationError, _error

MANIFEST = "VENDOR.json"
GITATTRIBUTES = ".gitattributes"
PACKAGE_SOURCE = "galivelop-artifacts"
_PACKAGE = Path(__file__).parent
TEMPLATE = _PACKAGE / "templates" / "test_vendor.py.tmpl"
_COPIES_LINE = 'COPIES = ["gart"]\n'
_SOURCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class VendorError(Exception):
    """A copy that cannot be made. `code` is the catalog key (`vendor.*`); `params` fill its text."""

    def __init__(self, code: str, message: str, *, params: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.params = params or {}


def _skipped(name: str) -> bool:
    return name == "__pycache__" or name.endswith(".pyc")


def _walk(root: Path) -> list[str]:
    """POSIX paths, relative to `root`, of the files below it (a symlink is listed, not followed), sorted."""
    found: list[str] = []
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not _skipped(d))
        rel = Path(base).relative_to(root)
        for name in names:
            if not _skipped(name):
                found.append((rel / name).as_posix())
        for d in dirs:
            if os.path.islink(os.path.join(base, d)):
                found.append((rel / d).as_posix())
    return sorted(found)


def _version() -> str:
    from gart import __version__  # late: `gart/__init__` imports this module

    return __version__


def _dump(manifest: dict) -> str:
    return json.dumps(manifest, indent=2, sort_keys=True) + "\n"


def _build(target: Path, files: list[tuple[str, Path]], source: str, version: str, role: str) -> dict:
    """Write `files` ([(relative path, origin)]), `.gitattributes` and `VENDOR.json` into the new folder `target`."""
    target.mkdir(parents=True)
    for rel, origin in files:
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, out)
    (target / GITATTRIBUTES).write_bytes(b"* -text\n")
    table = {rel: file_hash(target / rel) for rel in sorted([r for r, _ in files] + [GITATTRIBUTES])}
    manifest = {"kind": "gart.vendor/0", "source": source, "version": version, "role": role, "files": table}
    (target / MANIFEST).write_bytes(_dump(manifest).encode("utf-8"))
    return manifest


def _install(final: Path, files: list[tuple[str, Path]], source: str, version: str, role: str, update: bool) -> dict:
    if final.exists() or final.is_symlink():
        if not update:
            raise VendorError("vendor.exists", f"{final} already exists (use update to replace it)", params={"path": str(final)})
        if final.is_symlink() or not final.is_dir():
            raise VendorError("vendor.not_dir", f"{final} is not a folder", params={"path": str(final)})
    try:
        final.parent.mkdir(parents=True, exist_ok=True)
        # Built next to the final place and moved in whole: a failure leaves the old copy as it was.
        tmp = Path(tempfile.mkdtemp(prefix=".gart-vendor-", dir=final.parent)) / "copy"
        try:
            manifest = _build(tmp, files, source, version, role)
            backup = None
            if final.exists():
                # The old copy is renamed, not deleted: it is only removed once the new one is in place.
                backup = tmp.parent / "old"
                os.replace(final, backup)
            try:
                os.replace(tmp, final)
            except OSError:
                if backup is not None:
                    os.replace(backup, final)
                raise
        finally:
            shutil.rmtree(tmp.parent, ignore_errors=True)
    except OSError as exc:
        raise VendorError("vendor.io", f"cannot write {final}: {exc}", params={"path": str(final), "error": str(exc)}) from None
    return manifest


def vendor_package(dest: str | os.PathLike[str], *, update: bool = False) -> dict:
    """Copy the `gart` package to `<dest>/gart/` and return its `VENDOR.json` as a dict. `VendorError` if it exists and not `update`."""
    files = [(rel, _PACKAGE / rel) for rel in _walk(_PACKAGE) if rel not in (MANIFEST, GITATTRIBUTES)]
    return _install(Path(dest) / "gart", files, PACKAGE_SOURCE, _version(), "package", update)


def vendor_foreign(
    dest: str | os.PathLike[str], folder: str | os.PathLike[str], source: str, version: str, *, update: bool = False
) -> dict:
    """Copy the schemas of `folder` (`*.schema.json` and `fingerprints.json`, no subfolders) to `<dest>/<source>/`, role `foreign`."""
    if not isinstance(source, str) or not _SOURCE.match(source) or source.lower() == "gart":  # `gart` is the package's folder
        raise VendorError("vendor.source", f"source must be a plain folder name, not {source!r}", params={"source": str(source)})
    if not isinstance(version, str) or not version:
        raise VendorError("vendor.version", "version must not be empty")
    root = Path(folder)
    try:
        names = sorted(
            n.name for n in root.iterdir()
            if (n.name.endswith(SUFFIX) or n.name == FINGERPRINTS) and n.is_file()
        )
    except OSError as exc:
        raise VendorError("vendor.io", f"cannot read {root}: {exc}", params={"path": str(root), "error": str(exc)}) from None
    if not names:
        raise VendorError("vendor.no_schemas", f"no *.schema.json in {root}", params={"path": str(root)})
    return _install(Path(dest) / source, [(n, root / n) for n in names], source, version, "foreign", update)


def _manifest(path: Path) -> tuple[dict | None, ValidationError | None]:
    def bad(reason: str) -> tuple[None, ValidationError]:
        return None, _error(MANIFEST, "vendor.manifest", {"file": MANIFEST, "reason": reason})

    try:
        data = loads_strict((path / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        return bad(f"cannot read: {exc.__class__.__name__}")
    except CanonError as exc:
        return bad(f"not valid JSON: {exc.code}")
    errors = Registry(_PACKAGE / "schemas").validate(data, "gart.vendor.0")
    if errors:
        return bad("; ".join(f"{e.path or '/'} ({e.code})" for e in errors[:3]))
    return data, None


def vendor_check(path: str | os.PathLike[str]) -> list[ValidationError]:
    """Errors of the copy in the folder `path` against its `VENDOR.json`; empty if every file is as copied. Never raises for the copy.

    One error per file, sorted by file: `vendor.modified` (other bytes), `vendor.missing` (in the table, not on disk) and
    `vendor.extra` (on disk, not in the table). Anything wrong with `VENDOR.json` itself is a single `vendor.manifest`.
    A file of the table that is not a regular file (a symlink, even to the same bytes, a FIFO, a device) is `vendor.modified`
    and is not opened.
    """
    root = Path(path)
    data, error = _manifest(root)
    if error is not None:
        return [error]
    table: dict[str, Any] = data["files"]
    try:
        on_disk = set(_walk(root)) - {MANIFEST}
    except OSError:
        on_disk = set()
    found: list[ValidationError] = []
    for rel in sorted(set(table) | on_disk):
        if rel not in on_disk:
            code = "vendor.missing"
        elif rel not in table:
            code = "vendor.extra"
        else:
            try:
                # Only a regular file is opened: a symlink, FIFO or device is never as copied (and a FIFO would block).
                same = stat.S_ISREG(os.lstat(root / rel).st_mode) and file_hash(root / rel) == table[rel]
            except OSError:
                same = False
            if same:
                continue
            code = "vendor.modified"
        found.append(_error(rel, code, {"file": rel}))
    return found


def write_vendor_test(path: str | os.PathLike[str], copies: list[str] | None = None, *, update: bool = False) -> None:
    """Write the consumer's test of its copies to the file `path`, with `COPIES` set to `copies` (default `["gart"]`).

    Each copy is a folder relative to the test file, with `/` as separator, not empty, with no `.` or empty segment and
    with `..` only as leading segments (`../gart`, `../../x/gart`, not `a/../b`). `VendorError` (`vendor.copy`) for a bad one,
    `vendor.exists` if `path` exists and not `update`, `vendor.not_file` if it is a folder or a symlink.
    An empty `copies` is `vendor.copy` too (the test would always fail).
    """
    copies = ["gart"] if copies is None else list(copies)
    if not copies:
        raise VendorError("vendor.copy", "copy list must not be empty", params={"copy": "[]"})
    for copy in copies:
        parts = copy.split("/") if isinstance(copy, str) else []
        rest = parts[next((i for i, p in enumerate(parts) if p != ".."), len(parts)):]  # after the leading `..`
        if not rest or "\\" in copy or any(p in ("", ".", "..") for p in rest):
            raise VendorError("vendor.copy", f"copy must be a relative folder with /, not {copy!r}", params={"copy": str(copy)})
    target = Path(path)
    if target.exists() or target.is_symlink():
        if target.is_symlink() or target.is_dir():  # a symlink would write to its destination, maybe outside the repo
            raise VendorError("vendor.not_file", f"{target} is not a file", params={"path": str(target)})
        if not update:
            raise VendorError("vendor.exists", f"{target} already exists (use update to replace it)", params={"path": str(target)})
    text = TEMPLATE.read_text(encoding="utf-8")
    if text.count(_COPIES_LINE) != 1:
        raise VendorError("vendor.io", "the template has no COPIES line", params={"path": str(TEMPLATE), "error": "COPIES"})
    text = text.replace(_COPIES_LINE, f"COPIES = {json.dumps(copies)}\n")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))
    except OSError as exc:
        raise VendorError("vendor.io", f"cannot write {target}: {exc}", params={"path": str(target), "error": str(exc)}) from None
