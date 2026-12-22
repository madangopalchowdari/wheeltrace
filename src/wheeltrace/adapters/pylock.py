"""Read a standardized pylock.toml for one release.

The format does not record every filter its writer applied. A platform-specific
`uv pip compile` and a universal `uv export` both say created-by = "uv", and neither
records an upload cutoff. So this adapter can confirm coverage, and it can recognize an
omission explained by the Python range, but any other omission stays undecided.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from wheeltrace.adapters.locks import (
    Declined,
    declined,
    decode_toml,
    is_pypi_index,
    on_pypi_files_host,
    outside_python_range,
    sha256_of,
    tables,
)
from wheeltrace.domain.models import FileRecord, LockEvidence, StageStatus, Subject
from wheeltrace.formats.names import (
    NameProblem,
    classify,
    safe_specifier,
    same_file_ignoring_spelling,
    url_filename,
)

_LOCK_VERSION = re.compile(r"\d{1,4}\.\d{1,4}")
_TOP_LEVEL = frozenset(
    {
        "lock-version",
        "environments",
        "requires-python",
        "extras",
        "dependency-groups",
        "default-groups",
        "created-by",
        "packages",
        "tool",
    }
)
_OTHER_SOURCES = ("vcs", "directory", "archive")


class PyLock:
    adapter = "pylock/1"

    def read(self, data: bytes, subject: Subject) -> LockEvidence:
        format_version = None
        try:
            document = decode_toml(data)
            version = document.get("lock-version")
            if not isinstance(version, str) or not _LOCK_VERSION.fullmatch(version):
                raise Declined("malformed_lock")
            format_version = version
            if version != "1.0":
                raise Declined("unsupported_lock_revision")
            if not document.keys() <= _TOP_LEVEL:
                raise Declined("unknown_lock_field")
            return self._interpret(document, subject)
        except Declined as problem:
            return declined(self.adapter, problem, format_version)

    def excluded(self, lock: LockEvidence, filenames: Iterable[str]) -> tuple[str, ...]:
        return outside_python_range(lock.requires_python, filenames)

    def _interpret(self, document: dict[str, Any], subject: Subject) -> LockEvidence:
        package = _select(tables(document.get("packages")), subject)
        if any(source in package for source in _OTHER_SOURCES):
            raise Declined("unsupported_source")
        index = package.get("index")
        if index is not None and not is_pypi_index(index):
            raise Declined("unsupported_source")
        entries = tables(package.get("wheels"))
        if package.get("sdist") is not None:
            entries = [*entries, *tables([package["sdist"]])]
        files = tuple(_file(entry, subject, index is None) for entry in entries)
        if len({record.filename for record in files}) != len(files):
            raise Declined("duplicate_file")

        ranges = [document.get("requires-python"), package.get("requires-python")]
        stated = [value for value in ranges if value is not None]
        if not all(isinstance(value, str) for value in stated):
            raise Declined("malformed_lock")
        filters = {"unrecorded_scope"}
        if document.get("environments"):
            filters.add("environments")
        if package.get("marker"):
            filters.add("package_marker")
        return LockEvidence(
            StageStatus.COMPLETE,
            self.adapter,
            "1.0",
            requires_python=safe_specifier(",".join(stated)),
            filters=tuple(sorted(filters)),
            files=files,
        )


def _select(packages: list[dict[str, Any]], subject: Subject) -> dict[str, Any]:
    named = []
    for item in packages:
        name = item.get("name")
        if not isinstance(name, str):
            raise Declined("malformed_lock")
        if canonicalize_name(name) == subject.project:
            named.append(item)
    if not named:
        raise Declined("package_not_locked")
    if len(named) > 1:
        raise Declined("multiple_records")
    version = named[0].get("version")
    if not isinstance(version, str):
        raise Declined("version_not_recorded")
    try:
        if Version(version) != Version(subject.version):
            raise Declined("other_version_locked")
    except InvalidVersion:
        raise Declined("malformed_lock") from None
    return named[0]


def _file(entry: dict[str, Any], subject: Subject, require_pypi_host: bool) -> FileRecord:
    """Identify a file by its URL basename.

    uv writes a normalized name beside a URL that keeps the uploaded spelling, so the two
    may differ in case or separators. They must still describe the same file.
    """
    url, name, hashes = entry.get("url"), entry.get("name"), entry.get("hashes")
    size = entry.get("size")
    if not isinstance(url, str):
        raise Declined("unsupported_source")  # a local path has no registry identity
    if require_pypi_host and not on_pypi_files_host(url):
        raise Declined("unsupported_source")
    if not isinstance(hashes, dict) or (name is not None and not isinstance(name, str)):
        raise Declined("malformed_lock")
    if size is not None and (type(size) is not int or size < 0):
        raise Declined("malformed_lock")
    try:
        filename = url_filename(url)
        if name is not None and not same_file_ignoring_spelling(name, filename):
            raise Declined("identity_conflict")
        record = classify(filename, subject)
    except NameProblem as problem:
        raise Declined(problem.reason) from None
    return FileRecord(
        filename,
        record.kind,
        size=size,
        sha256=sha256_of(hashes.get("sha256")),
        tags=record.tags,
    )
