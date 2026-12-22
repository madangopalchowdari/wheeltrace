"""Helpers shared by the lock adapters."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlsplit

from wheeltrace.domain.compatibility import PythonMatch, python_match
from wheeltrace.domain.models import FileKind, LockEvidence, StageStatus
from wheeltrace.formats.names import SHA256, NameProblem, parse_name

MAX_LOCK_BYTES = 64 * 1024 * 1024
PYPI_INDEX = "https://pypi.org/simple"
PYPI_FILES_HOST = "files.pythonhosted.org"
_VERSIONED_ABI = re.compile(r"cp3(\d{1,3})-cp3(\d{1,3})t?-")


class Declined(Exception):
    """The lock cannot be interpreted safely. args[0] is a stable reason code."""

    @property
    def reason(self) -> str:
        return str(self.args[0])


def decode_toml(data: bytes) -> dict[str, Any]:
    if len(data) > MAX_LOCK_BYTES:
        raise Declined("lock_too_large")
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise Declined("malformed_lock") from None


def declined(adapter: str, problem: Declined, format_version: str | None) -> LockEvidence:
    malformed = problem.reason in ("malformed_lock", "lock_too_large")
    status = StageStatus.FAILED if malformed else StageStatus.UNSUPPORTED
    return LockEvidence(status, adapter, format_version, problem.reason)


def tables(value: object) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise Declined("malformed_lock")
    return value


def is_pypi_index(value: object) -> bool:
    return isinstance(value, str) and value.rstrip("/") == PYPI_INDEX


def on_pypi_files_host(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and parts.netloc == PYPI_FILES_HOST
    except ValueError:
        return False


def sha256_of(value: object) -> str | None:
    """A present digest must be well formed. An absent or non-SHA-256 one is unknown."""
    if value is None:
        return None
    if not isinstance(value, str) or not SHA256.fullmatch(value):
        raise Declined("malformed_lock")
    return value


def outside_python_range(requires_python: str | None, filenames: Iterable[str]) -> tuple[str, ...]:
    """Wheels built for exact CPython versions that the lock's range can never select.

    Only version-specific ABIs count. abi3 and pure wheels also run on newer versions, so
    their tags never prove that an omission was deliberate.
    """
    if requires_python is None:
        return ()
    ruled_out = []
    for filename in filenames:
        try:
            parsed = parse_name(filename)
        except NameProblem:
            continue
        if parsed.kind is not FileKind.WHEEL:
            continue
        matches = [_VERSIONED_ABI.match(tag) for tag in parsed.tags]
        if all(
            match is not None
            and match[1] == match[2]
            and python_match(requires_python, f"3.{int(match[1])}") is PythonMatch.NO
            for match in matches
        ):
            ruled_out.append(filename)
    return tuple(sorted(ruled_out))
