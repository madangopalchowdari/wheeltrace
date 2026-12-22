"""Immutable evidence and report types.

Three layers stay separate: *evidence* (what an adapter observed), *policy* (what the user
asked for) and the *report* (what follows from both). Only the first two are ever saved as
input, so a verdict can always be recomputed from them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Origin(StrEnum):
    """Where evidence came from. Synthetic evidence is never promoted to recorded."""

    SYNTHETIC = "synthetic"
    RECORDED = "recorded"


class Mode(StrEnum):
    PUBLISHER = "publisher"
    CONSUMER = "consumer"


class StageStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"
    UNSUPPORTED = "unsupported"


class FileKind(StrEnum):
    WHEEL = "wheel"
    SDIST = "sdist"
    OTHER = "other"


class ObservationOutcome(StrEnum):
    """LISTED may carry zero files: an observed empty list is not a failed lookup."""

    LISTED = "listed"
    UNOBSERVED = "unobserved"
    FAILED = "failed"


class FreshnessStatus(StrEnum):
    UNSTATED = "unstated"
    CACHED = "cached"
    REVALIDATED = "revalidated"
    # The two below disqualify an observation from supporting any conclusion.
    STALE = "stale"
    AMBIGUOUS = "ambiguous"


class YankPolicy(StrEnum):
    FAIL = "fail"
    ALLOW = "allow"


class LockPolicy(StrEnum):
    """SCOPED accepts omitted files that the lock's own scope rules out. ALL accepts none.

    Neither accepts a declared target that the lock rules out.
    """

    ALL = "all"
    SCOPED = "scoped"


@dataclass(frozen=True, slots=True)
class Subject:
    project: str
    version: str


@dataclass(frozen=True, slots=True)
class FileRecord:
    """One distribution file. Identity is the exact, case-sensitive filename."""

    filename: str
    kind: FileKind = FileKind.OTHER
    size: int | None = None
    sha256: str | None = None
    requires_python: str | None = None
    yanked: bool = False
    tags: tuple[str, ...] = ()
    uploaded_at: str | None = None


@dataclass(frozen=True, slots=True)
class Target:
    """A declared install environment. Empty tags mean the profile could not be built."""

    id: str
    python: str
    tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Requirements:
    files: tuple[str, ...] = ()
    targets: tuple[Target, ...] = ()


@dataclass(frozen=True, slots=True)
class Policy:
    mode: Mode = Mode.PUBLISHER
    deadline_s: int = 300
    yanked: YankPolicy = YankPolicy.FAIL
    lock: LockPolicy = LockPolicy.SCOPED
    verify_content: bool = False


@dataclass(frozen=True, slots=True)
class BuildEvidence:
    status: StageStatus
    files: tuple[FileRecord, ...] = ()
    reason: str | None = None
    skipped: int = 0
    collected_at: str | None = None
    adapter: str = "dist/1"


@dataclass(frozen=True, slots=True)
class Freshness:
    status: FreshnessStatus = FreshnessStatus.UNSTATED
    age_s: int | None = None
    last_serial: int | None = None


@dataclass(frozen=True, slots=True)
class Observation:
    """One registry lookup. offset_ms is monotonic time since the snapshot started."""

    outcome: ObservationOutcome
    offset_ms: int = 0
    duration_ms: int = 0
    observed_at: str | None = None
    reason: str | None = None
    attempts: int = 1
    freshness: Freshness = field(default_factory=Freshness)
    files: tuple[FileRecord, ...] = ()

    @property
    def usable(self) -> bool:
        return self.outcome is not ObservationOutcome.FAILED and self.freshness.status not in (
            FreshnessStatus.STALE,
            FreshnessStatus.AMBIGUOUS,
        )


@dataclass(frozen=True, slots=True)
class RegistryEvidence:
    """An ordered series of observations of one release.

    base_offset_ms is how long after the release started the snapshot began. It is zero
    when the user did not say when the release started.
    """

    observations: tuple[Observation, ...]
    base_offset_ms: int = 0
    started_at: str | None = None
    interrupted: bool = False
    adapter: str = "pypi-json/1"


@dataclass(frozen=True, slots=True)
class LockEvidence:
    """What one lock records for the subject release.

    filters names scope restrictions that can explain an omission but that the adapter
    does not evaluate. excluded lists known files that the lock's Python range rules out.
    """

    status: StageStatus
    adapter: str
    format_version: str | None = None
    reason: str | None = None
    read_at: str | None = None
    requires_python: str | None = None
    filters: tuple[str, ...] = ()
    files: tuple[FileRecord, ...] = ()
    excluded: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Redaction:
    withheld_fields: tuple[str, ...]
    withheld_checks: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EvidenceBundle:
    subject: Subject
    origin: Origin
    policy: Policy
    requirements: Requirements
    build: BuildEvidence | None = None
    registry: RegistryEvidence | None = None
    lock: LockEvidence | None = None
    redaction: Redaction | None = None
    tool_version: str | None = None


# --- Reports -------------------------------------------------------------------------------


class Axis(StrEnum):
    PUBLISHER = "publisher"
    AVAILABILITY = "availability"
    CONTENT = "content"
    COMPATIBILITY = "compatibility"
    CONSUMER = "consumer"


class Outcome(StrEnum):
    PASS = "pass"  # noqa: S105 - a verdict, not a password
    GAP = "gap"
    INCONCLUSIVE = "inconclusive"
    NEUTRAL = "neutral"


class State(StrEnum):
    UNASSESSED = "unassessed"
    DEFERRED = "deferred"
    UNKNOWN = "unknown"
    CONFLICTED = "conflicted"
    PENDING = "pending"
    # publisher
    LISTED = "listed"
    BUILD_GAP = "build_gap"
    UNSEEN = "unseen"
    # availability
    ABSENT = "absent"
    UNOBSERVED = "unobserved"
    YANKED = "yanked"
    # content
    VERIFIED = "verified"
    MISMATCH = "mismatch"
    # compatibility
    COMPATIBLE = "compatible"
    SOURCE_ONLY = "source_only"
    UNCOVERED = "uncovered"
    # consumer
    COVERED = "covered"
    LOCK_GAP = "lock_gap"
    EXCLUDED = "excluded"


class Severity(StrEnum):
    GAP = "gap"
    INCONCLUSIVE = "inconclusive"
    NOTE = "note"


@dataclass(frozen=True, slots=True)
class AxisResult:
    axis: Axis
    state: State
    outcome: Outcome


@dataclass(frozen=True, slots=True)
class Finding:
    """A stable code plus the ids and observation indexes it rests on."""

    code: str
    axis: Axis
    severity: Severity
    ids: tuple[str, ...] = ()
    observations: tuple[int, ...] = ()
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class TimelineEvent:
    observation: int
    elapsed_ms: int
    kind: str
    ids: tuple[str, ...] = ()
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class CompactDecision:
    publisher: str
    missing: tuple[str, ...]
    consumer: str
    exit_code: int


UNKNOWN_DECISION = CompactDecision("unknown", (), "unknown", 2)


@dataclass(frozen=True, slots=True)
class AsOf:
    """The observation a verdict rests on. elapsed_ms already subtracts any cache age."""

    observation: int
    elapsed_ms: int
    observed_at: str | None


@dataclass(frozen=True, slots=True)
class Report:
    subject: Subject
    origin: Origin
    redacted: bool
    policy: Policy
    outcome: Outcome
    exit_code: int
    axes: tuple[AxisResult, ...]
    missing: tuple[str, ...]
    findings: tuple[Finding, ...]
    timeline: tuple[TimelineEvent, ...]
    as_of: AsOf | None
    compact: CompactDecision | None

    def state(self, axis: Axis) -> State:
        return next(result.state for result in self.axes if result.axis is axis)


@dataclass(frozen=True, slots=True)
class StageDiff:
    stage: str
    assessed: bool
    reason: str | None = None
    added: tuple[str, ...] = ()
    newly_observed: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()

    @property
    def differs(self) -> bool:
        return bool(self.added or self.newly_observed or self.missing or self.changed)


@dataclass(frozen=True, slots=True)
class Diff:
    comparable: bool
    reason: str | None = None
    subject: Subject | None = None
    stages: tuple[StageDiff, ...] = ()
    outcome_before: Outcome | None = None
    outcome_after: Outcome | None = None

    @property
    def exit_code(self) -> int:
        if not self.comparable or not any(stage.assessed for stage in self.stages):
            return 2
        return int(any(stage.differs for stage in self.stages))
