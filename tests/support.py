"""Builders and fakes shared by the tests. Defaults describe a healthy release."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from wheeltrace.adapters.http import Response, TransportError
from wheeltrace.domain.models import (
    Axis,
    BuildEvidence,
    EvidenceBundle,
    FileRecord,
    Finding,
    Freshness,
    FreshnessStatus,
    LockEvidence,
    Observation,
    ObservationOutcome,
    Origin,
    Policy,
    RegistryEvidence,
    Report,
    Requirements,
    StageStatus,
    Subject,
)
from wheeltrace.formats.names import classify

FIXTURES = Path(__file__).parent / "fixtures"
DEMO = Subject("demo", "1.0")
MAC = "demo-1.0-cp313-cp313-macosx_11_0_arm64.whl"
LINUX = "demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl"
WINDOWS = "demo-1.0-cp313-cp313-win_amd64.whl"
PURE = "demo-1.0-py3-none-any.whl"
SDIST = "demo-1.0.tar.gz"
TRIO = (MAC, LINUX, SDIST)


def record(name: str, **changes: Any) -> FileRecord:
    return replace(classify(name, DEMO), **changes)


def files(*names: str | FileRecord) -> tuple[FileRecord, ...]:
    return tuple(record(n) if isinstance(n, str) else n for n in names)


def built(*names: str | FileRecord, status: str = "complete") -> BuildEvidence:
    stage = StageStatus(status)
    reason = None if stage is StageStatus.COMPLETE else "changed_during_collection"
    return BuildEvidence(stage, files(*names), reason)


def listed(
    *names: str | FileRecord,
    at: int = 0,
    age: int | None = None,
    status: FreshnessStatus = FreshnessStatus.UNSTATED,
    serial: int | None = None,
) -> Observation:
    return Observation(
        ObservationOutcome.LISTED,
        offset_ms=at * 1000,
        freshness=Freshness(status, age, serial),
        files=files(*names),
    )


def failed(reason: str = "timeout", at: int = 0) -> Observation:
    return Observation(ObservationOutcome.FAILED, offset_ms=at * 1000, reason=reason)


def unobserved(at: int = 0) -> Observation:
    return Observation(ObservationOutcome.UNOBSERVED, offset_ms=at * 1000)


def registry(*observations: Observation, base_s: int = 0) -> RegistryEvidence:
    return RegistryEvidence(observations, base_offset_ms=base_s * 1000)


def locked(
    *names: str | FileRecord, filters: Iterable[str] = (), excluded: Iterable[str] = ()
) -> LockEvidence:
    return LockEvidence(
        StageStatus.COMPLETE,
        "uv-lock/1",
        "1.5",
        filters=tuple(filters),
        files=files(*names),
        excluded=tuple(excluded),
    )


def bundle(**changes: Any) -> EvidenceBundle:
    base = EvidenceBundle(
        subject=DEMO,
        origin=Origin.RECORDED,
        policy=Policy(),
        requirements=Requirements(files=TRIO),
        build=built(*TRIO),
        registry=registry(listed(*TRIO)),
    )
    return replace(base, **changes)


def codes(report: Report, severity: str | None = None) -> list[str]:
    return [f.code for f in report.findings if severity is None or f.severity == severity]


def finding(report: Report, code: str) -> Finding:
    return next(item for item in report.findings if item.code == code)


def states(report: Report) -> dict[str, str]:
    return {axis.value: report.state(axis).value for axis in Axis}


class FakeClock:
    """Time moves only when something sleeps or a request takes time."""

    def __init__(self) -> None:
        self.now = 0.0
        self.wall_shift = timedelta()
        self.sleeps: list[float] = []
        self.on_sleep: Callable[[], None] = lambda: None

    def utc(self) -> datetime:
        start = datetime(2026, 1, 31, 9, 30, tzinfo=UTC)
        return start + timedelta(seconds=self.now) + self.wall_shift

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        assert seconds >= 0
        self.sleeps.append(seconds)
        self.now += seconds
        self.on_sleep()


class FakeTransport:
    """Answers from a function of elapsed time. No socket is ever opened."""

    def __init__(
        self,
        clock: FakeClock,
        answer: Callable[[float], Response | TransportError],
        takes_s: float = 0.1,
    ) -> None:
        self.clock = clock
        self.answer = answer
        self.takes_s = takes_s
        self.requests: list[tuple[float, str, dict[str, str], float]] = []

    def get(self, path: str, headers: dict[str, str], budget_s: float) -> Response:
        self.requests.append((self.clock.now, path, headers, budget_s))
        result = self.answer(self.clock.now)
        self.clock.now += min(self.takes_s, budget_s)
        if isinstance(result, TransportError):
            raise result
        return result


def pypi_file(name: str, **changes: Any) -> dict[str, Any]:
    entry = {
        "filename": name,
        "url": f"https://files.pythonhosted.org/packages/00/00/00/{name}",
        "packagetype": "bdist_wheel" if name.endswith(".whl") else "sdist",
        "size": 1000,
        "digests": {"sha256": "a" * 64, "md5": "b" * 32},
        "requires_python": ">=3.9",
        "yanked": False,
        "yanked_reason": None,
        "upload_time_iso_8601": "2026-01-31T09:30:05.000001Z",
    }
    return entry | changes


def pypi_body(*names: str | dict[str, Any], serial: int | None = 10, **info: Any) -> bytes:
    entries = [pypi_file(name) if isinstance(name, str) else name for name in names]
    document = {
        "info": {"name": "demo", "version": "1.0", "description": "SECRET-BODY"} | info,
        "last_serial": serial,
        "urls": entries,
        "vulnerabilities": [],
    }
    return json.dumps(document).encode()


def ok(*names: str | dict[str, Any], headers: dict[str, str] | None = None, **kw: Any) -> Response:
    return Response(200, headers or {}, pypi_body(*names, **kw))


def status(code: int, **headers: str) -> Response:
    return Response(code, {k.replace("_", "-"): v for k, v in headers.items()}, b"{}")
