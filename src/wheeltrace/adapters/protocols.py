"""Interfaces that adapters implement. Registration is explicit, in application/check.py.

No module named in a project file is ever imported. A new adapter is a reviewed change to
this repository, and it must pass the shared suite in tests/contract.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Protocol

from wheeltrace.domain.models import (
    BuildEvidence,
    LockEvidence,
    Observation,
    Report,
    Subject,
)


class Clock(Protocol):
    def utc(self) -> datetime: ...
    def monotonic(self) -> float: ...
    def sleep(self, seconds: float) -> None: ...


class InventorySource(Protocol):
    """Lists built files. Must report PARTIAL rather than silently omit a file."""

    def collect(self, subject: Subject) -> BuildEvidence: ...


class RegistrySource(Protocol):
    """Looks up one release. Must return a FAILED observation instead of raising."""

    adapter: str

    def observe(self, subject: Subject, budget_s: float, max_attempts: int) -> Observation: ...

    @property
    def retry_after_s(self) -> float | None:
        """How long the registry asked clients to wait, as of the latest observation."""
        ...


class ResultSink(Protocol):
    """Receives each interim report of a watch, for progress messages."""

    def __call__(self, report: Report, /) -> None: ...


class LockReader(Protocol):
    """Interprets lock bytes for one release. Must be pure and must not raise on bad input."""

    adapter: str

    def read(self, data: bytes, subject: Subject) -> LockEvidence: ...

    def excluded(self, lock: LockEvidence, filenames: Iterable[str]) -> tuple[str, ...]:
        """Which of these known files the lock's recorded Python range rules out."""
        ...
