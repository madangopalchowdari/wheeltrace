"""Inventory one build directory without opening, unpacking or importing any artifact."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import replace
from pathlib import Path

from wheeltrace.adapters.clock import format_utc
from wheeltrace.adapters.protocols import Clock
from wheeltrace.domain.models import BuildEvidence, FileRecord, StageStatus, Subject
from wheeltrace.formats.names import SDIST_SUFFIXES, NameProblem, belongs_to, parse_name
from wheeltrace.formats.strict import MAX_FILES

_CHUNK = 1024 * 1024


class _Changed(Exception):
    pass


class DistDirectory:
    """Reads regular files directly inside one directory. Symlinks are ignored."""

    def __init__(self, directory: Path, clock: Clock, hashing: bool = True) -> None:
        self._directory = directory
        self._clock = clock
        self._hashing = hashing

    def collect(self, subject: Subject) -> BuildEvidence:
        collected_at = format_utc(self._clock.utc())

        def result(
            status: StageStatus, reason: str | None, files: list[FileRecord], skipped: int
        ) -> BuildEvidence:
            return BuildEvidence(status, tuple(files), reason, skipped, collected_at)

        try:
            names = self._names()
        except NotADirectoryError:
            return result(StageStatus.FAILED, "not_a_directory", [], 0)
        except FileNotFoundError:
            return result(StageStatus.FAILED, "directory_not_found", [], 0)
        except OSError:
            return result(StageStatus.FAILED, "directory_unreadable", [], 0)
        if len(names) > MAX_FILES:
            return result(StageStatus.FAILED, "too_many_files", [], 0)

        files: list[FileRecord] = []
        skipped = 0
        reason: str | None = None
        for name in sorted(names):
            try:
                parsed = parse_name(name)
            except NameProblem:
                skipped += 1
                continue
            if not belongs_to(parsed, subject):
                skipped += 1
                continue
            try:
                size, digest = self._measure(self._directory / name)
            except (_Changed, FileNotFoundError):
                reason = "changed_during_collection"
                continue
            except OSError:
                reason = reason or "file_unreadable"
                continue
            files.append(
                replace(FileRecord(name, parsed.kind, tags=parsed.tags), size=size, sha256=digest)
            )
        try:
            if self._names() != names:
                reason = "changed_during_collection"
        except OSError:
            reason = "changed_during_collection"
        return result(
            StageStatus.PARTIAL if reason else StageStatus.COMPLETE, reason, files, skipped
        )

    def _names(self) -> set[str]:
        """Distribution-like regular files. Other entries are not evidence about a release."""
        with os.scandir(self._directory) as entries:
            return {
                entry.name
                for entry in entries
                if entry.name.endswith((".whl", *SDIST_SUFFIXES))
                and entry.is_file(follow_symlinks=False)
            }

    def _measure(self, path: Path) -> tuple[int, str | None]:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        descriptor = os.open(path, flags | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(descriptor, "rb", buffering=0) as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise _Changed
            digest = None
            if self._hashing:
                hasher = hashlib.sha256()
                while chunk := stream.read(_CHUNK):
                    hasher.update(chunk)
                digest = hasher.hexdigest()
            after = os.fstat(stream.fileno())
        # The name must still lead to the file that was read, and that file must be unchanged.
        if not _same(before, after) or not _same(before, path.lstat()):
            raise _Changed
        return before.st_size, digest


def _same(left: os.stat_result, right: os.stat_result) -> bool:
    return (left.st_ino, left.st_size, left.st_mtime_ns) == (
        right.st_ino,
        right.st_size,
        right.st_mtime_ns,
    )
