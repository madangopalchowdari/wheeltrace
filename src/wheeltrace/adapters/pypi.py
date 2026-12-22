"""Observe one release through PyPI's public version endpoint.

Reads https://pypi.org/pypi/{project}/{version}/json and nothing else. File URLs in the
response are checked for consistency but never requested.
"""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from wheeltrace.adapters.clock import format_utc
from wheeltrace.adapters.http import Response, Transport, TransportError
from wheeltrace.adapters.protocols import Clock
from wheeltrace.domain.models import (
    FileRecord,
    Freshness,
    FreshnessStatus,
    Observation,
    ObservationOutcome,
    Subject,
)
from wheeltrace.formats.bundles import UTC as UTC_PATTERN
from wheeltrace.formats.names import (
    PROJECT,
    SHA256,
    VERSION,
    NameProblem,
    classify,
    parse_subject,
    safe_specifier,
    url_filename,
)
from wheeltrace.formats.strict import MAX_FILES, MAX_INT, EvidenceError, decode_json

HOST = "pypi.org"
_RETRYABLE = frozenset({"timeout", "connection_failed", "truncated_response", "dns_error"})
_BASE_DELAY_S = 1.0


class _Rejected(Exception):
    """The response cannot be used. args[0] is a stable reason code."""


class PyPIRelease:
    """A RegistrySource with memory: it revalidates with ETags and spots older copies."""

    adapter = "pypi-json/1"

    def __init__(
        self, transport: Transport, clock: Clock, jitter: random.Random | None = None
    ) -> None:
        self._transport = transport
        self._clock = clock
        # Jitter spreads load. It is not a secret.
        self._jitter = jitter or random.Random()  # noqa: S311
        self._etag: str | None = None
        self._last: Observation | None = None
        self._retry_after: float | None = None

    @property
    def retry_after_s(self) -> float | None:
        return self._retry_after

    def observe(self, subject: Subject, budget_s: float, max_attempts: int) -> Observation:
        """Look the release up within budget_s, retrying only transient failures."""
        started = self._clock.monotonic()
        observed_at = format_utc(self._clock.utc())
        path = f"/pypi/{quote(subject.project, safe='')}/{quote(subject.version, safe='')}/json"
        attempt = 0
        while True:
            attempt += 1
            self._retry_after = None
            remaining = budget_s - (self._clock.monotonic() - started)
            result, transient = self._once(subject, path, remaining)
            if result.outcome is not ObservationOutcome.FAILED or not transient:
                break
            delay = _BASE_DELAY_S * 2 ** (attempt - 1) * (0.5 + self._jitter.random())
            delay = max(delay, self._retry_after or 0)
            left = budget_s - (self._clock.monotonic() - started)
            if attempt >= max_attempts or delay >= left:
                break
            self._clock.sleep(delay)
        elapsed_ms = int((self._clock.monotonic() - started) * 1000)
        return replace(
            result, observed_at=observed_at, attempts=attempt, duration_ms=max(elapsed_ms, 0)
        )

    def _once(self, subject: Subject, path: str, budget_s: float) -> tuple[Observation, bool]:
        headers = {"If-None-Match": self._etag} if self._etag else {}
        try:
            response = self._transport.get(path, headers, budget_s)
        except TransportError as error:
            return _failed(error.reason), error.reason in _RETRYABLE
        status = response.status
        if status == 200:
            return self._listed(subject, response), False
        if status == 304:
            return self._not_modified(response), False
        if status == 404:
            return self._not_found(response), False
        if status in (429, 503):
            self._retry_after = _retry_after(response, self._clock.utc())
        if status == 429:
            return _failed("throttled"), True
        if status >= 500:
            return _failed("server_error"), True
        if 300 <= status < 400:
            return _failed("redirect_refused"), False
        return _failed("access_denied" if status in (401, 403) else "unexpected_status"), False

    def _listed(self, subject: Subject, response: Response) -> Observation:
        try:
            files, serial = parse_release(response.body, subject)
            age = _age(response)
        except _Rejected as problem:
            return _failed(str(problem.args[0]))
        status = FreshnessStatus.CACHED if age else FreshnessStatus.UNSTATED
        observation = Observation(
            ObservationOutcome.LISTED, freshness=Freshness(status, age, serial), files=files
        )
        observation = self._distrust_older(observation)
        if observation.usable:
            self._etag = _etag(response)
            self._last = observation
        return observation

    def _distrust_older(self, observation: Observation) -> Observation:
        """An older serial, or files gone without a newer serial, means an old copy."""
        if self._last is None:
            return observation
        before, now = self._last.freshness.last_serial, observation.freshness.last_serial
        if before is not None and now is not None and now != before:
            suspect = FreshnessStatus.STALE if now < before else None
        else:
            lost = {f.filename for f in self._last.files} - {f.filename for f in observation.files}
            suspect = FreshnessStatus.AMBIGUOUS if lost else None
        if suspect is None:
            return observation
        return replace(observation, freshness=replace(observation.freshness, status=suspect))

    def _not_modified(self, response: Response) -> Observation:
        if self._last is None:
            return _failed("not_modified_without_cache")
        try:
            age = _age(response)
        except _Rejected as problem:
            return _failed(str(problem.args[0]))
        serial = self._last.freshness.last_serial
        return Observation(
            ObservationOutcome.LISTED,
            freshness=Freshness(FreshnessStatus.REVALIDATED, age, serial),
            files=self._last.files,
        )

    def _not_found(self, response: Response) -> Observation:
        try:
            age = _age(response)
        except _Rejected as problem:
            return _failed(str(problem.args[0]))
        status = FreshnessStatus.CACHED if age else FreshnessStatus.UNSTATED
        if self._last is not None:
            # A 404 has no serial, so it cannot show that it is newer than what was seen.
            status = FreshnessStatus.AMBIGUOUS
        return Observation(ObservationOutcome.UNOBSERVED, freshness=Freshness(status, age))


