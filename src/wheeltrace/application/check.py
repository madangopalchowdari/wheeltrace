"""Assemble stages into one bundle. The only place where adapters are registered."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime

from wheeltrace._version import __version__
from wheeltrace.adapters.protocols import LockReader
from wheeltrace.adapters.pylock import PyLock
from wheeltrace.adapters.uv_lock import UvLock
from wheeltrace.domain.models import (
    EvidenceBundle,
    LockEvidence,
    Mode,
    Origin,
    RegistryEvidence,
    StageStatus,
)
from wheeltrace.formats.bundles import PartialEvidence
from wheeltrace.formats.manifests import Manifest
from wheeltrace.formats.strict import EvidenceError

LOCK_READERS: tuple[tuple[re.Pattern[str], LockReader], ...] = (
    (re.compile(r"uv\.lock"), UvLock()),
    (re.compile(r"pylock(\.[^.]+)?\.toml"), PyLock()),
)


def lock_reader(filename: str) -> LockReader | None:
    """Choose a reader by file name, as the tools that write these files do."""
    return next((reader for name, reader in LOCK_READERS if name.fullmatch(filename)), None)


def assemble(
    manifest: Manifest,
    mode: Mode,
    build: PartialEvidence | None = None,
    registry: PartialEvidence | None = None,
    release_started: datetime | None = None,
) -> EvidenceBundle:
    for name, stage in (("build", build), ("registry", registry)):
        if stage is not None and stage.subject != manifest.subject:
            raise EvidenceError("different_release", name, "it describes another release")
    synthetic = any(stage and stage.origin is Origin.SYNTHETIC for stage in (build, registry))
    snapshot = registry.registry if registry else None
    if snapshot is not None and release_started is not None:
        snapshot = replace(snapshot, base_offset_ms=_base_offset(snapshot, release_started))
    return EvidenceBundle(
        subject=manifest.subject,
        # One synthetic stage makes the whole bundle synthetic. It is never promoted.
        origin=Origin.SYNTHETIC if synthetic else Origin.RECORDED,
        policy=manifest.policy(mode),
        requirements=manifest.requirements,
        build=build.build if build else None,
        registry=snapshot,
        tool_version=__version__,
    )


def _base_offset(snapshot: RegistryEvidence, release_started: datetime) -> int:
    if snapshot.started_at is None:
        raise EvidenceError("missing_field", "registry.started_at")
    elapsed = datetime.fromisoformat(snapshot.started_at) - release_started
    milliseconds = int(elapsed.total_seconds() * 1000)
    if milliseconds < 0:
        raise EvidenceError(
            "release_started_later", "--release-started", "it is later than the snapshot"
        )
    return milliseconds


def with_lock(
    bundle: EvidenceBundle, reader: LockReader, data: bytes, read_at: str
) -> EvidenceBundle:
    """Add lock evidence, noting which known files the lock's Python range rules out."""
    lock = replace(reader.read(data, bundle.subject), read_at=read_at)
    known = set(bundle.requirements.files)
    if bundle.build:
        known |= {record.filename for record in bundle.build.files}
    if bundle.registry:
        for observation in bundle.registry.observations:
            known |= {record.filename for record in observation.files}
    if lock.status is StageStatus.COMPLETE:
        known -= {record.filename for record in lock.files}
        lock = replace(lock, excluded=reader.excluded(lock, known))
    return replace(bundle, lock=lock)


def unreadable_lock(bundle: EvidenceBundle, reason: str) -> EvidenceBundle:
    return replace(bundle, lock=LockEvidence(StageStatus.FAILED, "none/0", reason=reason))
