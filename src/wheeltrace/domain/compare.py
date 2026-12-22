"""compare(): report what changed between two bundles about the same release."""

from __future__ import annotations

from wheeltrace.domain.models import Diff, EvidenceBundle, FileRecord, StageDiff, StageStatus
from wheeltrace.domain.verdicts import _differs, evaluate


def compare(before: EvidenceBundle, after: EvidenceBundle) -> Diff:
    """Compare stage by stage. A stage missing usable evidence on either side is unassessed."""
    if before.redaction is not None or after.redaction is not None:
        # Each export numbers its files independently, so equal labels mean nothing.
        return Diff(comparable=False, reason="redacted")
    if before.subject != after.subject:
        return Diff(comparable=False, reason="different_release")
    if before.origin is not after.origin:
        return Diff(comparable=False, reason="different_origin")
    has_needs = all(b.requirements.files or b.requirements.targets for b in (before, after))
    return Diff(
        comparable=True,
        subject=after.subject,
        stages=(
            _stage("build", _built(before), _built(after)),
            _stage("registry", _listed(before), _listed(after)),
            _stage("lock", _locked(before), _locked(after)),
        ),
        outcome_before=evaluate(before).outcome if has_needs else None,
        outcome_after=evaluate(after).outcome if has_needs else None,
    )


_Stage = dict[str, FileRecord] | None


def _index(files: tuple[FileRecord, ...]) -> dict[str, FileRecord]:
    return {record.filename: record for record in files}


def _built(bundle: EvidenceBundle) -> _Stage:
    build = bundle.build
    return _index(build.files) if build and build.status is StageStatus.COMPLETE else None


def _listed(bundle: EvidenceBundle) -> _Stage:
    usable = [o for o in (bundle.registry.observations if bundle.registry else ()) if o.usable]
    return _index(usable[-1].files) if usable else None


def _locked(bundle: EvidenceBundle) -> _Stage:
    lock = bundle.lock
    return _index(lock.files) if lock and lock.status is StageStatus.COMPLETE else None


def _stage(name: str, before: _Stage, after: _Stage) -> StageDiff:
    if before is None or after is None:
        sides = [side for side, value in (("before", before), ("after", after)) if value is None]
        return StageDiff(name, assessed=False, reason="no_usable_evidence_" + "_and_".join(sides))
    gained = tuple(sorted(after.keys() - before.keys()))
    is_registry = name == "registry"
    return StageDiff(
        stage=name,
        assessed=True,
        added=() if is_registry else gained,
        # An observation shows when a file was seen, not when it was uploaded.
        newly_observed=gained if is_registry else (),
        missing=tuple(sorted(before.keys() - after.keys())),
        changed=tuple(
            sorted(k for k in before.keys() & after.keys() if _differs(before[k], after[k]))
        ),
    )
