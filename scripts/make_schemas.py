"""Write the bundled JSON Schemas from the patterns and enums that the readers use.

Run: uv run --locked python scripts/make_schemas.py
The schemas describe structure. The readers also enforce rules that JSON Schema cannot
express, such as unique filenames and one release per document.
"""

import json
import re
from enum import StrEnum
from pathlib import Path
from typing import Any

from wheeltrace.domain import models as m
from wheeltrace.domain.findings import CATALOGUE
from wheeltrace.formats import bundles as b
from wheeltrace.formats import names as n
from wheeltrace.formats import redaction as r
from wheeltrace.formats.compact import ID
from wheeltrace.formats.strict import MAX_FILES, MAX_INT, MAX_OBSERVATIONS

FOLDER = Path(__file__).parents[1] / "src" / "wheeltrace" / "resources" / "schemas"
Schema = dict[str, Any]


def text(*patterns: re.Pattern[str]) -> Schema:
    options = [f"(?:{pattern.pattern})" for pattern in patterns]
    return {"type": "string", "pattern": f"^(?:{'|'.join(options)})$"}


def choice(options: type[StrEnum]) -> Schema:
    return {"enum": [option.value for option in options]}


def integer(low: int = 0, high: int = MAX_INT) -> Schema:
    return {"type": "integer", "minimum": low, "maximum": high}


def array(items: Schema, limit: int = MAX_FILES, low: int = 0) -> Schema:
    return {"type": "array", "items": items, "maxItems": limit, "minItems": low}


def unique(items: Schema, limit: int = MAX_FILES, low: int = 0) -> Schema:
    return {**array(items, limit, low), "uniqueItems": True}


def record(required: Schema, optional: Schema | None = None) -> Schema:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(required),
        "properties": required | (optional or {}),
    }


def nullable(schema: Schema) -> Schema:
    return {"anyOf": [schema, {"type": "null"}]}


FILENAME = text(n.FILENAME)
BOOLEAN = {"type": "boolean"}
CODE = text(b.CODE)
TAG = text(b.TAG, r.OPAQUE_TAG)

DEFS: Schema = {
    "utc": text(b.UTC),
    "file": record(
        {"filename": FILENAME},
        {
            "kind": choice(m.FileKind),
            "tags": unique(TAG),
            "size": integer(),
            "sha256": text(n.SHA256, r.OPAQUE_DIGEST),
            "requires_python": text(n.SPECIFIER),
            "yanked": BOOLEAN,
            "uploaded_at": {"$ref": "#/$defs/utc"},
        },
    ),
    "files": array({"$ref": "#/$defs/file"}),
    "policy": record(
        {
            "mode": choice(m.Mode),
            "deadline_s": integer(0, b.MAX_DEADLINE_S),
            "yanked": choice(m.YankPolicy),
            "lock": choice(m.LockPolicy),
            "verify_content": BOOLEAN,
        }
    ),
    "build": record(
        {
            "adapter": text(b.ADAPTER),
            "status": choice(m.StageStatus),
            "skipped": integer(),
            "files": {"$ref": "#/$defs/files"},
        },
        {"reason": CODE, "collected_at": {"$ref": "#/$defs/utc"}},
    ),
    "observation": record(
        {
            "outcome": choice(m.ObservationOutcome),
            "offset_ms": integer(),
            "duration_ms": integer(),
            "attempts": integer(1),
            "freshness": record(
                {"status": choice(m.FreshnessStatus)},
                {"age_s": integer(), "last_serial": integer()},
            ),
        },
        {
            "reason": CODE,
            "observed_at": {"$ref": "#/$defs/utc"},
            "files": {"$ref": "#/$defs/files"},
        },
    ),
    "registry": record(
        {
            "adapter": text(b.ADAPTER),
            "base_offset_ms": integer(),
            "interrupted": BOOLEAN,
            "observations": array({"$ref": "#/$defs/observation"}, MAX_OBSERVATIONS, 1),
        },
        {"started_at": {"$ref": "#/$defs/utc"}},
    ),
    "lock": record(
        {
            "adapter": text(b.ADAPTER),
            "status": choice(m.StageStatus),
            "filters": unique(CODE),
            "files": {"$ref": "#/$defs/files"},
            "excluded": unique(FILENAME),
        },
        {
            "format_version": text(b.FORMAT_VERSION),
            "reason": CODE,
            "read_at": {"$ref": "#/$defs/utc"},
            "requires_python": text(n.SPECIFIER),
        },
    ),
}


def evidence_header(schema: str) -> Schema:
    return {
        "schema": {"const": schema},
        "schema_version": {"const": 1},
        "origin": choice(m.Origin),
        "project": text(n.PROJECT),
        "version": text(n.VERSION),
    }


TOOL_VERSION = {"tool_version": text(b.TOOL)}

