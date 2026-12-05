"""gart: define, validate and migrate versioned JSON artifacts (stdlib only)."""

__version__ = "0.2.0"

from gart.canon import CanonError, canonical_bytes, content_hash, file_hash, loads_strict
from gart.i18n import format_error
from gart.kind_id import KindId, KindIdError
from gart.migrate import MigrationError, Migrations, check_migrations, migrate
from gart.ref import artifact_ref, verify_ref
from gart.registry import Registry
from gart.schema import SchemaError, ValidationError, check_schema, validate
from gart.vendor import vendor_check

__all__ = [
    "__version__",
    "CanonError",
    "KindId",
    "KindIdError",
    "MigrationError",
    "Migrations",
    "Registry",
    "SchemaError",
    "ValidationError",
    "artifact_ref",
    "canonical_bytes",
    "check_migrations",
    "check_schema",
    "content_hash",
    "file_hash",
    "format_error",
    "loads_strict",
    "migrate",
    "validate",
    "vendor_check",
    "verify_ref",
]
