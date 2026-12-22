"""The registry adapter against scripted responses and a fake clock."""

import random
from datetime import timedelta
from typing import Any

import pytest
from support import (
    DEMO,
    LINUX,
    MAC,
    PURE,
    SDIST,
    TRIO,
    FakeClock,
    FakeTransport,
    ok,
    pypi_body,
    pypi_file,
    status,
)

from wheeltrace.adapters.http import Response, TransportError
from wheeltrace.adapters.pypi import PyPIRelease
from wheeltrace.domain.models import Observation, Subject


def source(*answers: Response | TransportError) -> tuple[PyPIRelease, FakeTransport, FakeClock]:
    """Give each answer in turn, then repeat the last one."""
    clock = FakeClock()
    queue = list(answers)
    transport = FakeTransport(clock, lambda _: queue.pop(0) if len(queue) > 1 else queue[0])
    return PyPIRelease(transport, clock, random.Random(1)), transport, clock


def observe(*answers: Response | TransportError, attempts: int = 1) -> Observation:
    return source(*answers)[0].observe(DEMO, 20, attempts)


def test_a_listing_is_normalized() -> None:
    result = observe(ok(MAC, SDIST, pypi_file(PURE, yanked=True, digests={}, requires_python="")))
    assert (result.outcome, result.freshness.last_serial, result.usable) == ("listed", 10, True)
    assert result.observed_at == "2026-01-31T09:30:00Z"
    mac, sdist, pure = result.files
    assert (mac.filename, mac.sha256, mac.requires_python) == (MAC, "a" * 64, ">=3.9")
    assert mac.tags == ("cp313-cp313-macosx_11_0_arm64",)
    assert sdist.kind == "sdist"
    assert (pure.yanked, pure.sha256, pure.requires_python) == (True, None, None)


def test_only_the_release_endpoint_is_requested() -> None:
    registry, transport, _ = source(ok(MAC))
    registry.observe(DEMO, 20, 1)
    registry.observe(Subject("demo", "1!2.0+x"), 20, 1)
    paths = [path for _, path, _, _ in transport.requests]
    assert paths == ["/pypi/demo/1.0/json", "/pypi/demo/1%212.0%2Bx/json"]


def test_an_empty_release_differs_from_not_found() -> None:
    assert (observe(ok()).outcome, observe(ok()).files) == ("listed", ())
    assert observe(status(404)).outcome == "unobserved"


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (TransportError("timeout"), "timeout"),
        (TransportError("dns_error"), "dns_error"),
        (TransportError("tls_error"), "tls_error"),
        (TransportError("response_too_large"), "response_too_large"),
        (TransportError("truncated_response"), "truncated_response"),
        (status(301, location="https://evil.example/"), "redirect_refused"),
        (status(302), "redirect_refused"),
        (status(304), "not_modified_without_cache"),
        (status(401), "access_denied"),
        (status(403), "access_denied"),
        (status(418), "unexpected_status"),
        (status(429), "throttled"),
        (status(500), "server_error"),
        (status(503), "server_error"),
        (Response(200, {}, b"<html>"), "malformed_response"),
        (Response(200, {}, b"[]"), "malformed_response"),
        (Response(200, {}, b'{"info":{},"urls":{}}'), "malformed_response"),
        (Response(200, {}, b'{"info":{"name":"demo"},"urls":[]}'), "malformed_response"),
        (Response(200, {}, pypi_body(name="a b")), "malformed_response"),
        (Response(200, {}, pypi_body(MAC)[:-9]), "malformed_response"),
        (Response(200, {}, pypi_body(name="other")), "identity_conflict"),
        (Response(200, {}, pypi_body(version="2.0")), "identity_conflict"),
        (Response(200, {}, pypi_body(version="??")), "malformed_response"),
        (ok(MAC, MAC), "duplicate_file"),
        (ok("other-1.0-py3-none-any.whl"), "identity_conflict"),
        (ok(pypi_file(MAC, url=f"https://x/{LINUX}")), "identity_conflict"),
        (ok(pypi_file(MAC, packagetype="sdist")), "identity_conflict"),
        (ok(pypi_file(MAC, url="https://x/a%2F" + MAC)), "bad_file_url"),
        (ok(pypi_file("a b.whl")), "bad_file_url"),
        (ok(pypi_file(MAC, size="1")), "malformed_response"),
        (ok(pypi_file(MAC, size=True)), "malformed_response"),
        (ok(pypi_file(MAC, yanked=None)), "malformed_response"),
        (ok(pypi_file(MAC, filename=None)), "malformed_response"),
        (ok(pypi_file(MAC, requires_python=3)), "malformed_response"),
        (ok(pypi_file(MAC, digests={"sha256": "short"})), "malformed_response"),
        (Response(200, {}, pypi_body().replace(b"[]", b"[1]", 1)), "malformed_response"),
        (ok(MAC, headers={"age": "soon"}), "ambiguous_freshness"),
        (status(404, age="-1"), "ambiguous_freshness"),
    ],
)  # fmt: skip
def test_unusable_answers_are_failures_and_never_empty_lists(answer: Any, reason: str) -> None:
    result = observe(answer)
    assert (result.outcome, result.reason, result.files) == ("failed", reason, ())
    assert not result.usable


