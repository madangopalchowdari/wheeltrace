"""Load saved evidence and recompute its verdict without contacting anything."""

from __future__ import annotations

from dataclasses import dataclass

from wheeltrace.domain.models import EvidenceBundle
from wheeltrace.formats.bundles import PartialEvidence, is_document, parse_document
from wheeltrace.formats.compact import parse_compact
from wheeltrace.formats.strict import EvidenceError, decode_json


@dataclass(frozen=True, slots=True)
class Loaded:
    bundle: EvidenceBundle
    compact: bool


class InvalidCompact(EvidenceError):
    """The document is not a full bundle and breaks the compact contract."""


def load(data: bytes) -> Loaded:
    """Read a full bundle or a compact document.

    Input that is not recognizably a full document fails as compact, because the compact
    contract defines an exact answer for invalid evidence.
    """
    try:
        document = decode_json(data)
    except EvidenceError as problem:
        raise InvalidCompact(problem.code, problem.path, problem.hint) from None
    if not is_document(document):
        try:
            return Loaded(parse_compact(document), compact=True)
        except EvidenceError as problem:
            raise InvalidCompact(problem.code, problem.path, problem.hint) from None
    parsed = parse_document(document)
    if isinstance(parsed, PartialEvidence):
        raise EvidenceError("not_a_bundle", "$.schema", "run wheeltrace check with --save first")
    return Loaded(parsed, compact=False)


def load_bundle(data: bytes) -> EvidenceBundle:
    """Public API: decode and validate evidence of either kind."""
    return load(data).bundle


def load_comparable(data: bytes) -> EvidenceBundle:
    """Read anything that diff accepts: a bundle, an inventory or a registry snapshot."""
    document = decode_json(data)
    if not is_document(document):
        return parse_compact(document)
    parsed = parse_document(document)
    return parsed.as_bundle() if isinstance(parsed, PartialEvidence) else parsed
