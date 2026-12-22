"""Observe a release until it is settled or the deadline passes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from wheeltrace.adapters.clock import format_utc
from wheeltrace.adapters.protocols import Clock, RegistrySource
from wheeltrace.domain.models import (
    Axis,
    EvidenceBundle,
    Mode,
    Observation,
    RegistryEvidence,
    Report,
    State,
    Subject,
)
from wheeltrace.domain.verdicts import evaluate

MIN_INTERVAL_S = 5
FINAL_ATTEMPTS = 3


@dataclass(frozen=True, slots=True)
class Schedule:
    """Times are seconds. timeout_s bounds each lookup, including the final one.

    The last lookup starts at the deadline, because an earlier one cannot show what was
    listed at the deadline. The whole run therefore ends by deadline_s + timeout_s.
    """

    deadline_s: int
    interval_s: int = 15
    timeout_s: int = 20


def capture_once(
    source: RegistrySource, clock: Clock, subject: Subject, timeout_s: int
) -> RegistryEvidence:
    started_at = format_utc(clock.utc())
    observation = source.observe(subject, timeout_s, FINAL_ATTEMPTS)
    return RegistryEvidence((observation,), started_at=started_at, adapter=source.adapter)


def watch(
    bundle: EvidenceBundle,
    source: RegistrySource,
    clock: Clock,
    schedule: Schedule,
    base_offset_ms: int = 0,
    progress: Callable[[Report], None] = lambda _: None,
) -> EvidenceBundle:
    """Return the bundle with its timeline. An interrupted run keeps what it has seen."""
    started_at = format_utc(clock.utc())
    start = clock.monotonic()
    timeout_ms = schedule.timeout_s * 1000
    # Time that passed before the watch began counts toward the release deadline.
    deadline_ms = max(schedule.deadline_s * 1000 - base_offset_ms, 0)
    end_ms = deadline_ms + timeout_ms
    observations: list[Observation] = []

    def elapsed_ms() -> int:
        return round((clock.monotonic() - start) * 1000)

    def result(interrupted: bool = False) -> EvidenceBundle:
        registry = RegistryEvidence(
            tuple(observations), base_offset_ms, started_at, interrupted, source.adapter
        )
        return replace(bundle, registry=registry if observations else None)

    try:
        while True:
            offset = elapsed_ms()
            final = offset >= deadline_ms
            observation = source.observe(
                bundle.subject,
                min(timeout_ms, end_ms - offset) / 1000,
                FINAL_ATTEMPTS if final else 1,
            )
            observations.append(replace(observation, offset_ms=offset))
            report = evaluate(result())
            progress(report)
            if final or settled(report):
                return result()
            now = elapsed_ms()
            next_at = max(min(offset + schedule.interval_s * 1000, deadline_ms), now)
            asked_to_wait = source.retry_after_s
            if asked_to_wait is not None:
                next_at = max(next_at, now + round(asked_to_wait * 1000))
            if next_at >= end_ms:
                return result()  # the registry asked for more time than the budget has
            clock.sleep((next_at - now) / 1000)
    except KeyboardInterrupt:
        return result(interrupted=True)


def settled(report: Report) -> bool:
    """Whether further lookups could still change the answer to the listing question."""
    if report.policy.mode is Mode.PUBLISHER:
        return report.state(Axis.PUBLISHER) not in (State.PENDING, State.UNKNOWN)
    return report.state(Axis.AVAILABILITY) not in (
        State.ABSENT,
        State.UNOBSERVED,
        State.UNKNOWN,
    )