def test_harmful_metadata_is_dropped_or_neutralized() -> None:
    entry = pypi_file(MAC, requires_python="<img src=x>'", upload_time_iso_8601="\x1b[2J")
    result = observe(ok(entry, serial=None))
    assert result.files[0].requires_python == "unparsed"
    assert result.files[0].uploaded_at is None
    assert result.freshness.last_serial is None
    assert "SECRET-BODY" not in repr(result)


# --- Freshness and revalidation ------------------------------------------------------------


def test_age_is_recorded() -> None:
    result = observe(ok(MAC, headers={"age": "120"}))
    assert (result.freshness.status, result.freshness.age_s) == ("cached", 120)
    assert observe(ok(MAC, headers={"age": "0"})).freshness.status == "unstated"


def test_not_modified_reuses_the_listing_it_revalidates() -> None:
    registry, transport, _ = source(
        ok(MAC, headers={"etag": '"v1"'}), status(304, age="3"), status(304, age="x")
    )
    first = registry.observe(DEMO, 20, 1)
    second = registry.observe(DEMO, 20, 1)
    assert [headers for _, _, headers, _ in transport.requests] == [{}, {"If-None-Match": '"v1"'}]
    assert second.files == first.files
    assert (second.freshness.status, second.freshness.age_s) == ("revalidated", 3)
    assert registry.observe(DEMO, 20, 1).reason == "ambiguous_freshness"


def test_an_unsafe_etag_is_not_sent_back() -> None:
    registry, transport, _ = source(ok(MAC, headers={"etag": "a\r\nX: y"}))
    registry.observe(DEMO, 20, 1)
    registry.observe(DEMO, 20, 1)
    assert transport.requests[1][2] == {}


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        (ok(MAC, serial=9), "stale"),
        (ok(MAC, serial=10), "ambiguous"),
        (ok(MAC, serial=None), "ambiguous"),
        (ok(MAC, serial=11), "unstated"),
        (ok(*TRIO, serial=9), "stale"),
        (ok(*TRIO, serial=10), "unstated"),
        (status(404), "ambiguous"),
    ],
)
def test_an_older_looking_answer_cannot_erase_newer_evidence(
    second: Response, expected: str
) -> None:
    registry, _, _ = source(ok(MAC, LINUX, serial=10), second)
    registry.observe(DEMO, 20, 1)
    result = registry.observe(DEMO, 20, 1)
    assert result.freshness.status == expected
    assert result.usable == (expected == "unstated")


# --- Retries -------------------------------------------------------------------------------


def test_transient_failures_are_retried_with_growing_jittered_delays() -> None:
    registry, transport, clock = source(status(500), TransportError("timeout"), ok(MAC))
    result = registry.observe(DEMO, 20, 3)
    assert (result.outcome, result.attempts, len(transport.requests)) == ("listed", 3, 3)
    assert 0.5 <= clock.sleeps[0] <= 1.5
    assert 1.0 <= clock.sleeps[1] <= 3.0
    assert result.duration_ms == int(clock.now * 1000)


def test_attempts_are_bounded_and_permanent_failures_are_not_retried() -> None:
    assert observe(status(500), attempts=3).attempts == 3
    assert observe(status(403), attempts=3).attempts == 1
    assert observe(TransportError("tls_error"), attempts=3).attempts == 1


def test_retry_after_is_honored_within_the_budget() -> None:
    registry, _, clock = source(status(429, retry_after="7"), ok(MAC))
    assert registry.observe(DEMO, 20, 3).outcome == "listed"
    assert clock.sleeps == [7]
    assert registry.retry_after_s is None


def test_retry_after_beyond_the_budget_ends_the_lookup() -> None:
    registry, transport, clock = source(status(503, retry_after="60"))
    assert registry.observe(DEMO, 20, 3).reason == "server_error"
    assert (len(transport.requests), clock.sleeps) == (1, [])
    assert registry.retry_after_s == 60


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Sat, 31 Jan 2026 09:30:30 GMT", 30),
        ("Sat, 31 Jan 2026 09:00:00 GMT", 0),
        ("whenever", None),
        ("-5", None),
        ("", None),
    ],
)
def test_retry_after_forms(header: str, expected: float | None) -> None:
    registry, _, _ = source(status(429, retry_after=header))
    registry.observe(DEMO, 20, 1)
    assert registry.retry_after_s == (
        None if expected is None else pytest.approx(expected, abs=0.2)
    )


def test_retries_shrink_the_remaining_budget() -> None:
    registry, transport, clock = source(TransportError("timeout"))
    transport.takes_s = 100
    result = registry.observe(DEMO, 20, 5)
    assert (result.attempts, clock.now) == (1, 20)
    assert transport.requests[0][3] == 20


def test_a_wall_clock_change_does_not_affect_durations() -> None:
    registry, _, clock = source(ok(MAC))
    clock.wall_shift = timedelta(days=-400)
    assert registry.observe(DEMO, 20, 1).duration_ms == 100
