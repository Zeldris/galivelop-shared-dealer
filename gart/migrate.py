"""Migrations `/n` -> `/n+1`, chained and validated (gart-H5, DDD §3 and §4, invariant 3).

The consumer builds a `Migrations` table of pure functions in Python; `migrate` walks an artifact from its kind to a
later version of the same kind, validating the input and the output of every step against the `Registry`.
`check_migrations` checks invariant 3: every stable kind has its migration, and the schema examples migrate.
"""

from __future__ import annotations

import copy
from typing import Any, Callable

from gart.kind_id import KindId
from gart.schema import SchemaError, ValidationError

MIGRATE_CODES = (
    "migrate.input_invalid",
    "migrate.target",
    "migrate.backward",
    "migrate.missing",
    "migrate.failed",
    "migrate.kind",
    "migrate.output_invalid",
)


class MigrationError(Exception):
    """A migration that cannot run. `code` is in `MIGRATE_CODES`; `step` is the origin kind (text) of the failing
    step or `None`; `errors` holds the validation errors when the cause is a schema mismatch."""

    def __init__(
        self, code: str, message: str, step: str | None = None, errors: list[ValidationError] | None = None,
        *, params: dict | None = None,
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.step = step
        self.errors = list(errors or [])
        self.params = dict(params or {})  # `kind`, `to`, `error`, `expected`: what the catalog text needs


class Migrations:
    """A table `{origin KindId text: function}`; each function takes an artifact of `/n` and returns one of `/n+1`."""

    def __init__(self, table: dict[str, Callable[[Any], Any]]) -> None:
        self._table: dict[str, Callable[[Any], Any]] = {}
        for key, fn in dict(table).items():
            if not KindId.is_valid(key):
                raise ValueError(f"migration key {key!r} is not a valid KindId")
            if not callable(fn):
                raise ValueError(f"migration {key!r}: the value is not callable")
            self._table[key] = fn

    def get(self, kind: str | KindId) -> Callable[[Any], Any] | None:
        """The function that migrates `kind` to its next version, or `None`."""
        return self._table.get(str(kind))

    def kinds(self) -> list[str]:
        """The origin kinds (text), sorted."""
        return sorted(self._table)


def migrate(artifact: Any, to: str | KindId, registry: Any, migrations: Migrations) -> dict:
    """A copy of `artifact` migrated to the kind `to`, step by step; `MigrationError` if a step fails.

    The input is never changed: every function gets its own deep copy. A schema missing from `registry` raises
    the `SchemaError` of the registry.
    """
    kind_text = artifact.get("kind") if isinstance(artifact, dict) else None
    if not KindId.is_valid(kind_text):
        raise MigrationError("migrate.input_invalid", "the artifact has no valid `kind`", params={"kind": str(kind_text)})
    errors = registry.validate(artifact, kind_text)
    if errors:
        raise MigrationError(
            "migrate.input_invalid", f"the artifact does not validate against {kind_text!r}", errors=errors,
            params={"kind": kind_text},
        )
    if isinstance(to, KindId):
        to = str(to)
    if not KindId.is_valid(to):
        raise MigrationError("migrate.target", f"target {to!r} is not a valid KindId",
                             params={"kind": kind_text, "to": str(to)})
    current, target = KindId.parse(kind_text), KindId.parse(to)
    if (current.namespace, current.name) != (target.namespace, target.name):
        raise MigrationError("migrate.target", f"target {to!r} is a different kind than {kind_text!r}",
                             params={"kind": kind_text, "to": to})
    if target.version < current.version:
        raise MigrationError("migrate.backward", f"cannot migrate {kind_text!r} back to {to!r}", params={"kind": kind_text, "to": to})
    result = copy.deepcopy(artifact)
    while current.version < target.version:
        step = str(current)
        nxt = current.next()
        fn = migrations.get(current)
        if fn is None:
            raise MigrationError("migrate.missing", f"no migration for {step!r}", step=step,
                                 params={"kind": kind_text, "to": to})
        try:
            result = fn(copy.deepcopy(result))
        except Exception as exc:
            raise MigrationError("migrate.failed", f"the migration of {step!r} raised {exc!r}", step=step,
                                 params={"kind": kind_text, "to": to, "error": repr(exc)}) from exc
        if not isinstance(result, dict) or result.get("kind") != str(nxt):
            raise MigrationError("migrate.kind", f"the migration of {step!r} did not return kind {str(nxt)!r}", step=step,
                                 params={"kind": kind_text, "to": to, "expected": str(nxt)})
        errors = registry.validate(result, str(nxt))
        if errors:
            raise MigrationError(
                "migrate.output_invalid", f"the result of {step!r} does not validate against {str(nxt)!r}",
                step=step, errors=errors,
                params={"kind": kind_text, "to": str(nxt)},
            )
        current = nxt
    return result


def check_migrations(registry: Any, migrations: Migrations) -> None:
    """Invariant 3: `SchemaError` with one problem per line (sorted) if a migration is missing or dangling, or a
    schema `examples` item does not migrate to the next version."""
    kinds = set(registry.kinds())
    problems: list[str] = [f"{name}: cannot read the schema" for name in registry.unreadable()]
    for text in kinds:
        kind = KindId.parse(text)
        if kind.version >= 1:
            prev = KindId(kind.namespace, kind.name, kind.version - 1)
            if str(prev) in kinds:
                if migrations.get(prev) is None:
                    problems.append(f"{prev}: no migration to {text}")
            elif any(
                (k.namespace, k.name) == (kind.namespace, kind.name) and k.version < kind.version
                for k in map(KindId.parse, kinds)
            ):
                problems.append(f"{text}: no {prev} in the registry")
    for origin in migrations.kinds():
        nxt = str(KindId.parse(origin).next())
        if origin not in kinds:
            problems.append(f"{origin}: migration from a kind that is not in the registry")
        elif nxt not in kinds:
            problems.append(f"{origin}: migration to {nxt}, which is not in the registry")
        else:
            problems.extend(_example_problems(registry, migrations, origin, nxt))
    if problems:
        raise SchemaError("\n".join(sorted(problems)))


def _example_problems(registry: Any, migrations: Migrations, origin: str, nxt: str) -> list[str]:
    try:
        examples = registry.schema(origin).get("examples")
    except SchemaError as exc:
        return [f"{origin}: cannot read the schema: {exc}"]
    if not isinstance(examples, list):
        return []
    out = []
    for i, example in enumerate(examples):
        if not isinstance(example, dict) or example.get("kind") != origin:
            kind = example.get("kind") if isinstance(example, dict) else None
            out.append(f"{origin}: examples/{i} has kind {kind!r}, not {origin}")
            continue
        try:
            migrate(example, nxt, registry, migrations)
        except MigrationError as exc:
            detail = ""
            if exc.errors:
                first = exc.errors[0]
                detail = f" at {first.path!r}: {first.code}"
            out.append(f"{origin}: examples/{i} does not migrate to {nxt}: {exc.code} (step {exc.step}){detail}")
        except SchemaError as exc:
            out.append(f"{origin}: examples/{i} does not migrate to {nxt}: {exc}")
    return out
