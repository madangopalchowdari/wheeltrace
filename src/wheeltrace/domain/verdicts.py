"""evaluate(): turn an evidence bundle into a report.

A *need* is one promised or requested item: an exact file or a declared target. At every
stage (built, listed, locked) a need is met by a set of files. That single idea lets one
set of rules serve the compact contract, exact-file mode and target mode.

Rules that must survive any refactoring:

* A failed or doubtful lookup never proves that a file is missing.
* An inconclusive requested check outranks a confirmed gap in the exit code, but the
  confirmed findings stay in the report.
* Nothing here reads a clock. Elapsed time comes only from the evidence.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from wheeltrace.domain.compatibility import PythonMatch, python_match, tag_matches
from wheeltrace.domain.models import (
    UNKNOWN_DECISION,
    AsOf,
    Axis,
    AxisResult,
    CompactDecision,
    EvidenceBundle,
    FileKind,
    FileRecord,
    Finding,
    LockPolicy,
    Mode,
    ObservationOutcome,
    Outcome,
    Report,
    Severity,
    StageStatus,
    State,
    Target,
    TimelineEvent,
    YankPolicy,
)

Files = dict[str, FileRecord]

_GAPS = frozenset(
    {
        State.BUILD_GAP,
        State.UNSEEN,
        State.ABSENT,
        State.UNOBSERVED,
        State.YANKED,
        State.MISMATCH,
        State.SOURCE_ONLY,
        State.UNCOVERED,
        State.LOCK_GAP,
        State.EXCLUDED,
    }
)
_INCONCLUSIVE = frozenset({State.UNKNOWN, State.CONFLICTED, State.PENDING})
_NEUTRAL = frozenset({State.UNASSESSED, State.DEFERRED})


def outcome_of(state: State) -> Outcome:
    if state in _INCONCLUSIVE:
        return Outcome.INCONCLUSIVE
    if state in _GAPS:
        return Outcome.GAP
    return Outcome.NEUTRAL if state in _NEUTRAL else Outcome.PASS


@dataclass(frozen=True, slots=True)
class _Need:
    id: str
    target: Target | None = None

    def met_by(self, files: Files) -> list[FileRecord]:
        if self.target is None:
            record = files.get(self.id)
            return [] if record is None else [record]
        return tag_matches(self.target, files.values())


@dataclass(frozen=True, slots=True)
class _Seen:
    """One usable observation, with elapsed time corrected for the age of a cached copy."""

    index: int
    elapsed_ms: int
    files: Files
    unobserved: bool


@dataclass(slots=True)
class _Context:
    bundle: EvidenceBundle
    needs: tuple[_Need, ...]
    seen: tuple[_Seen, ...]
    last_attempt_ms: int
    findings: list[Finding]

    @property
    def latest(self) -> _Seen | None:
        return self.seen[-1] if self.seen else None

    @property
    def deadline_ms(self) -> int:
        return self.bundle.policy.deadline_s * 1000

    @property
    def publisher_mode(self) -> bool:
        return self.bundle.policy.mode is Mode.PUBLISHER

    def add(
        self,
        code: str,
        axis: Axis,
        severity: Severity,
        ids: Iterable[str] = (),
        observations: Iterable[int] = (),
        reason: str | None = None,
    ) -> None:
        self.findings.append(
            Finding(code, axis, severity, tuple(sorted(ids)), tuple(observations), reason)
        )


def evaluate(bundle: EvidenceBundle) -> Report:
    """Decide every requested check. Pure: equal bundles always give equal reports."""
    context = _context(bundle)
    unbuilt = _unbuilt(context)
    listing, unlisted = _listing(context, unbuilt)
    publisher, missing = _publisher(context, listing, unlisted, unbuilt)
    availability = _availability(context, listing, unlisted)
    states = {
        Axis.PUBLISHER: publisher,
        Axis.AVAILABILITY: availability,
        Axis.CONTENT: _content(context),
        Axis.COMPATIBILITY: _compatibility(context, listing),
        Axis.CONSUMER: _consumer(context, publisher, unlisted),
    }
    timeline = _timeline(context)
    _notes(context, unlisted)

    axes = tuple(AxisResult(axis, state, outcome_of(state)) for axis, state in states.items())
    outcomes = {result.outcome for result in axes}
    if Outcome.INCONCLUSIVE in outcomes:
        outcome, exit_code = Outcome.INCONCLUSIVE, 2
    elif Outcome.GAP in outcomes:
        outcome, exit_code = Outcome.GAP, 1
    else:
        outcome, exit_code = Outcome.PASS, 0

    latest = context.latest
    as_of = None
    if latest is not None and bundle.registry is not None:
        observed_at = bundle.registry.observations[latest.index].observed_at
        as_of = AsOf(latest.index, latest.elapsed_ms, observed_at)
    return Report(
        subject=bundle.subject,
        origin=bundle.origin,
        redacted=bundle.redaction is not None,
        policy=bundle.policy,
        outcome=outcome,
        exit_code=exit_code,
        axes=axes,
        missing=missing,
        findings=tuple(sorted(context.findings, key=_finding_order)),
        timeline=timeline,
        as_of=as_of,
        compact=_compact(publisher, missing, states[Axis.CONSUMER]),
    )


def _finding_order(finding: Finding) -> tuple[int, int, str, tuple[str, ...]]:
    # Upstream first: fixing a build gap comes before thinking about a lock.
    severity = 1 if finding.severity is Severity.NOTE else 0
    return severity, list(Axis).index(finding.axis), finding.code, finding.ids


def _context(bundle: EvidenceBundle) -> _Context:
    needs = [_Need(name) for name in bundle.requirements.files]
    findings: list[Finding] = []
    context = _Context(bundle, (), (), 0, findings)
    incomplete = [target.id for target in bundle.requirements.targets if not target.tags]
    if incomplete:
        context.add(
            "TARGET_PROFILE_INCOMPLETE", Axis.COMPATIBILITY, Severity.INCONCLUSIVE, incomplete
        )
    needs += [_Need(target.id, target) for target in bundle.requirements.targets if target.tags]
    context.needs = tuple(needs)

    registry = bundle.registry
    if registry is not None:
        seen = []
        for index, observation in enumerate(registry.observations):
            started = registry.base_offset_ms + observation.offset_ms
            context.last_attempt_ms = max(context.last_attempt_ms, started)
            if observation.usable:
                age_ms = (observation.freshness.age_s or 0) * 1000
                seen.append(
                    _Seen(
                        index,
                        max(started - age_ms, 0),
                        {record.filename: record for record in observation.files},
                        observation.outcome is ObservationOutcome.UNOBSERVED,
                    )
                )
        context.seen = tuple(seen)
    return context


def _unbuilt(context: _Context) -> tuple[_Need, ...]:
    """Needs that a complete inventory shows were not built. Empty when that is unknown."""
    build = context.bundle.build
    if not context.publisher_mode or build is None or build.status is not StageStatus.COMPLETE:
        return ()
    files = {record.filename: record for record in build.files}
    return tuple(need for need in context.needs if not need.met_by(files))


def _listing(context: _Context, unbuilt: tuple[_Need, ...]) -> tuple[State, tuple[str, ...]]:
    """Listing state shared by the publisher and availability axes, with its finding."""
    axis = Axis.PUBLISHER if context.publisher_mode else Axis.AVAILABILITY
    latest = context.latest
    if context.bundle.registry is None:
        context.add("REGISTRY_MISSING", axis, Severity.INCONCLUSIVE)
        return State.UNKNOWN, ()
    if latest is None:
        context.add(
            "REGISTRY_UNUSABLE",
            axis,
            Severity.INCONCLUSIVE,
            observations=range(len(context.bundle.registry.observations)),
        )
        return State.UNKNOWN, ()
    if not context.needs:  # only incomplete targets: "nothing missing" would be vacuous
        return State.UNKNOWN, ()

    missing = tuple(sorted(need.id for need in context.needs if not need.met_by(latest.files)))
    if not missing:
        return State.LISTED, ()
    if latest.unobserved:
        context.add("RELEASE_UNOBSERVED", axis, Severity.NOTE, observations=[latest.index])
    if not context.publisher_mode:
        # A consumer was promised nothing, so the deadline does not apply to them.
        context.add("ABSENT", axis, Severity.GAP, missing, [latest.index])
        return (State.UNOBSERVED if latest.unobserved else State.ABSENT), missing
    if set(missing) <= {need.id for need in unbuilt}:
        return State.DEFERRED, missing  # what was never built cannot be late
    if latest.elapsed_ms >= context.deadline_ms:
        context.add("UNSEEN_AT_DEADLINE", axis, Severity.GAP, missing, [latest.index])
        return State.UNSEEN, missing
    if context.last_attempt_ms < context.deadline_ms:
        context.add("PENDING", axis, Severity.INCONCLUSIVE, missing, [latest.index])
        return State.PENDING, missing
    context.add("DEADLINE_UNOBSERVED", axis, Severity.INCONCLUSIVE, missing, [latest.index])
    return State.UNKNOWN, missing


def _publisher(
    context: _Context,
    listing: State,
    unlisted: tuple[str, ...],
    unbuilt: tuple[_Need, ...],
) -> tuple[State, tuple[str, ...]]:
    if not context.publisher_mode:
        return State.UNASSESSED, unlisted
    build = context.bundle.build
    if build is None:
        context.add("BUILD_MISSING", Axis.PUBLISHER, Severity.INCONCLUSIVE)
        return State.UNKNOWN, unlisted
    if build.status is not StageStatus.COMPLETE:
        context.add("BUILD_INCOMPLETE", Axis.PUBLISHER, Severity.INCONCLUSIVE, reason=build.reason)
        return State.UNKNOWN, unlisted
    if not unbuilt:
        return listing, unlisted

    latest = context.latest
    contradicted = [need.id for need in unbuilt if latest and need.met_by(latest.files)]
    if latest and contradicted:
        context.add(
            "LISTED_NOT_BUILT", Axis.PUBLISHER, Severity.INCONCLUSIVE, contradicted, [latest.index]
        )
        return State.CONFLICTED, unlisted
    missing = tuple(sorted(need.id for need in unbuilt))
    context.add("BUILD_GAP", Axis.PUBLISHER, Severity.GAP, missing)
    return State.BUILD_GAP, missing


def _availability(context: _Context, listing: State, unlisted: tuple[str, ...]) -> State:
    latest = context.latest
    yanked = []
    if latest is not None:
        for need in context.needs:
            records = need.met_by(latest.files)
            if records and all(record.yanked for record in records):
                yanked.append(need.id)
    if latest is not None and yanked:
        allowed = context.bundle.policy.yanked is YankPolicy.ALLOW
        context.add(
            "YANKED_ALLOWED" if allowed else "YANKED",
            Axis.AVAILABILITY,
            Severity.NOTE if allowed else Severity.GAP,
            yanked,
            [latest.index],
        )
        if not allowed and not unlisted:
            return State.YANKED
    if listing is State.UNSEEN:
        return State.UNOBSERVED if latest is not None and latest.unobserved else State.ABSENT
    return listing


def _content(context: _Context) -> State:
    if not context.bundle.policy.verify_content:
        return State.UNASSESSED
    latest = context.latest
    if latest is None:
        return State.UNKNOWN
    baselines = [
        {record.filename: record for record in stage.files}
        for stage in (context.bundle.build, context.bundle.lock)
        if stage is not None
    ]
    mismatched: set[str] = set()
    conflicted: set[str] = set()
    unverified: set[str] = set()
    compared = False
    for need in context.needs:
        listed = need.met_by(latest.files)
        pairs = [
            (record, baseline[record.filename])
            for record in listed
            for baseline in baselines
            if record.filename in baseline
        ]
        if listed and not pairs:
            unverified.add(need.id)
        for remote, local in pairs:
            compared = True
            sizes_differ = None not in (remote.size, local.size) and remote.size != local.size
            if remote.sha256 is None or local.sha256 is None:
                (mismatched if sizes_differ else unverified).add(remote.filename)
            elif remote.sha256 != local.sha256:
                mismatched.add(remote.filename)
            elif sizes_differ:
                conflicted.add(remote.filename)

    at = [latest.index]
    if mismatched:
        context.add("CONTENT_MISMATCH", Axis.CONTENT, Severity.GAP, mismatched, at)
    if conflicted:
        context.add("CONTENT_CONFLICT", Axis.CONTENT, Severity.INCONCLUSIVE, conflicted, at)
    if unverified:
        context.add("CONTENT_UNVERIFIED", Axis.CONTENT, Severity.INCONCLUSIVE, unverified, at)
    if conflicted:
        return State.CONFLICTED
    if unverified:
        return State.UNKNOWN
    if mismatched:
        return State.MISMATCH
    return State.VERIFIED if compared else State.DEFERRED


def _compatibility(context: _Context, listing: State) -> State:
    if not context.bundle.requirements.targets:
        return State.UNASSESSED
    latest = context.latest
    if latest is None:
        return State.UNKNOWN
    has_sdist = any(record.kind is FileKind.SDIST for record in latest.files.values())
    uncovered: list[str] = []
    source_only: list[str] = []
    undecided: list[str] = []
    for need in context.needs:
        if need.target is None:
            continue
        python = need.target.python
        answers = {python_match(r.requires_python, python) for r in need.met_by(latest.files)}
        if PythonMatch.YES in answers:
            continue
        if PythonMatch.UNDECIDED in answers:
            undecided.append(need.id)
        else:
            (source_only if has_sdist else uncovered).append(need.id)

    if (uncovered or source_only) and listing in (State.PENDING, State.DEFERRED):
        # More wheels may still arrive, or were never built. The publisher state says which.
        return State.DEFERRED
    at = [latest.index]
    if uncovered:
        context.add("TARGET_UNCOVERED", Axis.COMPATIBILITY, Severity.GAP, uncovered, at)
    if source_only:
        context.add("TARGET_SOURCE_ONLY", Axis.COMPATIBILITY, Severity.GAP, source_only, at)
    if undecided:
        context.add("TARGET_UNDECIDED", Axis.COMPATIBILITY, Severity.INCONCLUSIVE, undecided, at)
    incomplete = any(not target.tags for target in context.bundle.requirements.targets)
    if undecided or incomplete:
        return State.UNKNOWN
    if uncovered:
        return State.UNCOVERED
    return State.SOURCE_ONLY if source_only else State.COMPATIBLE


def _consumer(context: _Context, publisher: State, unlisted: tuple[str, ...]) -> State:
    lock = context.bundle.lock
    if lock is None:
        return State.UNASSESSED
    axis = Axis.CONSUMER
    if lock.status is not StageStatus.COMPLETE:
        context.add("LOCK_UNSUPPORTED", axis, Severity.INCONCLUSIVE, reason=lock.reason)
        return State.UNKNOWN
    latest = context.latest
    if latest is None:
        return State.UNKNOWN

    locked = {record.filename: record for record in lock.files}
    at = [latest.index]
    foreign = locked.keys() - latest.files.keys()
    if foreign:
        context.add("LOCK_NOT_LISTED", axis, Severity.INCONCLUSIVE, foreign, at)
        return State.CONFLICTED
    disagreeing = [
        name
        for name, record in locked.items()
        if None not in (record.sha256, latest.files[name].sha256)
        and record.sha256 != latest.files[name].sha256
    ]
    if disagreeing:
        context.add("LOCK_DIGEST_CONFLICT", axis, Severity.INCONCLUSIVE, disagreeing, at)
        return State.CONFLICTED
    if not context.needs:
        return State.UNKNOWN
    if unlisted or (context.publisher_mode and publisher is not State.LISTED):
        return State.DEFERRED

    omitted = [need for need in context.needs if not need.met_by(locked)]
    if not omitted:
        return State.COVERED
    ruled_out = set(lock.excluded)
    excluded = {
        need.id
        for need in omitted
        if all(record.filename in ruled_out for record in need.met_by(latest.files))
    }
    unexplained = {need.id for need in omitted} - excluded
    # A deliberate omission is acceptable for a listed file. It is never acceptable for a
    # declared target, because the user asked about that very environment, or when it would
    # leave the lock covering nothing.
    accepted: set[str] = set()
    if context.bundle.policy.lock is LockPolicy.SCOPED and len(excluded) < len(context.needs):
        accepted = {need.id for need in omitted if need.target is None} & excluded
    for ids, severity in ((excluded - accepted, Severity.GAP), (accepted, Severity.NOTE)):
        if ids:
            context.add("LOCK_EXCLUDED", axis, severity, ids, at, "requires_python")
    if unexplained and lock.filters:
        reason = "+".join(lock.filters)
        context.add("LOCK_FILTER_UNDECIDED", axis, Severity.INCONCLUSIVE, unexplained, at, reason)
        return State.UNKNOWN
    if unexplained:
        context.add("LOCK_GAP", axis, Severity.GAP, unexplained, at)
        return State.LOCK_GAP
    return State.EXCLUDED if excluded - accepted else State.COVERED


def _variant_key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).casefold()


def _notes(context: _Context, unlisted: tuple[str, ...]) -> None:
    """Context that never changes a verdict."""
    bundle = context.bundle
    files_only = bool(bundle.requirements.files) and not bundle.requirements.targets
    promised = set(bundle.requirements.files)
    latest = context.latest
    if bundle.build is not None and files_only:
        extra = {record.filename for record in bundle.build.files} - promised
        if extra:
            context.add("UNPROMISED_BUILT", Axis.PUBLISHER, Severity.NOTE, extra)
    if latest is not None and files_only:
        unexpected = latest.files.keys() - promised
        if unexpected:
            context.add(
                "UNEXPECTED_LISTED", Axis.AVAILABILITY, Severity.NOTE, unexpected, [latest.index]
            )
        variants = {_variant_key(name) for name in unexpected}
        near = [name for name in unlisted if _variant_key(name) in variants]
        if near:
            context.add("NAME_VARIANT", Axis.AVAILABILITY, Severity.NOTE, near, [latest.index])
    if context.publisher_mode:
        late: dict[int, list[str]] = {}
        for need in context.needs:
            absent_at_deadline = False
            for seen in context.seen:
                if need.met_by(seen.files):
                    if absent_at_deadline:
                        late.setdefault(seen.index, []).append(need.id)
                    break
                absent_at_deadline |= seen.elapsed_ms >= context.deadline_ms
        for index, ids in late.items():
            context.add("FIRST_SEEN_AFTER_DEADLINE", Axis.PUBLISHER, Severity.NOTE, ids, [index])


def _timeline(context: _Context) -> tuple[TimelineEvent, ...]:
    registry = context.bundle.registry
    if registry is None:
        return ()
    events: list[TimelineEvent] = []
    usable = {seen.index: seen for seen in context.seen}
    previous: Files = {}
    known: set[str] = set()
    failed: list[int] = []
    discounted: list[int] = []

    def emit(index: int, elapsed: int, kind: str, ids: Iterable[str] = ()) -> None:
        ordered = tuple(sorted(ids))
        if ordered:
            events.append(TimelineEvent(index, elapsed, kind, ordered))

    for index, observation in enumerate(registry.observations):
        elapsed = registry.base_offset_ms + observation.offset_ms
        seen = usable.get(index)
        if seen is None:
            is_failure = observation.outcome is ObservationOutcome.FAILED
            (failed if is_failure else discounted).append(index)
            kind = "lookup_failed" if is_failure else "lookup_discounted"
            reason = observation.reason if is_failure else observation.freshness.status.value
            events.append(TimelineEvent(index, elapsed, kind, (), reason))
            continue
        if seen.unobserved:
            events.append(TimelineEvent(index, elapsed, "release_unobserved"))
        emit(index, elapsed, "first_listed", seen.files.keys() - known)
        emit(index, elapsed, "relisted", (seen.files.keys() & known) - previous.keys())
        gone = previous.keys() - seen.files.keys()
        emit(index, elapsed, "disappeared", gone)
        if gone:
            context.add("FILE_DISAPPEARED", Axis.AVAILABILITY, Severity.NOTE, gone, [index])
        changed = [
            name
            for name in seen.files.keys() & previous.keys()
            if _differs(seen.files[name], previous[name])
        ]
        emit(index, elapsed, "changed", changed)
        if changed:
            context.add("FILE_CHANGED", Axis.AVAILABILITY, Severity.NOTE, changed, [index])
        known |= seen.files.keys()
        previous = seen.files
    if failed:
        context.add("OBSERVATION_FAILED", Axis.AVAILABILITY, Severity.NOTE, (), failed)
    if discounted:
        context.add("OBSERVATION_DISCOUNTED", Axis.AVAILABILITY, Severity.NOTE, (), discounted)
    return tuple(events)


COMPARED_FIELDS: Sequence[Callable[[FileRecord], object]] = (
    lambda record: record.size,
    lambda record: record.sha256,
    lambda record: record.yanked,
    lambda record: record.requires_python,
)


def _differs(left: FileRecord, right: FileRecord) -> bool:
    return any(read(left) != read(right) for read in COMPARED_FIELDS)


_COMPACT_EXIT = {
    (State.BUILD_GAP, State.DEFERRED): 1,
    (State.PENDING, State.DEFERRED): 2,
    (State.UNSEEN, State.DEFERRED): 1,
    (State.LISTED, State.UNASSESSED): 0,
    (State.LISTED, State.LOCK_GAP): 1,
    (State.LISTED, State.COVERED): 0,
}


def _compact(publisher: State, missing: tuple[str, ...], consumer: State) -> CompactDecision | None:
    """Project onto the frozen compact contract. Lossy: see docs/reference/compact.md."""
    if publisher is State.UNASSESSED:
        return None
    if publisher in (State.BUILD_GAP, State.PENDING, State.UNSEEN) and consumer in (
        State.UNASSESSED,
        State.DEFERRED,
    ):
        # With no lock the contract still says deferred here, not unassessed.
        consumer = State.DEFERRED
    exit_code = _COMPACT_EXIT.get((publisher, consumer))
    if exit_code is None:
        return UNKNOWN_DECISION
    return CompactDecision(publisher.value, missing, consumer.value, exit_code)
