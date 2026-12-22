"""Distribution filename rules: safe characters, URL basenames and release identity."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from packaging.tags import Tag
from packaging.utils import (
    InvalidSdistFilename,
    InvalidWheelFilename,
    canonicalize_name,
    parse_sdist_filename,
    parse_wheel_filename,
)
from packaging.version import InvalidVersion, Version

from wheeltrace.domain.models import FileKind, FileRecord, Subject

FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+!-]{0,254}")
PROJECT = re.compile(r"[A-Za-z0-9]([A-Za-z0-9._-]{0,126}[A-Za-z0-9])?")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9.!+_-]{0,127}")
SHA256 = re.compile(r"[0-9a-f]{64}")
SPECIFIER = re.compile(r"[0-9A-Za-z.,<>=!~*+_ -]{1,256}")
UNPARSED_SPECIFIER = "unparsed"

SDIST_SUFFIXES = (".tar.gz", ".zip")


class NameProblem(ValueError):
    """A name that cannot be used as an identity. args[0] is a stable reason code."""

    @property
    def reason(self) -> str:
        return str(self.args[0])


def url_filename(url: str) -> str:
    """Return the final path segment of a file URL, or refuse if it is ambiguous."""
    try:
        path = urlsplit(url).path
    except ValueError:
        raise NameProblem("bad_file_url") from None
    encoded = path.rsplit("/", 1)[-1]
    name = unquote(encoded)
    # A second decoding pass must change nothing, and no separator may appear by decoding.
    if unquote(name) != name or not FILENAME.fullmatch(name):
        raise NameProblem("bad_file_url")
    return name


@dataclass(frozen=True, slots=True)
class ParsedName:
    kind: FileKind
    project: str
    version: Version
    tags: tuple[str, ...] = ()


def parse_name(filename: str) -> ParsedName:
    if not FILENAME.fullmatch(filename):
        raise NameProblem("unsafe_filename")
    try:
        if filename.endswith(".whl"):
            project, version, _, tags = parse_wheel_filename(filename)
            return ParsedName(FileKind.WHEEL, project, version, expand(tags))
        if filename.endswith(SDIST_SUFFIXES):
            project, version = parse_sdist_filename(filename)
            return ParsedName(FileKind.SDIST, project, version)
    except (InvalidWheelFilename, InvalidSdistFilename, InvalidVersion):
        raise NameProblem("malformed_filename") from None
    raise NameProblem("not_a_distribution")


def expand(tags: frozenset[Tag]) -> tuple[str, ...]:
    return tuple(sorted(str(tag) for tag in tags))


def parse_subject(project: str, version: str) -> Subject:
    """Normalize a release identity. Raises NameProblem with the offending part's code."""
    if not PROJECT.fullmatch(project):
        raise NameProblem("bad_project")
    try:
        if not VERSION.fullmatch(version):
            raise NameProblem("bad_version")
        return Subject(str(canonicalize_name(project)), str(Version(version)))
    except InvalidVersion:
        raise NameProblem("bad_version") from None


def belongs_to(parsed: ParsedName, subject: Subject) -> bool:
    return parsed.project == subject.project and parsed.version == Version(subject.version)


def same_file_ignoring_spelling(left: str, right: str) -> bool:
    """True when two names parse to the same project, version, build and tags."""
    if left == right:
        return True
    try:
        if left.endswith(".whl") and right.endswith(".whl"):
            return parse_wheel_filename(left) == parse_wheel_filename(right)
        one, two = parse_name(left), parse_name(right)
    except (NameProblem, InvalidWheelFilename, InvalidVersion):
        return False
    return one == two and left.endswith(".zip") == right.endswith(".zip")


def safe_specifier(value: str | None) -> str | None:
    """Keep a Requires-Python value only if its characters are harmless."""
    if value is None or not value.strip():
        return None
    return value if SPECIFIER.fullmatch(value) else UNPARSED_SPECIFIER


def classify(filename: str, subject: Subject) -> FileRecord:
    """Derive kind and tags from a filename seen in release evidence.

    A well-formed wheel for some other release is a conflict and raises NameProblem. Legacy
    names that cannot be parsed are kept as OTHER, which never satisfies a target.
    """
    if not FILENAME.fullmatch(filename):
        raise NameProblem("unsafe_filename")
    try:
        parsed = parse_name(filename)
    except NameProblem:
        return FileRecord(filename)
    if belongs_to(parsed, subject):
        return FileRecord(filename, parsed.kind, tags=parsed.tags)
    if parsed.kind is FileKind.WHEEL:
        raise NameProblem("identity_conflict")
    return FileRecord(filename)
