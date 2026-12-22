"""Evidence documents: inventory, registry snapshot and full bundle."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from wheeltrace.domain.models import (
    BuildEvidence,
    EvidenceBundle,
    FileKind,
    FileRecord,
    Freshness,
    FreshnessStatus,
    LockEvidence,
    LockPolicy,
    Mode,
    Observation,
    ObservationOutcome,
    Origin,
    Policy,
    Redaction,
    RegistryEvidence,
    Requirements,
    StageStatus,
    Subject,
    Target,
    YankPolicy,
)
from wheeltrace.formats.migrations import EVIDENCE, INVENTORY, REGISTRY, read_header
from wheeltrace.formats.names import (
    FILENAME,
    PROJECT,
    SHA256,
    SPECIFIER,
    VERSION,
    NameProblem,
    belongs_to,
    classify,
    parse_name,
    parse_subject,
)
from wheeltrace.formats.redaction import (
    OPAQUE_DIGEST,
    OPAQUE_FILE,
    OPAQUE_SPECIFIER,
    OPAQUE_TAG,
    OPAQUE_TARGET,
    WITHHELD_SUBJECT,
)
from wheeltrace.formats.strict import (
    MAX_OBSERVATIONS,
    EvidenceError,
    Fields,
    check_text,
    encode_json,
)

UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,6})?Z")
CODE = re.compile(r"[a-z0-9_]{1,64}")
ADAPTER = re.compile(r"[a-z0-9-]{1,32}/[0-9]{1,4}")
TAG = re.compile(r"[A-Za-z0-9_.]{1,64}(-[A-Za-z0-9_.]{1,64}){1,2}")
TARGET_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
PYTHON = re.compile(r"3\.\d{1,3}(\.\d{1,3})?")
TOOL = re.compile(r"[A-Za-z0-9.+!]{1,64}")
FORMAT_VERSION = re.compile(r"[0-9.]{1,16}")
MAX_DEADLINE_S = 30 * 24 * 3600


@dataclass(frozen=True, slots=True)
class PartialEvidence:
    """A saved stage on its own: one inventory or one registry snapshot."""

    schema: str
    subject: Subject
    build: BuildEvidence | None = None
    registry: RegistryEvidence | None = None
    tool_version: str | None = None
    origin: Origin = Origin.RECORDED

    def as_bundle(self) -> EvidenceBundle:
        """Wrap for comparison. It has no requirements, so it can never pass a check."""
        return EvidenceBundle(
            self.subject, self.origin, Policy(), Requirements(), self.build, self.registry
        )


# --- Writing -------------------------------------------------------------------------------


def _drop_none(**values: object) -> dict[str, object]:
    return {key: value for key, value in values.items() if value is not None}


def _files_out(files: Iterable[FileRecord], redacted: bool) -> list[dict[str, object]]:
    return [
        _drop_none(
            filename=record.filename,
            # Kind and tags follow from a real filename. Only an opaque one must state them.
            kind=record.kind.value if redacted else None,
            tags=list(record.tags) if redacted and record.tags else None,
            size=record.size,
            sha256=record.sha256,
            requires_python=record.requires_python,
            yanked=record.yanked or None,
            uploaded_at=record.uploaded_at,
        )
        for record in sorted(files, key=lambda record: record.filename)
    ]


def _build_out(build: BuildEvidence, redacted: bool) -> dict[str, object]:
    return _drop_none(
        adapter=build.adapter,
        status=build.status.value,
        reason=build.reason,
        collected_at=build.collected_at,
        skipped=build.skipped,
        files=_files_out(build.files, redacted),
    )


def _observation_out(item: Observation, redacted: bool) -> dict[str, object]:
    listed = item.outcome is ObservationOutcome.LISTED
    return _drop_none(
        outcome=item.outcome.value,
        reason=item.reason,
        offset_ms=item.offset_ms,
        duration_ms=item.duration_ms,
        observed_at=item.observed_at,
        attempts=item.attempts,
        freshness=_drop_none(
            status=item.freshness.status.value,
            age_s=item.freshness.age_s,
            last_serial=item.freshness.last_serial,
        ),
        files=_files_out(item.files, redacted) if listed else None,
    )


def _registry_out(registry: RegistryEvidence, redacted: bool) -> dict[str, object]:
    return _drop_none(
        adapter=registry.adapter,
        started_at=registry.started_at,
        base_offset_ms=registry.base_offset_ms,
        interrupted=registry.interrupted,
        observations=[_observation_out(item, redacted) for item in registry.observations],
    )


def _lock_out(lock: LockEvidence, redacted: bool) -> dict[str, object]:
    return _drop_none(
        adapter=lock.adapter,
        format_version=lock.format_version,
        status=lock.status.value,
        reason=lock.reason,
        read_at=lock.read_at,
        requires_python=lock.requires_python,
        filters=list(lock.filters),
        files=_files_out(lock.files, redacted),
        excluded=sorted(lock.excluded),
    )


def dump_partial(evidence: PartialEvidence) -> str:
    return encode_json(
        _drop_none(
            schema=evidence.schema,
            schema_version=1,
            tool_version=evidence.tool_version,
            origin=evidence.origin.value,
            project=evidence.subject.project,
            version=evidence.subject.version,
            build=_build_out(evidence.build, False) if evidence.build else None,
            registry=_registry_out(evidence.registry, False) if evidence.registry else None,
        )
    )


def policy_out(policy: Policy) -> dict[str, object]:
    return {
        "mode": policy.mode.value,
        "deadline_s": policy.deadline_s,
        "yanked": policy.yanked.value,
        "lock": policy.lock.value,
        "verify_content": policy.verify_content,
    }


def dump_bundle(bundle: EvidenceBundle) -> str:
    redacted = bundle.redaction is not None
    return encode_json(
        _drop_none(
            schema=EVIDENCE,
            schema_version=1,
            tool_version=bundle.tool_version,
            origin=bundle.origin.value,
            project=bundle.subject.project,
            version=bundle.subject.version,
            redaction={
                "withheld_fields": list(bundle.redaction.withheld_fields),
                "withheld_checks": list(bundle.redaction.withheld_checks),
            }
            if bundle.redaction
            else None,
            policy=policy_out(bundle.policy),
            requirements={
                "files": sorted(bundle.requirements.files),
                "targets": [
                    {"id": target.id, "python": target.python, "tags": list(target.tags)}
                    for target in sorted(bundle.requirements.targets, key=lambda t: t.id)
                ],
            },
            build=_build_out(bundle.build, redacted) if bundle.build else None,
            registry=_registry_out(bundle.registry, redacted) if bundle.registry else None,
            lock=_lock_out(bundle.lock, redacted) if bundle.lock else None,
        )
    )


# --- Reading -------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Scope:
    """What the document is about. A redacted one may contain opaque tokens only.

    Enforcing that on read means a bundle cannot claim to be redacted while carrying names.
    """

    subject: Subject
    redacted: bool

    @property
    def filename(self) -> re.Pattern[str]:
        return OPAQUE_FILE if self.redacted else FILENAME

    @property
    def target(self) -> re.Pattern[str]:
        return OPAQUE_TARGET if self.redacted else TARGET_ID

    @property
    def tag(self) -> re.Pattern[str]:
        return OPAQUE_TAG if self.redacted else TAG

    @property
    def digest(self) -> re.Pattern[str]:
        return OPAQUE_DIGEST if self.redacted else SHA256

    @property
    def specifier(self) -> re.Pattern[str]:
        return OPAQUE_SPECIFIER if self.redacted else SPECIFIER


def check_utc(value: object, path: str) -> str:
    text = check_text(value, UTC, path, "use UTC such as 2026-01-31T09:30:00Z")
    try:
        datetime.fromisoformat(text)
    except ValueError:
        raise EvidenceError("invalid_time", path) from None
    return text


def _utc(fields: Fields, name: str, scope: _Scope) -> str | None:
    if scope.redacted:
        return None  # leaves the field unread, so finish() rejects it if it is present
    return fields.optional(name, lambda n: check_utc(fields.raw(n), fields.at(n)))


def _reason(fields: Fields) -> str | None:
    return fields.optional("reason", lambda n: fields.text(n, CODE))


def _file_in(value: object, path: str, scope: _Scope) -> FileRecord:
    fields = Fields(value, path)
    filename = fields.text("filename", scope.filename)
    if scope.redacted:
        base = FileRecord(filename, fields.choice("kind", FileKind))
        if fields.has("tags"):
            base = replace(base, tags=fields.texts("tags", scope.tag))
    else:
        try:
            base = classify(filename, scope.subject)
        except NameProblem as problem:
            raise EvidenceError(problem.reason, fields.at("filename")) from None
    record = replace(
        base,
        size=fields.optional("size", fields.integer),
        sha256=fields.optional("sha256", lambda n: fields.text(n, scope.digest)),
        requires_python=fields.optional(
            "requires_python", lambda n: fields.text(n, scope.specifier)
        ),
        yanked=bool(fields.optional("yanked", fields.boolean)),
        uploaded_at=_utc(fields, "uploaded_at", scope),
    )
    fields.finish()
    return record


def _files_in(fields: Fields, scope: _Scope) -> tuple[FileRecord, ...]:
    path = fields.at("files")
    records = tuple(
        _file_in(value, f"{path}[{index}]", scope)
        for index, value in enumerate(fields.array("files"))
    )
    if len({record.filename for record in records}) != len(records):
        raise EvidenceError("duplicate_file", path)
    return records


def _build_in(value: object, scope: _Scope) -> BuildEvidence:
    fields = Fields(value, "$.build")
    build = BuildEvidence(
        adapter=fields.text("adapter", ADAPTER),
        status=fields.choice("status", StageStatus),
        reason=_reason(fields),
        collected_at=_utc(fields, "collected_at", scope),
        skipped=fields.integer("skipped"),
        files=_files_in(fields, scope),
    )
    fields.finish()
    if (build.status is StageStatus.COMPLETE) != (build.reason is None):
        raise EvidenceError("inconsistent_status", "$.build.reason")
    return build


def _observation_in(value: object, path: str, scope: _Scope) -> Observation:
    fields = Fields(value, path)
    outcome = fields.choice("outcome", ObservationOutcome)
    fresh = Fields(fields.raw("freshness"), fields.at("freshness"))
    freshness = Freshness(
        fresh.choice("status", FreshnessStatus),
        fresh.optional("age_s", fresh.integer),
        fresh.optional("last_serial", fresh.integer),
    )
    fresh.finish()
    observation = Observation(
        outcome=outcome,
        reason=_reason(fields),
        offset_ms=fields.integer("offset_ms"),
        duration_ms=fields.integer("duration_ms"),
        observed_at=_utc(fields, "observed_at", scope),
        attempts=fields.integer("attempts", 1),
        freshness=freshness,
        # Asking for files only here makes a file list on a failed lookup an unknown field.
        files=_files_in(fields, scope) if outcome is ObservationOutcome.LISTED else (),
    )
    fields.finish()
    if (outcome is ObservationOutcome.FAILED) != (observation.reason is not None):
        raise EvidenceError("inconsistent_status", f"{path}.reason")
    return observation


def _registry_in(value: object, scope: _Scope) -> RegistryEvidence:
    fields = Fields(value, "$.registry")
    path = "$.registry.observations"
    observations = tuple(
        _observation_in(item, f"{path}[{index}]", scope)
        for index, item in enumerate(fields.array("observations", MAX_OBSERVATIONS))
    )
    if not observations:
        raise EvidenceError("empty_list", path)
    offsets = [item.offset_ms for item in observations]
    if offsets != sorted(offsets):
        raise EvidenceError("out_of_order", path)
    registry = RegistryEvidence(
        observations=observations,
        adapter=fields.text("adapter", ADAPTER),
        started_at=_utc(fields, "started_at", scope),
        base_offset_ms=fields.integer("base_offset_ms"),
        interrupted=fields.boolean("interrupted"),
    )
    fields.finish()
    return registry


def _lock_in(value: object, scope: _Scope) -> LockEvidence:
    fields = Fields(value, "$.lock")
    lock = LockEvidence(
        adapter=fields.text("adapter", ADAPTER),
        format_version=fields.optional("format_version", lambda n: fields.text(n, FORMAT_VERSION)),
        status=fields.choice("status", StageStatus),
        reason=_reason(fields),
        read_at=_utc(fields, "read_at", scope),
        requires_python=fields.optional(
            "requires_python", lambda n: fields.text(n, scope.specifier)
        ),
        filters=fields.texts("filters", CODE),
        files=_files_in(fields, scope),
        excluded=fields.texts("excluded", scope.filename),
    )
    fields.finish()
    if (lock.status is StageStatus.COMPLETE) != (lock.reason is None):
        raise EvidenceError("inconsistent_status", "$.lock.reason")
    return lock


def _requirements_in(value: object, scope: _Scope) -> Requirements:
    fields = Fields(value, "$.requirements")
    files = fields.texts("files", scope.filename)
    if not scope.redacted:
        for index, name in enumerate(files):
            check_promise(name, scope.subject, f"$.requirements.files[{index}]")
    targets = []
    for index, item in enumerate(fields.array("targets")):
        entry = Fields(item, f"$.requirements.targets[{index}]")
        targets.append(
            Target(
                entry.text("id", scope.target),
                entry.text("python", PYTHON),
                entry.texts("tags", scope.tag),
            )
        )
        entry.finish()
    fields.finish()
    if len({target.id for target in targets}) != len(targets):
        raise EvidenceError("duplicate_item", "$.requirements.targets")
    if not files and not targets:
        raise EvidenceError("empty_list", "$.requirements")
    return Requirements(files, tuple(targets))


def check_promise(filename: str, subject: Subject, path: str) -> None:
    """A promised file must be a wheel or sdist of the release it is promised for."""
    try:
        parsed = parse_name(filename)
    except NameProblem as problem:
        raise EvidenceError(problem.reason, path) from None
    if not belongs_to(parsed, subject):
        raise EvidenceError(
            "identity_conflict", path, "the filename names another project or version"
        )


def _policy_in(value: object) -> Policy:
    fields = Fields(value, "$.policy")
    policy = Policy(
        mode=fields.choice("mode", Mode),
        deadline_s=fields.integer("deadline_s", 0, MAX_DEADLINE_S),
        yanked=fields.choice("yanked", YankPolicy),
        lock=fields.choice("lock", LockPolicy),
        verify_content=fields.boolean("verify_content"),
    )
    fields.finish()
    return policy


def _redaction_in(value: object) -> Redaction:
    fields = Fields(value, "$.redaction")
    redaction = Redaction(
        fields.texts("withheld_fields", CODE), fields.texts("withheld_checks", CODE)
    )
    fields.finish()
    return redaction


def is_document(document: object) -> bool:
    """Full documents name their schema. Anything else is read as a compact document."""
    return isinstance(document, dict) and "schema" in document


def parse_document(document: object) -> EvidenceBundle | PartialEvidence:
    """Validate a decoded full bundle, inventory or registry snapshot."""
    fields = Fields(document)
    schema = read_header(fields)
    tool_version = fields.optional("tool_version", lambda n: fields.text(n, TOOL))
    project, version = fields.text("project", PROJECT), fields.text("version", VERSION)
    redaction = None
    if schema == EVIDENCE:
        redaction = fields.optional("redaction", lambda n: _redaction_in(fields.raw(n)))
    try:
        subject = parse_subject(project, version)
    except NameProblem as problem:
        raise EvidenceError(problem.reason, "$") from None
    if redaction is not None and subject != WITHHELD_SUBJECT:
        raise EvidenceError("identity_not_withheld", "$.project")
    scope = _Scope(subject, redaction is not None)

    if schema != EVIDENCE:
        partial = PartialEvidence(
            schema,
            subject,
            _build_in(fields.raw("build"), scope) if schema == INVENTORY else None,
            _registry_in(fields.raw("registry"), scope) if schema == REGISTRY else None,
            tool_version,
            fields.choice("origin", Origin),
        )
        fields.finish()
        return partial

    def stage[T](name: str, read: Any) -> T | None:
        return fields.optional(name, lambda n: read(fields.raw(n), scope))

    bundle = EvidenceBundle(
        subject=subject,
        origin=fields.choice("origin", Origin),
        policy=_policy_in(fields.raw("policy")),
        requirements=_requirements_in(fields.raw("requirements"), scope),
        build=stage("build", _build_in),
        registry=stage("registry", _registry_in),
        lock=stage("lock", _lock_in),
        redaction=redaction,
        tool_version=tool_version,
    )
    fields.finish()
    return bundle