def _failed(reason: str) -> Observation:
    return Observation(ObservationOutcome.FAILED, reason=reason)


def _etag(response: Response) -> str | None:
    value = response.headers.get("etag", "")
    return value if 0 < len(value) <= 256 and value.isprintable() and value.isascii() else None


def _age(response: Response) -> int | None:
    value = response.headers.get("age")
    if value is None:
        return None
    if not (value.isascii() and value.isdigit() and len(value) <= 9):
        raise _Rejected("ambiguous_freshness")
    return int(value)


def _retry_after(response: Response, now: datetime) -> float | None:
    value = response.headers.get("retry-after", "").strip()
    if value.isascii() and value.isdigit() and len(value) <= 9:
        return float(value)
    try:
        return max((parsedate_to_datetime(value) - now).total_seconds(), 0.0)
    except (TypeError, ValueError):
        return None


def parse_release(body: bytes, subject: Subject) -> tuple[tuple[FileRecord, ...], int | None]:
    """Normalize a version response, or raise _Rejected. Unused fields are not retained."""
    try:
        document = decode_json(body)
    except EvidenceError:
        raise _Rejected("malformed_response") from None
    if not isinstance(document, dict):
        raise _Rejected("malformed_response")
    info, urls, serial = document.get("info"), document.get("urls"), document.get("last_serial")
    if not isinstance(info, dict) or not isinstance(urls, list) or len(urls) > MAX_FILES:
        raise _Rejected("malformed_response")
    name, version = info.get("name"), info.get("version")
    if not (isinstance(name, str) and PROJECT.fullmatch(name)):
        raise _Rejected("malformed_response")
    if not (isinstance(version, str) and VERSION.fullmatch(version)):
        raise _Rejected("malformed_response")
    try:
        if parse_subject(name, version) != subject:
            raise _Rejected("identity_conflict")
        files = tuple(_file(entry, subject) for entry in urls)
    except NameProblem as problem:
        raise _Rejected(problem.reason) from None
    if len({record.filename for record in files}) != len(files):
        raise _Rejected("duplicate_file")
    valid_serial = type(serial) is int and 0 <= serial <= MAX_INT
    return files, serial if valid_serial else None


def _file(entry: object, subject: Subject) -> FileRecord:
    if not isinstance(entry, dict):
        raise _Rejected("malformed_response")
    filename, url, kind = entry.get("filename"), entry.get("url"), entry.get("packagetype")
    size, yanked = entry.get("size"), entry.get("yanked")
    requires_python, digests = entry.get("requires_python"), entry.get("digests")
    if not (isinstance(filename, str) and isinstance(url, str) and isinstance(kind, str)):
        raise _Rejected("malformed_response")
    if type(size) is not int or not 0 <= size <= MAX_INT or type(yanked) is not bool:
        raise _Rejected("malformed_response")
    if requires_python is not None and not isinstance(requires_python, str):
        raise _Rejected("malformed_response")
    if url_filename(url) != filename or (kind == "bdist_wheel") != filename.endswith(".whl"):
        raise _Rejected("identity_conflict")
    digest = digests.get("sha256") if isinstance(digests, dict) else None
    if digest is not None and not (isinstance(digest, str) and SHA256.fullmatch(digest)):
        raise _Rejected("malformed_response")
    uploaded = entry.get("upload_time_iso_8601")
    return replace(
        classify(filename, subject),
        size=size,
        sha256=digest,
        requires_python=safe_specifier(requires_python),
        yanked=yanked,
        uploaded_at=uploaded
        if isinstance(uploaded, str) and UTC_PATTERN.fullmatch(uploaded)
        else None,
    )
