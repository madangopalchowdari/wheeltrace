"""The frozen compact replay contract. See docs/reference/compact.md.

A compact document becomes an ordinary synthetic bundle, so it exercises the same engine
as recorded evidence. It can never become recorded evidence.
"""

from __future__ import annotations

import re
from enum import StrEnum

from wheeltrace.domain.models import (
    BuildEvidence,
    CompactDecision,
    EvidenceBundle,
    FileRecord,
    LockEvidence,
    LockPolicy,
    Observation,
    ObservationOutcome,
    Origin,
    Policy,
    RegistryEvidence,
    Requirements,
    StageStatus,
    Subject,
)
from wheeltrace.formats.strict import EvidenceError, Fields, encode_json

ID = re.compile(r"[A-Z][A-Z0-9_]{0,63}")


class _CompactLockPolicy(StrEnum):
    ALL = "all"


class _CompactOrigin(StrEnum):
    SYNTHETIC = "synthetic"


def parse_compact(document: object) -> EvidenceBundle:
    fields = Fields(document)
    fields.integer("v", 1, 1)
    fields.choice("origin", _CompactOrigin)
    expected = fields.texts("expected", ID)
    if not expected:
        raise EvidenceError("empty_list", "$.expected")
    built = fields.texts("built", ID)
    registry = fields.texts("registry", ID)
    locked = None
    if fields.has("lock") or fields.has("lock_policy"):
        locked = fields.texts("lock", ID)
        fields.choice("lock_policy", _CompactLockPolicy)
    elapsed_s = fields.integer("elapsed_s", high=10**12)
    deadline_s = fields.integer("deadline_s", high=10**12)
    fields.finish()

    listed = Observation(
        ObservationOutcome.LISTED, offset_ms=elapsed_s * 1000, files=_files(registry)
    )
    return EvidenceBundle(
        subject=Subject("synthetic", "1"),
        origin=Origin.SYNTHETIC,
        policy=Policy(deadline_s=deadline_s, lock=LockPolicy.ALL),
        requirements=Requirements(files=expected),
        build=BuildEvidence(StageStatus.COMPLETE, _files(built), adapter="compact/1"),
        registry=RegistryEvidence((listed,), adapter="compact/1"),
        lock=None
        if locked is None
        else LockEvidence(StageStatus.COMPLETE, "compact/1", files=_files(locked)),
    )


def _files(ids: tuple[str, ...]) -> tuple[FileRecord, ...]:
    return tuple(FileRecord(identifier) for identifier in ids)


def dump_decision(decision: CompactDecision) -> str:
    return encode_json(
        {
            "publisher": decision.publisher,
            "missing": list(decision.missing),
            "consumer": decision.consumer,
        }
    )
