"""Replace identifying values with opaque tokens while keeping every decision the same.

One mapping covers the whole bundle, so equal values stay equal across stages. The mapping
is never written. Tokens are numbered by sorted original value, which keeps ordering stable
and discloses relative alphabetical order. docs/concepts.md lists what else remains.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace

from packaging.specifiers import InvalidSpecifier, SpecifierSet

from wheeltrace.domain.compatibility import PythonMatch, python_match
from wheeltrace.domain.models import (
    EvidenceBundle,
    FileRecord,
    Redaction,
    Requirements,
    Subject,
    Target,
)
from wheeltrace.formats.names import UNPARSED_SPECIFIER

WITHHELD_SUBJECT = Subject("withheld", "0")
OPAQUE_FILE = re.compile(r"file-\d{4,6}")
OPAQUE_TARGET = re.compile(r"target-\d{4,6}")
OPAQUE_TAG = re.compile(r"tag-\d{4,6}")
OPAQUE_DIGEST = re.compile(r"digest-\d{4,6}")
OPAQUE_SPECIFIER = re.compile(r"!=0\.\d+(,!=3\.\d+(\.\d+|\.\*)?)*|" + UNPARSED_SPECIFIER)

WITHHELD_FIELDS = (
    "project",
    "version",
    "filenames",
    "digests",
    "sizes",
    "tags",
    "requires_python",
    "utc_times",
    "registry_serials",
    "skipped_count",
)
# Checks that a reader of the shared bundle cannot repeat or that lose their meaning.
WITHHELD_CHECKS = ("digest_against_artifact", "tag_meaning", "spelling_variants")
UNPROJECTED_FINDINGS = frozenset({"NAME_VARIANT"})

_NEVER_MATCHES = "tag-0000"


@dataclass(frozen=True, slots=True)
class Tokens:
    """The in-memory mapping. It must never be serialized or logged."""

    files: dict[str, str]
    targets: dict[str, str]
    digests: dict[str, str]
    tags: dict[str, str]
    sizes: dict[int, int]
    specifiers: dict[str, str]

    def identifier(self, value: str) -> str:
        return self.files.get(value) or self.targets[value]


def _number[T: (str, int)](values: Iterable[T | None], prefix: str) -> dict[T, str]:
    present = sorted({value for value in values if value is not None})
    return {value: f"{prefix}-{index:04d}" for index, value in enumerate(present, 1)}


def _records(bundle: EvidenceBundle) -> list[FileRecord]:
    found: list[FileRecord] = []
    if bundle.build:
        found += bundle.build.files
    if bundle.registry:
        for observation in bundle.registry.observations:
            found += observation.files
    if bundle.lock:
        found += bundle.lock.files
    return found


def tokenize(bundle: EvidenceBundle) -> Tokens:
    records = _records(bundle)
    targets = bundle.requirements.targets
    names = {record.filename for record in records} | set(bundle.requirements.files)
    if bundle.lock:
        names |= set(bundle.lock.excluded)
    in_files = {tag for record in records for tag in record.tags}
    in_targets = {tag for target in targets for tag in target.tags}
    sizes = sorted({record.size for record in records if record.size is not None})
    specifiers = sorted({r.requires_python for r in records if r.requires_python is not None})
    pythons = sorted({target.python for target in targets})
    return Tokens(
        files=_number(names, "file"),
        targets=_number((target.id for target in targets), "target"),
        digests=_number((record.sha256 for record in records), "digest"),
        # Only tags that both sides share can affect a decision, so the rest are dropped.
        tags=_number(in_files & in_targets, "tag"),
        sizes={size: index for index, size in enumerate(sizes, 1)},
        specifiers={
            value: _equivalent_specifier(value, index, pythons)
            for index, value in enumerate(specifiers, 1)
        },
    )


def _equivalent_specifier(value: str, index: int, pythons: list[str]) -> str:
    """A specifier that treats every declared target alike and reveals nothing else.

    The first clause only keeps different originals different from one another.
    """
    try:
        SpecifierSet(value)
    except InvalidSpecifier:
        return UNPARSED_SPECIFIER
    clauses = [f"!=0.{index}"]
    for python in pythons:
        answer = python_match(value, python)
        is_minor = python.count(".") == 1
        if answer is PythonMatch.NO:
            clauses.append(f"!={python}.*" if is_minor else f"!={python}")
        elif answer is PythonMatch.UNDECIDED:
            if not is_minor:
                return UNPARSED_SPECIFIER
            clauses.append(f"!={python}.900")  # splits the micro releases again
    return ",".join(clauses)


def redact(bundle: EvidenceBundle, tokens: Tokens) -> EvidenceBundle:
    def files(records: Iterable[FileRecord]) -> tuple[FileRecord, ...]:
        return tuple(
            FileRecord(
                filename=tokens.files[record.filename],
                kind=record.kind,
                size=None if record.size is None else tokens.sizes[record.size],
                sha256=None if record.sha256 is None else tokens.digests[record.sha256],
                requires_python=None
                if record.requires_python is None
                else tokens.specifiers[record.requires_python],
                yanked=record.yanked,
                tags=tuple(sorted(tokens.tags[tag] for tag in record.tags if tag in tokens.tags)),
            )
            for record in records
        )

    def target(item: Target) -> Target:
        shared = tuple(tokens.tags[tag] for tag in item.tags if tag in tokens.tags)
        # An empty set would turn "nothing matches" into "profile unknown".
        never = (_NEVER_MATCHES,) if item.tags else ()
        return Target(tokens.targets[item.id], item.python, shared or never)

    build, registry, lock = bundle.build, bundle.registry, bundle.lock
    return EvidenceBundle(
        subject=WITHHELD_SUBJECT,
        origin=bundle.origin,
        policy=bundle.policy,
        requirements=Requirements(
            tuple(tokens.files[name] for name in bundle.requirements.files),
            tuple(target(item) for item in bundle.requirements.targets),
        ),
        build=build and replace(build, files=files(build.files), collected_at=None, skipped=0),
        registry=registry
        and replace(
            registry,
            started_at=None,
            observations=tuple(
                replace(
                    item,
                    observed_at=None,
                    duration_ms=0,
                    freshness=replace(item.freshness, last_serial=None),
                    files=files(item.files),
                )
                for item in registry.observations
            ),
        ),
        lock=lock
        and replace(
            lock,
            read_at=None,
            requires_python=None,
            files=files(lock.files),
            excluded=tuple(tokens.files[name] for name in lock.excluded),
        ),
        redaction=Redaction(WITHHELD_FIELDS, WITHHELD_CHECKS),
        tool_version=bundle.tool_version,
    )