INVENTORY = record(
    evidence_header("wheeltrace.inventory") | {"build": {"$ref": "#/$defs/build"}}, TOOL_VERSION
)
REGISTRY = record(
    evidence_header("wheeltrace.registry") | {"registry": {"$ref": "#/$defs/registry"}},
    TOOL_VERSION,
)
EVIDENCE = record(
    evidence_header("wheeltrace.evidence")
    | {
        "policy": {"$ref": "#/$defs/policy"},
        "requirements": record(
            {
                "files": unique(FILENAME),
                "targets": array(
                    record({"id": text(b.TARGET_ID), "python": text(b.PYTHON), "tags": unique(TAG)})
                ),
            }
        ),
    },
    TOOL_VERSION
    | {
        "redaction": record({"withheld_fields": unique(CODE), "withheld_checks": unique(CODE)}),
        "build": {"$ref": "#/$defs/build"},
        "registry": {"$ref": "#/$defs/registry"},
        "lock": {"$ref": "#/$defs/lock"},
    },
)
STRING = {"type": "string"}
IDS = {"type": "array", "items": STRING}
REPORT = record(
    evidence_header("wheeltrace.report")
    | {
        "redacted": BOOLEAN,
        "outcome": {"enum": ["pass", "gap", "inconclusive"]},
        "exit_code": {"enum": [0, 1, 2]},
        "policy": {"$ref": "#/$defs/policy"},
        "as_of": nullable(
            record(
                {
                    "observation": integer(),
                    "elapsed_ms": integer(),
                    "observed_at": nullable({"$ref": "#/$defs/utc"}),
                }
            )
        ),
        "checks": record(
            {
                axis.value: record({"state": choice(m.State), "outcome": choice(m.Outcome)})
                for axis in m.Axis
            }
        ),
        "missing": IDS,
        "findings": array(
            record(
                {
                    "code": {"enum": sorted(CATALOGUE)},
                    "axis": choice(m.Axis),
                    "severity": choice(m.Severity),
                    "ids": IDS,
                    "observations": array(integer()),
                    "reason": nullable(STRING),
                    "summary": STRING,
                    "basis": STRING,
                    "limit": STRING,
                    "next_check": STRING,
                }
            )
        ),
        "timeline": {
            "type": "array",
            "items": record(
                {
                    "observation": integer(),
                    "elapsed_ms": integer(),
                    "event": {
                        "enum": [
                            "first_listed",
                            "relisted",
                            "disappeared",
                            "changed",
                            "release_unobserved",
                            "lookup_failed",
                            "lookup_discounted",
                        ]
                    },
                    "ids": IDS,
                    "reason": nullable(STRING),
                }
            ),
        },
        "compact": nullable(record({"publisher": STRING, "missing": IDS, "consumer": STRING})),
    }
)
_ID_LIST = unique(text(ID))
COMPACT = record(
    {
        "v": {"const": 1},
        "origin": {"const": "synthetic"},
        "expected": unique(text(ID), low=1),
        "built": _ID_LIST,
        "registry": _ID_LIST,
        "elapsed_s": integer(high=10**12),
        "deadline_s": integer(high=10**12),
    },
    {"lock": _ID_LIST, "lock_policy": {"const": "all"}},
) | {"dependentRequired": {"lock": ["lock_policy"], "lock_policy": ["lock"]}}
CONFIG = record(
    {"schema": {"const": 1}, "project": text(n.PROJECT), "version": text(n.VERSION)},
    {
        "deadline_s": integer(0, b.MAX_DEADLINE_S),
        "expected": unique(FILENAME),
        "policy": record(
            {},
            {
                "yanked": choice(m.YankPolicy),
                "lock": choice(m.LockPolicy),
                "verify_content": BOOLEAN,
            },
        ),
        "targets": array(
            record(
                {"id": text(b.TARGET_ID), "python": text(b.PYTHON)},
                {
                    "platform": {"type": "string", "maxLength": 64},
                    "free_threaded": BOOLEAN,
                    "tags": unique(text(b.TAG)),
                    "tags_file": {"type": "string", "minLength": 1},
                },
            ),
            1000,
        ),
    },
)

SCHEMAS = {
    "config": (CONFIG, "WheelTrace manifest (wheeltrace.toml)"),
    "inventory": (INVENTORY, "WheelTrace build inventory"),
    "registry": (REGISTRY, "WheelTrace registry snapshot"),
    "evidence": (EVIDENCE, "WheelTrace evidence bundle"),
    "report": (REPORT, "WheelTrace report"),
    "compact": (COMPACT, "WheelTrace compact synthetic replay input"),
}


def documents() -> dict[str, str]:
    result = {}
    for name, (schema, title) in SCHEMAS.items():
        body = json.dumps(schema)
        needed: Schema = {}
        while found := {d for d in DEFS if f'#/$defs/{d}"' in body} - needed.keys():
            needed |= {d: DEFS[d] for d in found}
            body += json.dumps(needed)
        document = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"urn:wheeltrace:schema:{name}:1",
            "title": title,
            **schema,
        }
        if needed:
            document["$defs"] = {key: DEFS[key] for key in DEFS if key in needed}
        result[f"{name}.schema.json"] = json.dumps(document, indent=2) + "\n"
    return result


if __name__ == "__main__":
    for name, content in documents().items():
        (FOLDER / name).write_text(content, encoding="utf-8", newline="\n")
