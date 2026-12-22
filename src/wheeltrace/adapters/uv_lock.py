"""Read uv.lock for one release.

Accepted revisions are those produced by real uv releases and held as fixtures. See
docs/reference/locks.md. uv drops wheels it considers unreachable, and several recorded
settings can cause that. Each one becomes a named filter, so an omission it might explain
is never reported as a stale lock.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from wheeltrace.adapters.locks import (
    Declined,
    declined,
    decode_toml,
    is_pypi_index,
    outside_python_range,
    sha256_of,
    tables,
)
from wheeltrace.domain.models import FileRecord, LockEvidence, StageStatus, Subject
from wheeltrace.formats.names import NameProblem, classify, safe_specifier, url_filename

SUPPORTED_REVISIONS = (0, 2, 3, 5)  # 0 means that the lock has no revision field

_TOP_LEVEL = frozenset(
    {
        "version",
        "revision",
        "requires-python",
        "resolution-markers",
        "supported-markers",
        "required-markers",
        "conflicts",
        "options",
        "manifest",
        "package",
    }
)
_PACKAGE = frozenset(
    {
        "name",
        "version",
        "source",
        "resolution-markers",
        "sdist",
        "wheels",
        "dependencies",
        "optional-dependencies",
        "dev-dependencies",
        "metadata",
    }
)
_FILE = frozenset({"url", "hash", "size", "upload-time", "upload_time"})
_OPTIONS_WITHOUT_FILTERING = frozenset({"resolution-mode", "prerelease-mode", "fork-strategy"})
_CUTOFFS = frozenset({"exclude-newer", "exclude-newer-span", "exclude-newer-package"})


class UvLock:
    adapter = "uv-lock/1"

    def read(self, data: bytes, subject: Subject) -> LockEvidence:
        format_version = None
        try:
            document = decode_toml(data)
            version, revision = document.get("version"), document.get("revision", 0)
            if type(version) is not int or type(revision) is not int:
                raise Declined("malformed_lock")
            if 0 <= version < 10**4 and 0 <= revision < 10**4:
                format_version = f"{version}.{revision}"
            if version != 1 or revision not in SUPPORTED_REVISIONS:
                raise Declined("unsupported_lock_revision")
            if not document.keys() <= _TOP_LEVEL:
                raise Declined("unknown_lock_field")
            return self._interpret(document, subject, format_version)
        except Declined as problem:
            return declined(self.adapter, problem, format_version)

    def excluded(self, lock: LockEvidence, filenames: Iterable[str]) -> tuple[str, ...]:
        return outside_python_range(lock.requires_python, filenames)

    def _interpret(
        self, document: dict[str, Any], subject: Subject, format_version: str | None
    ) -> LockEvidence:
        packages = tables(document.get("package"))
        package = _select(packages, subject)
        if not package.keys() <= _PACKAGE:
            raise Declined("unknown_lock_field")
        source = package.get("source")
        if not isinstance(source, dict) or source.keys() != {"registry"}:
            raise Declined("unsupported_source")
        if not is_pypi_index(source["registry"]):
            raise Declined("unsupported_source")

        entries = tables(package.get("wheels"))
        if package.get("sdist") is not None:
            entries = [*entries, *tables([package["sdist"]])]
        files = tuple(_file(entry, subject) for entry in entries)
        if len({record.filename for record in files}) != len(files):
            raise Declined("duplicate_file")
        requires_python = document.get("requires-python")
        if requires_python is not None and not isinstance(requires_python, str):
            raise Declined("malformed_lock")
        return LockEvidence(
            StageStatus.COMPLETE,
            self.adapter,
            format_version,
            requires_python=safe_specifier(requires_python),
            filters=_filters(document, packages, package, subject),
            files=files,
        )


def _select(packages: list[dict[str, Any]], subject: Subject) -> dict[str, Any]:
    named = [item for item in packages if _name(item) == subject.project]
    if not named:
        raise Declined("package_not_locked")
    matching = []
    for item in named:
        version = item.get("version")
        if not isinstance(version, str):
            raise Declined("version_not_recorded")
        try:
            if Version(version) == Version(subject.version):
                matching.append(item)
        except InvalidVersion:
            raise Declined("malformed_lock") from None
    if not matching:
        raise Declined("other_version_locked")
    if len(matching) > 1:
        raise Declined("multiple_records")
    return matching[0]


def _name(item: dict[str, Any]) -> str:
    name = item.get("name")
    if not isinstance(name, str):
        raise Declined("malformed_lock")
    return str(canonicalize_name(name))


def _file(entry: dict[str, Any], subject: Subject) -> FileRecord:
    if not entry.keys() <= _FILE:
        raise Declined("unknown_lock_field")
    url, digest, size = entry.get("url"), entry.get("hash"), entry.get("size")
    if not isinstance(url, str):
        raise Declined("malformed_lock")
    try:
        record = classify(url_filename(url), subject)
    except NameProblem as problem:
        raise Declined(problem.reason) from None
    if isinstance(digest, str):
        algorithm, _, value = digest.partition(":")
        digest = value if algorithm == "sha256" else None
    if size is not None and (type(size) is not int or size < 0):
        raise Declined("malformed_lock")
    return FileRecord(
        record.filename, record.kind, size=size, sha256=sha256_of(digest), tags=record.tags
    )


def _filters(
    document: dict[str, Any],
    packages: list[dict[str, Any]],
    package: dict[str, Any],
    subject: Subject,
) -> tuple[str, ...]:
    options = document.get("options", {})
    if not isinstance(options, dict):
        raise Declined("malformed_lock")
    found = {
        "upload_cutoff": bool(options.keys() & _CUTOFFS),
        "unrecognized_option": bool(options.keys() - _CUTOFFS - _OPTIONS_WITHOUT_FILTERING),
        "environments": bool(document.get("supported-markers")),
        "fork_markers": bool(package.get("resolution-markers")),
        "conflicts": bool(document.get("conflicts")),
        "dependency_markers": not _reachable_without_markers(packages, subject.project),
    }
    return tuple(sorted(name for name, present in found.items() if present))


def _reachable_without_markers(packages: list[dict[str, Any]], project: str) -> bool:
    """Whether some path from a workspace root to project carries no environment marker.

    uv drops wheels for platforms on which a package is unreachable, even when the marker
    sits on a distant ancestor.
    """
    edges: dict[str, set[str]] = defaultdict(set)
    roots = set()
    for item in packages:
        name = _name(item)
        source = item.get("source")
        if isinstance(source, dict) and source.keys() & {"virtual", "editable", "directory"}:
            roots.add(name)
        for dependency in _dependencies(item):
            if "marker" not in dependency and "resolution-markers" not in item:
                edges[name].add(_name(dependency))
    reached, frontier = set(roots), list(roots)
    while frontier:
        for name in edges[frontier.pop()] - reached:
            reached.add(name)
            frontier.append(name)
    return project in reached


def _dependencies(item: dict[str, Any]) -> list[dict[str, Any]]:
    found = tables(item.get("dependencies"))
    for section in ("optional-dependencies", "dev-dependencies"):
        groups = item.get(section, {})
        if not isinstance(groups, dict):
            raise Declined("malformed_lock")
        for group in groups.values():
            found = [*found, *tables(group)]
    return found
