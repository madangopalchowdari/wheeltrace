"""The user's manifest, wheeltrace.toml: what was promised and how to judge it."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from wheeltrace.domain.models import (
    LockPolicy,
    Mode,
    Policy,
    Requirements,
    Subject,
    Target,
    YankPolicy,
)
from wheeltrace.formats.bundles import MAX_DEADLINE_S, PYTHON, TAG, TARGET_ID, check_promise
from wheeltrace.formats.names import FILENAME, PROJECT, VERSION, NameProblem, parse_subject
from wheeltrace.formats.strict import EvidenceError, Fields, check_text
from wheeltrace.formats.targets import cpython_profile

MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_TAGS = 20_000

ReadRelative = Callable[[str], bytes]


@dataclass(frozen=True, slots=True)
class Manifest:
    subject: Subject
    requirements: Requirements
    deadline_s: int = 300
    yanked: YankPolicy = YankPolicy.FAIL
    lock: LockPolicy = LockPolicy.SCOPED
    verify_content: bool = False

    def policy(self, mode: Mode) -> Policy:
        return Policy(mode, self.deadline_s, self.yanked, self.lock, self.verify_content)


def parse_manifest(data: bytes, read_relative: ReadRelative) -> Manifest:
    """Validate a manifest. read_relative loads a tags_file named relative to it."""
    if len(data) > MAX_MANIFEST_BYTES:
        raise EvidenceError("too_large")
    try:
        document = tomllib.loads(data.decode("utf-8"))
    except UnicodeDecodeError:
        raise EvidenceError("not_utf8") from None
    except (ValueError, RecursionError) as error:
        # Only the position is repeated. The parser's message can quote file contents.
        line = re.search(r"\(at line (\d+)", str(error))
        raise EvidenceError("not_toml", hint=f"see line {line[1]}" if line else "") from None

    fields = Fields(document, "manifest")
    fields.integer("schema", 1, 1, hint="use schema = 1")
    project = fields.text("project", PROJECT, hint='for example project = "demo"')
    version = fields.text("version", VERSION, hint='for example version = "1.0"')
    try:
        subject = parse_subject(project, version)
    except NameProblem:
        raise EvidenceError(
            "invalid_text", "manifest.version", 'for example version = "1.0"'
        ) from None

    expected: tuple[str, ...] = ()
    if fields.has("expected"):
        hint = 'list exact filenames, for example "demo-1.0-py3-none-any.whl"'
        expected = fields.texts("expected", FILENAME, hint)
        for index, name in enumerate(expected):
            check_promise(name, subject, f"manifest.expected[{index}]")
    targets = _targets(fields, read_relative)
    if not expected and not targets:
        raise EvidenceError(
            "nothing_promised", "manifest.expected", "list at least one filename or one target"
        )

    deadline_s = 300
    if fields.has("deadline_s"):
        deadline_s = fields.integer(
            "deadline_s", 0, MAX_DEADLINE_S, hint="whole seconds, for example deadline_s = 300"
        )
    yanked, lock, verify = YankPolicy.FAIL, LockPolicy.SCOPED, False
    if fields.has("policy"):
        policy = Fields(fields.raw("policy"), "manifest.policy")
        if policy.has("yanked"):
            yanked = policy.choice("yanked", YankPolicy)
        if policy.has("lock"):
            lock = policy.choice("lock", LockPolicy)
        if policy.has("verify_content"):
            verify = policy.boolean("verify_content", hint="use true or false")
        policy.finish()
    fields.finish()
    return Manifest(subject, Requirements(expected, targets), deadline_s, yanked, lock, verify)


def _targets(fields: Fields, read_relative: ReadRelative) -> tuple[Target, ...]:
    if not fields.has("targets"):
        return ()
    targets = []
    for index, value in enumerate(fields.array("targets", limit=1000)):
        entry = Fields(value, f"manifest.targets[{index}]")
        identifier = entry.text("id", TARGET_ID, hint='for example id = "linux-x86_64-py313"')
        python = entry.text("python", PYTHON, hint='for example python = "3.13"')
        targets.append(Target(identifier, python, _tags(entry, python, read_relative)))
        entry.finish()
    if len({target.id for target in targets}) != len(targets):
        raise EvidenceError("duplicate_item", "manifest.targets", "give each target its own id")
    return tuple(targets)


def _tags(entry: Fields, python: str, read_relative: ReadRelative) -> tuple[str, ...]:
    """Exactly one source of tags. No source gives an incomplete, never-passing profile."""
    sources = [name for name in ("platform", "tags", "tags_file") if entry.has(name)]
    if len(sources) > 1:
        raise EvidenceError("ambiguous_target", entry.path, "keep one of " + ", ".join(sources))
    free_threaded = False
    if entry.has("free_threaded"):
        free_threaded = entry.boolean("free_threaded", hint="use true or false")
        if sources != ["platform"]:
            raise EvidenceError("ambiguous_target", entry.path, "free_threaded needs platform")
    if entry.has("platform"):
        platform = entry.raw("platform")
        hint = 'for example platform = "manylinux_2_28_x86_64"'
        if not isinstance(platform, str) or len(platform) > 64:
            raise EvidenceError("invalid_text", entry.at("platform"), hint)
        return cpython_profile(python, platform, free_threaded)
    if entry.has("tags"):
        return entry.texts("tags", TAG, hint='for example "cp313-cp313-win_amd64"')
    if entry.has("tags_file"):
        path = entry.at("tags_file")
        relative = entry.raw("tags_file")
        if not isinstance(relative, str) or not _stays_inside(relative):
            raise EvidenceError("unsafe_path", path, "use a path below the manifest's folder")
        try:
            lines = read_relative(relative).decode("ascii").split()
        except UnicodeDecodeError:
            raise EvidenceError("invalid_text", path, "one tag per line, ASCII only") from None
        if len(lines) > MAX_TAGS:
            raise EvidenceError("too_many_items", path)
        hint = "one tag per line, such as cp313-cp313-win_amd64"
        return tuple(dict.fromkeys(check_text(line, TAG, path, hint) for line in lines))
    return ()


def _stays_inside(relative: str) -> bool:
    windows, posix = PureWindowsPath(relative), PurePosixPath(relative)
    return (
        bool(relative.strip())
        and "\0" not in relative
        and not (windows.drive or windows.root or posix.root)
        and ".." not in windows.parts
    )


EXAMPLE = """\
# WheelTrace manifest. Check it with: wheeltrace validate --config wheeltrace.toml
schema = 1

# The exact release to check.
project = "demo"
version = "1.0"

# Seconds after the release starts within which every file should be listed.
deadline_s = 300

# The files you promise, spelled exactly as they are uploaded. Write this list from your
# release plan. Copying it from dist/ would hide a build that never ran.
expected = [
  "demo-1.0-cp313-cp313-macosx_11_0_arm64.whl",
  "demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl",
]

[policy]
# "fail" reports a yanked file as a gap. "allow" only notes it.
yanked = "fail"
# "scoped" accepts files that the lock's own requires-python rules out. "all" does not.
lock = "scoped"
# true compares recorded SHA-256 digests. Nothing is downloaded.
verify_content = false

# Optional: promise coverage of an environment instead of an exact filename.
# [[targets]]
# id = "linux-x86_64-py313"
# python = "3.13"
# platform = "manylinux_2_28_x86_64"
"""
