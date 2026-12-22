"""Predict whether a wheel's tags and Requires-Python admit a declared target.

This is a prediction from metadata. It never means that an installation succeeded.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from functools import lru_cache

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from wheeltrace.domain.models import FileKind, FileRecord, Target


class PythonMatch(StrEnum):
    YES = "yes"
    NO = "no"
    UNDECIDED = "undecided"


@lru_cache(maxsize=4096)
def python_match(requires_python: str | None, python: str) -> PythonMatch:
    """Compare a Requires-Python value with a target version such as 3.13 or 3.13.2.

    A target given as X.Y stands for every micro release. When the specifier separates
    those micro releases the answer depends on something the user did not state.
    """
    if not requires_python:
        return PythonMatch.YES
    try:
        specifiers = SpecifierSet(requires_python)
        target = Version(python)
    except (InvalidSpecifier, InvalidVersion):
        return PythonMatch.UNDECIDED
    if len(target.release) >= 3:
        return _yes_no(specifiers.contains(target, prereleases=True))
    major, minor = target.major, target.minor
    micros = {0, 9999}
    for specifier in specifiers:
        try:
            bound = Version(specifier.version.removesuffix(".*"))
        except InvalidVersion:
            return PythonMatch.UNDECIDED
        if (bound.major, bound.minor) == (major, minor) and len(bound.release) >= 3:
            micros |= {max(bound.micro - 1, 0), bound.micro, bound.micro + 1}
    answers = {
        specifiers.contains(Version(f"{major}.{minor}.{micro}"), prereleases=True)
        for micro in micros
    }
    return _yes_no(answers.pop()) if len(answers) == 1 else PythonMatch.UNDECIDED


def _yes_no(value: bool) -> PythonMatch:
    return PythonMatch.YES if value else PythonMatch.NO


def tag_matches(target: Target, files: Iterable[FileRecord]) -> list[FileRecord]:
    """Wheels whose tags intersect the target's tags, ignoring Requires-Python."""
    wanted = frozenset(target.tags)
    return [
        record
        for record in files
        if record.kind is FileKind.WHEEL and not wanted.isdisjoint(record.tags)
    ]
