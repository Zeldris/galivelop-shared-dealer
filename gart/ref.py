"""`ArtifactRef` against the artifact it points at (invariant 10, gart-H10)."""

from __future__ import annotations

import re
from typing import Any

from gart.canon import CanonError, content_hash
from gart.kind_id import KindId
from gart.schema import ValidationError, _error

_HASH = re.compile(r"^sha256:[0-9a-f]{64}\Z")


def _valid_kind(artifact: Any) -> bool:
    return isinstance(artifact, dict) and KindId.is_valid(artifact.get("kind"))


def verify_ref(ref: Any, artifact: Any) -> list[ValidationError]:
    """Errors of `ref` (`{kind, hash}`) against `artifact`; empty if it points at it. Never raises for bad data.

    Codes: `ref.malformed` (not exactly `{kind, hash}` with a valid KindId and ContentHash), `ref.artifact_kind`
    (the artifact has no valid `kind`), `ref.kind_mismatch` and `ref.hash_mismatch` (params `expected`, `actual`).
    Returns at most one error: the first check that applies, since each depends on the previous. On a non-canonical
    artifact `ref.hash_mismatch` carries `actual: None`.
    """
    if not (
        isinstance(ref, dict)
        and set(ref) == {"kind", "hash"}
        and KindId.is_valid(ref["kind"])
        and isinstance(ref["hash"], str)
        and _HASH.match(ref["hash"])
    ):
        return [_error("", "ref.malformed", {})]
    if not _valid_kind(artifact):
        return [_error("", "ref.artifact_kind", {})]
    if artifact["kind"] != ref["kind"]:
        return [_error("/kind", "ref.kind_mismatch", {"expected": ref["kind"], "actual": artifact["kind"]})]
    try:
        actual = content_hash(artifact)
    except CanonError:  # not canonicalizable: it cannot be what the ref hashes
        return [_error("/hash", "ref.hash_mismatch", {"expected": ref["hash"], "actual": None})]
    if actual != ref["hash"]:
        return [_error("/hash", "ref.hash_mismatch", {"expected": ref["hash"], "actual": actual})]
    return []


def artifact_ref(artifact: Any) -> dict:
    """`{"kind", "hash"}` of `artifact`. Raises `ValueError` if it has no valid `kind` (and `CanonError` if not canonical)."""
    if not _valid_kind(artifact):
        raise ValueError("artifact has no valid `kind` (a KindId text), so it cannot be referenced")
    return {"kind": artifact["kind"], "hash": content_hash(artifact)}
