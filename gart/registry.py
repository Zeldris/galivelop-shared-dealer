"""`Registry`: the `*.schema.json` files of a flat folder, by name and by `KindId` (gart-H4, ADR 0016).

- A schema is asked for by name (`order`, `company.list.input`) or, when its `$id` is a `KindId`, by that text.
- `$ref` to a sibling file (`common.schema.json`, `common.schema.json#/$defs/x`) is resolved by `gart.schema` through
  `_sibling()`; the folder has no subfolders and a `$ref` cannot leave it.
- The fingerprint of a `KindId` is `sha256:` of the canonical JSON (JCS) of its closure: `{file name: schema}` of the
  file and every sibling it reaches by `$ref`. `fingerprints.json` in the folder holds `{KindId: fingerprint}` of every
  stable kind (version >= 1); `check()` compares (invariant 2).

- With `owner` (a namespace of `gart/namespaces.json`), the folder is the own folder of that repo and invariant 12 is
  checked when the `Registry` is built: an unknown `owner`, a file whose `$id` is a `KindId` of another namespace, or a
  file whose name has a dot and starts with another namespace (`gworld.pack.0.schema.json`, with or without `$id`), is
  a `SchemaError` that names the namespace (and the file). Without `owner` nothing is checked: foreign copies and tools.
  Unreadable files are not a new failure (they stay as `unreadable()`).

The folder is listed once, when the `Registry` is built; each file is read once (the same object every time, so the
resolver can tell documents apart) and every call to `schema()` returns its own copy.
"""

from __future__ import annotations

import copy
import hashlib
import os
from pathlib import Path
from typing import Any

from gart.canon import CanonError, canonical_bytes, loads_strict
from gart.kind_id import KindId, KindIdError
from gart.schema import NAME, SUFFIX, SchemaError, ValidationError, check_schema, validate

NAMESPACES = Path(__file__).parent / "namespaces.json"
FINGERPRINTS = "fingerprints.json"


def _known_namespaces() -> list[str]:
    try:
        table = loads_strict(NAMESPACES.read_text(encoding="utf-8"))
        return sorted(table["namespaces"])
    except (OSError, ValueError, CanonError, KeyError, TypeError) as exc:
        raise SchemaError(f"cannot read the namespaces table {NAMESPACES.name}: {exc}") from None


