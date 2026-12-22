"""Polling scenarios on a fake clock, through the real adapter and the real engine."""

from collections.abc import Callable

import pytest
from support import (
    DEMO,
    LINUX,
    MAC,
    SDIST,
    TRIO,
    FakeClock,
    FakeTransport,
    built,
    bundle,
    codes,
    ok,
    states,
    status,
)

from wheeltrace import evaluate, load_bundle
from wheeltrace.adapters.http import Response, TransportError
from wheeltrace.adapters.pypi import PyPIRelease
from wheeltrace.application.watch import Schedule, capture_once, watch
from wheeltrace.domain.models import BuildEvidence, EvidenceBundle, Mode, Policy, Report
from wheeltrace.formats.bundles import dump_bundle

Answer = Callable[[float], Response | TransportError]


def run(
    answer: Answer,
    *,
    build: BuildEvidence | None = None,
    policy: Policy | None = None,
    base_s: int = 0,
    clock: FakeClock | None = None,
    schedule: Schedule | None = None,
    progress: Callable[[Report], None] = lambda _: None,
) -> tuple[Report, EvidenceBundle, FakeClock]:
    clock = clock or FakeClock()
    policy = policy or Policy()
    start = bundle(
        registry=None,
        policy=policy,
        build=None if policy.mode is Mode.CONSUMER else build or built(*TRIO),
    )
    result = watch(
        start,
        PyPIRelease(FakeTransport(clock, answer), clock),
        clock,
        schedule or Schedule(policy.deadline_s),
        base_s * 1000,
        progress,
    )
    # Whatever a watch produces must survive saving and replaying.
    assert evaluate(load_bundle(dump_bundle(result).encode())) == evaluate(result)
    return evaluate(result), result, clock


def offsets(result: EvidenceBundle) -> list[float]:
    assert result.registry is not None
    return [item.offset_ms / 1000 for item in result.registry.observations]


def test_partial_upload_that_recovers_stops_early() -> None:
    report, result, clock = run(lambda now: ok(*TRIO) if now >= 40 else ok(MAC))
    assert (report.exit_code, offsets(result)) == (0, [0, 15, 30, 45])
    assert clock.now < 46


def test_partial_upload_that_never_completes_is_observed_at_the_deadline() -> None:
    report, result, clock = run(lambda _: ok(MAC))
    assert (states(report)["publisher"], report.exit_code) == ("unseen", 1)
    assert offsets(result)[-1] == 300
    assert len(offsets(result)) == 21
    assert clock.now <= 320


def test_release_that_never_appears() -> None:
    report, _, _ = run(lambda _: status(404))
    assert states(report)["availability"] == "unobserved"
    assert "RELEASE_UNOBSERVED" in codes(report)
    assert report.exit_code == 1


def test_release_that_appears_after_not_found() -> None:
    report, _, _ = run(lambda now: ok(*TRIO) if now > 60 else status(404))
    assert report.exit_code == 0


def test_outage_through_the_deadline_is_inconclusive() -> None:
    report, _, _ = run(lambda now: ok(MAC) if now < 100 else TransportError("timeout"))
    assert codes(report, "inconclusive") == ["DEADLINE_UNOBSERVED"]
    assert (report.exit_code, report.missing) == (2, tuple(sorted((LINUX, SDIST))))


def test_total_outage_is_inconclusive() -> None:
    report, _, _ = run(lambda _: status(500))
    assert codes(report, "inconclusive") == ["REGISTRY_UNUSABLE"]


def test_the_final_lookup_is_retried_within_its_timeout() -> None:
    def answer(now: float) -> Response | TransportError:
        return status(500) if 299 < now < 300.5 else ok(MAC)

    report, result, clock = run(answer)
    assert states(report)["publisher"] == "unseen"
    assert result.registry is not None
    assert result.registry.observations[-1].attempts > 1
    assert clock.now <= 320


def test_a_transient_failure_does_not_erase_earlier_evidence() -> None:
    report, _, _ = run(
        lambda now: status(503) if 10 < now < 40 else ok(*TRIO[: 1 + 2 * (now > 50)])
    )
    assert report.exit_code == 0
    assert "OBSERVATION_FAILED" in codes(report, "note")


def test_throttling_delays_the_next_lookup() -> None:
    _, result, _ = run(lambda now: ok(*TRIO) if now > 50 else status(429, retry_after="60"))
    assert offsets(result) == [0, 60.1]


def test_a_retry_after_beyond_the_budget_ends_the_watch_early() -> None:
    report, result, clock = run(lambda _: status(429, retry_after="900"))
    assert (offsets(result), report.exit_code) == ([0], 2)
    assert clock.sleeps == []


def test_a_build_gap_or_a_conflict_ends_the_watch_at_once() -> None:
    gap, result, _ = run(lambda _: ok(MAC), build=built(MAC))
    assert (gap.exit_code, offsets(result)) == (1, [0])
    conflict, result, _ = run(lambda _: ok(*TRIO), build=built(MAC))
    assert (conflict.exit_code, offsets(result)) == (2, [0])


def test_time_before_the_watch_counts() -> None:
    report, result, _ = run(lambda _: ok(MAC), base_s=290)
    assert offsets(result) == [0, 10]
    assert states(report)["publisher"] == "unseen"
    late, result, _ = run(lambda _: ok(MAC), base_s=9999)
    assert (offsets(result), late.exit_code) == ([0], 1)


def test_consumer_watch_waits_for_an_upstream_upload() -> None:
    policy = Policy(mode=Mode.CONSUMER)
    done, _, clock = run(lambda now: ok(*TRIO) if now > 100 else ok(MAC), policy=policy)
    assert (done.exit_code, states(done)["publisher"]) == (0, "unassessed")
    assert clock.now < 110
    absent, result, _ = run(lambda _: ok(MAC), policy=policy)
    assert (absent.exit_code, offsets(result)[-1]) == (1, 300)


def test_interruption_keeps_what_was_seen() -> None:
    clock = FakeClock()

    def interrupt() -> None:
        if clock.now > 30:
            raise KeyboardInterrupt

    clock.on_sleep = interrupt
    report, result, _ = run(lambda _: ok(MAC), clock=clock)
    assert result.registry is not None
    assert result.registry.interrupted
    assert states(report)["publisher"] == "pending"


def test_interruption_before_any_observation() -> None:
    def answer(_: float) -> Response:
        raise KeyboardInterrupt

    report, result, _ = run(answer)
    assert result.registry is None
    assert report.exit_code == 2


def test_progress_is_reported_for_each_lookup() -> None:
    seen: list[str] = []
    run(
        lambda now: ok(*TRIO) if now > 10 else ok(MAC),
        progress=lambda report: seen.append(report.outcome),
    )
    assert seen == ["inconclusive", "pass"]


@pytest.mark.parametrize("deadline", [0, 7])
def test_short_deadlines(deadline: int) -> None:
    policy = Policy(deadline_s=deadline)
    report, result, _ = run(lambda _: ok(MAC), policy=policy)
    assert offsets(result) == sorted({0, deadline})
    assert states(report)["publisher"] == "unseen"


def test_capture_takes_one_observation() -> None:
    clock = FakeClock()
    transport = FakeTransport(clock, lambda _: ok(MAC))
    registry = capture_once(PyPIRelease(transport, clock), clock, DEMO, 20)
    assert len(registry.observations) == 1
    assert registry.started_at == "2026-01-31T09:30:00Z"
