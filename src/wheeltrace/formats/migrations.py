"""Schema identifiers and version support.

Each format is versioned on its own. Every version ever released stays readable: a future
version 2 adds an upgrade step here that works on the decoded document in memory. Files on
disk are never rewritten.
"""

from __future__ import annotations

from wheeltrace.formats.strict import EvidenceError, Fields

INVENTORY = "wheeltrace.inventory"
REGISTRY = "wheeltrace.registry"
EVIDENCE = "wheeltrace.evidence"
REPORT = "wheeltrace.report"
DIFF = "wheeltrace.diff"
ERROR = "wheeltrace.error"

SUPPORTED: dict[str, tuple[int, ...]] = {INVENTORY: (1,), REGISTRY: (1,), EVIDENCE: (1,)}


def read_header(fields: Fields) -> str:
    """Return the schema name, or refuse a format or version this release cannot read."""
    name = fields.raw("schema")
    if not isinstance(name, str) or name not in SUPPORTED:
        raise EvidenceError("unsupported_schema", "$.schema")
    version = fields.integer("schema_version", 1)
    if version not in SUPPORTED[name]:
        raise EvidenceError(
            "unsupported_schema_version", "$.schema_version", "a newer wheeltrace may read it"
        )
    return name