class Registry:
    """The schemas of one folder; with `owner`, a schema of another namespace is a `SchemaError` on load (inv. 12).

    `owner` is a namespace of `gart/namespaces.json` and makes the folder the own folder of that repo.
    """

    def __init__(self, folder: str | os.PathLike, owner: str | None = None) -> None:
        self._folder = Path(folder)
        try:
            entries = sorted(p.name for p in self._folder.iterdir() if p.is_file() and not p.is_symlink())
        except OSError as exc:
            raise SchemaError(f"cannot read the schemas folder {str(self._folder)!r}: {exc}") from None
        self._files = {
            n[: -len(SUFFIX)]: n for n in entries if n.endswith(SUFFIX) and NAME.match(n[: -len(SUFFIX)])
        }
        self._raw: dict[str, Any] = {}  # file name -> the one parsed object
        self._checked: set[str] = set()
        self._index: dict[str, str] | None = None  # KindId text -> file name
        self._unreadable: list[str] = []  # files `_kinds()` could not read
        self._owner = owner
        if owner is not None:
            self._check_owner(owner)

    def _check_owner(self, owner: str) -> None:
        known = _known_namespaces()
        if owner not in known:
            raise SchemaError(f"unknown namespace {owner!r} (known: {', '.join(known)})")
        for filename in sorted(self._files.values()):
            stem = filename[: -len(SUFFIX)]
            if "." in stem and stem.split(".", 1)[0] != owner:
                # The name says the namespace too: a schema without `$id` must not slip in under another one.
                raise SchemaError(
                    f"{filename}: the file name belongs to namespace {stem.split('.', 1)[0]!r}, not to the owner {owner!r}"
                )
            try:
                raw = self._load(filename)
            except SchemaError:
                continue  # unreadable files are reported where they always were: by `check()` and on lookup
            ident = raw.get("$id") if isinstance(raw, dict) else None
            if KindId.is_valid(ident) and KindId.parse(ident).namespace != owner:
                raise SchemaError(
                    f"{filename}: kind {ident!r} belongs to namespace {KindId.parse(ident).namespace!r}, "
                    f"not to the owner {owner!r}"
                )

    # -- reading ------------------------------------------------------------------------------------------------

    def _load(self, filename: str) -> Any:
        if filename not in self._raw:
            try:
                text = (self._folder / filename).read_text(encoding="utf-8")
                self._raw[filename] = loads_strict(text)
            except (OSError, ValueError, CanonError) as exc:
                raise SchemaError(f"{filename}: cannot read the schema: {exc}") from None
        return self._raw[filename]

    def _sibling(self, filename: str) -> Any:
        """The raw schema of the file `filename` (always the same object: do not mutate), or `None`; for `gart.schema` only."""
        if filename not in self._files.values():
            return None
        return self._load(filename)

    def _kinds(self) -> dict[str, str]:
        if self._index is None:
            index: dict[str, str] = {}
            self._unreadable = []
            for filename in sorted(self._files.values()):
                try:
                    raw = self._load(filename)
                except SchemaError:
                    # One broken file must not break every lookup by kind: it fails when asked for, and in `check()`.
                    self._unreadable.append(filename)
                    continue
                ident = raw.get("$id") if isinstance(raw, dict) else None
                if not KindId.is_valid(ident):
                    continue
                if ident in index:
                    raise SchemaError(f"duplicate kind id {ident!r} in {index[ident]} and {filename}")
                index[ident] = filename
            self._index = index
        return self._index

    def _unreadable_note(self) -> str:
        # The kind may be in a file that could not be read: say so, or "unknown" would hide the real cause.
        return f" (unreadable: {', '.join(self._unreadable)})" if self._unreadable else ""

    def _filename(self, key: Any) -> str:
        if isinstance(key, str) and "/" in key:
            try:
                KindId.parse(key)
            except KindIdError:
                pass
            else:
                filename = self._kinds().get(key)
                if filename is None:
                    raise SchemaError(f"unknown schema: {key!r}{self._unreadable_note()}")
                return filename
        if not isinstance(key, str) or not NAME.match(key):
            raise SchemaError(f"invalid schema name {key!r}")
        if key not in self._files:
            raise SchemaError(f"unknown schema: {key!r}")
        return self._files[key]

    def _checked_raw(self, key: Any) -> Any:
        filename = self._filename(key)
        raw = self._load(filename)
        if filename not in self._checked:
            try:
                check_schema(raw, registry=self)
            except SchemaError as exc:
                raise SchemaError(f"{filename}: {exc}") from None
            self._checked.add(filename)
        return raw

    # -- public -------------------------------------------------------------------------------------------------

    def names(self) -> list[str]:
        """The names (file stems without `.schema.json`), sorted."""
        return sorted(self._files)

    def kinds(self) -> list[str]:
        """The `KindId` texts of the schemas of the folder, sorted."""
        return sorted(self._kinds())

    def unreadable(self) -> list[str]:
        """The file names of the folder that could not be read as schemas, sorted."""
        self._kinds()
        return sorted(self._unreadable)

    def schema(self, key: str) -> dict:
        """A copy of the checked schema called `key` (a name or a `KindId` text)."""
        return copy.deepcopy(self._checked_raw(key))

    def validate(self, instance: Any, key: str) -> list[ValidationError]:
        """The errors of `instance` against the schema `key`, with sibling `$ref` resolved by this registry."""
        return validate(instance, self._checked_raw(key), registry=self)

    def _closure(self, filename: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        todo = [filename]
        while todo:
            name = todo.pop()
            if name in out:
                continue
            raw = self._load(name)
            out[name] = raw
            for ref in _refs(raw):
                if ref.startswith("#"):
                    continue
                target = ref.partition("#")[0]
                if target not in self._files.values():
                    raise SchemaError(f"{name}: unresolved reference {ref!r}")
                todo.append(target)
        return out

    def fingerprint(self, kind: str) -> str:
        """`sha256:<hex>` of the canonical JSON of the closure of the schema of `kind`."""
        text = str(kind)
        filename = self._kinds().get(text)
        if filename is None:
            raise SchemaError(f"unknown schema: {text!r}{self._unreadable_note()}")
        self._checked_raw(text)  # the closure is checked with it: a pinned schema must be a valid one
        return "sha256:" + hashlib.sha256(canonical_bytes(self._closure(filename))).hexdigest()

    def fingerprints(self) -> dict[str, str]:
        """What `fingerprints.json` must contain: every `KindId` with version >= 1, sorted by text."""
        return {k: self.fingerprint(k) for k in sorted(self._kinds()) if KindId.parse(k).stable}

    def check(self) -> None:
        """Every schema is valid and `fingerprints.json` matches `fingerprints()`; `SchemaError` otherwise."""
        for name in self.names():
            self._checked_raw(name)
        expected = self.fingerprints()
        path = self._folder / FINGERPRINTS
        recorded: Any = {}
        if path.exists():
            try:
                recorded = loads_strict(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, CanonError) as exc:
                raise SchemaError(f"{FINGERPRINTS}: cannot read: {exc}") from None
            if not isinstance(recorded, dict):
                raise SchemaError(f"{FINGERPRINTS}: must be an object mapping kind ids to fingerprints")
        problems = []
        for kind in sorted(set(expected) | set(recorded)):
            if kind not in recorded:
                problems.append(f"{kind}: no fingerprint in {FINGERPRINTS}")
            elif kind not in expected:
                if KindId.is_valid(kind) and KindId.parse(kind).provisional and kind in self._kinds():
                    problems.append(f"{kind}: not stable, {FINGERPRINTS} must not hold it")
                else:
                    problems.append(f"{kind}: unknown kind in {FINGERPRINTS}")
            elif recorded[kind] != expected[kind]:
                problems.append(
                    f"{kind}: fingerprint mismatch (expected {expected[kind]}, found {recorded[kind]!r}); "
                    "a stable schema or a sibling it references changed"
                )
        if problems:
            raise SchemaError("\n".join(problems))


_SCHEMA_MAPS = ("properties", "$defs")  # keywords whose value maps names to schemas
_SCHEMAS = ("items", "propertyNames", "if", "then", "else", "additionalProperties")  # ... one schema
_SCHEMA_LISTS = ("allOf",)  # ... a list of schemas


def _refs(node: Any) -> list[str]:
    """Every string `$ref` in a schema position of `node` (not inside `const`, `enum`, `default` or `examples`)."""
    out: list[str] = []
    stack = [node]
    while stack:
        cur = stack.pop()
        if not isinstance(cur, dict):
            continue
        if isinstance(cur.get("$ref"), str):
            out.append(cur["$ref"])
        for key in _SCHEMA_MAPS:
            if isinstance(cur.get(key), dict):
                stack.extend(cur[key].values())
        for key in _SCHEMAS:
            stack.append(cur.get(key))
        for key in _SCHEMA_LISTS:
            if isinstance(cur.get(key), list):
                stack.extend(cur[key])
    return out
