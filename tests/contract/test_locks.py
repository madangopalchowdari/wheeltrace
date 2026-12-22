"""The shared adapter suite. Add a new lock format to READERS and VALID to run it."""

import re
from pathlib import Path

import pytest
from support import FIXTURES

from wheeltrace.adapters.protocols import LockReader
from wheeltrace.adapters.pylock import PyLock
from wheeltrace.adapters.uv_lock import UvLock
from wheeltrace.application.check import lock_reader
from wheeltrace.domain.models import LockEvidence, StageStatus, Subject

LOCKS = FIXTURES / "locks"
SUBJECT = Subject("demo-pkg", "3.0.2")
UV, PY = "uv-0.13.13-rev5.uv.lock", "uv-export.pylock.toml"
VALID = {UV: UvLock(), PY: PyLock()}


def reader_for(name: str) -> LockReader:
    return UvLock() if name.endswith("uv.lock") else PyLock()


def read(name: str, subject: Subject = SUBJECT) -> LockEvidence:
    return reader_for(name).read((LOCKS / name).read_bytes(), subject)


def edit(name: str, old: str, new: str) -> LockEvidence:
    text = (LOCKS / name).read_text("utf-8")
    assert old in text, f"{old!r} is not in {name}"
    return reader_for(name).read(text.replace(old, new).encode(), SUBJECT)


# --- Shared conformance --------------------------------------------------------------------


@pytest.mark.parametrize("name", VALID)
def test_valid_lock(name: str) -> None:
    lock = read(name)
    assert (lock.status, lock.reason, lock.adapter) == ("complete", None, VALID[name].adapter)
    assert len(lock.files) == 31
    assert all(record.sha256 and record.size for record in lock.files)
    assert {record.kind.value for record in lock.files} == {"wheel", "sdist"}


@pytest.mark.parametrize("name", VALID)
@pytest.mark.parametrize("data", [b"", b"\xff", b"= broken", b"[[package]]\nname = 1", b"x = 1"])
def test_corrupted_lock(name: str, data: bytes) -> None:
    lock = VALID[name].read(data, SUBJECT)
    assert lock.status is not StageStatus.COMPLETE
    assert lock.reason
    assert lock.files == ()


@pytest.mark.parametrize("name", VALID)
def test_every_truncation_is_handled(name: str) -> None:
    data = (LOCKS / name).read_bytes()
    for end in range(0, len(data), 997):
        lock = VALID[name].read(data[:end], SUBJECT)
        assert (lock.status is StageStatus.COMPLETE) == (lock.reason is None)


@pytest.mark.parametrize("name", VALID)
def test_other_scopes_are_not_assessed(name: str) -> None:
    assert read(name, Subject("absent", "1.0")).reason == "package_not_locked"
    assert read(name, Subject("demo-pkg", "3.0.3")).reason == "other_version_locked"
    assert read(name, Subject("demo-pkg", "3.0.2.0")).status is StageStatus.COMPLETE


@pytest.mark.parametrize("name", VALID)
def test_identity_and_integrity_problems_are_declined(name: str) -> None:
    linux = "Demo_Pkg-3.0.2-cp313-cp313-win_amd64.whl"
    mac = "Demo_Pkg-3.0.2-cp313-cp313-win32.whl"
    assert edit(name, f"/{linux}", f"/{mac}").reason in ("duplicate_file", "identity_conflict")
    assert edit(name, f"/{linux}", f"/x%2F{linux}").reason == "bad_file_url"
    assert edit(name, f"/{linux}", "/other-1.0-py3-none-any.whl").reason == "identity_conflict"
    assert edit(name, "https://pypi.org/simple", "https://fake.example/simple").reason == (
        "unsupported_source"
    )
    digest = re.search(r"[0-9a-f]{64}", (LOCKS / name).read_text("utf-8").split("demo-pkg", 1)[1])
    assert digest
    assert edit(name, digest[0], "XYZ").reason == "malformed_lock"
    assert edit(name, "size = 14274", "size = -1").reason == "malformed_lock"


@pytest.mark.parametrize("name", VALID)
def test_future_versions_and_unknown_fields_are_declined(name: str) -> None:
    future = {UV: ("version = 1\n", "version = 2\n"), PY: ('"1.0"', '"1.1"')}[name]
    lock = edit(name, *future)
    assert (lock.status, lock.reason) == ("unsupported", "unsupported_lock_revision")
    assert lock.format_version in ("2.5", "1.1")
    first = {UV: "version = 1\n", PY: 'created-by = "uv"\n'}[name]
    assert edit(name, first, first + "future-filter = true\n").reason == "unknown_lock_field"


@pytest.mark.parametrize("name", VALID)
def test_reading_writes_nothing(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    before = (LOCKS / name).read_bytes()
    read(name)
    assert (LOCKS / name).read_bytes() == before
    assert list(tmp_path.iterdir()) == []


def test_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("wheeltrace.adapters.locks.MAX_LOCK_BYTES", 10)
    assert read(UV).reason == "lock_too_large"


def test_readers_are_chosen_by_file_name() -> None:
    for name in ("uv.lock", "pylock.toml", "pylock.dev.toml"):
        assert lock_reader(name) is not None
    for name in ("poetry.lock", "pylock.a.b.toml", "my-uv.lock", "uv.lock.bak"):
        assert lock_reader(name) is None


# --- uv.lock -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "version"),
    [
        ("uv-0.5.31-rev0.uv.lock", "1.0"),
        ("uv-0.6.17-rev2.uv.lock", "1.2"),
        ("uv-0.8.0-rev2.uv.lock", "1.2"),
        ("uv-0.12.0-rev3.uv.lock", "1.3"),
        (UV, "1.5"),
    ],
)
def test_every_supported_uv_revision_reads_alike(name: str, version: str) -> None:
    lock = read(name)
    assert (lock.status, lock.format_version, lock.filters) == ("complete", version, ())
    assert {r.filename for r in lock.files} == {r.filename for r in read(UV).files}


@pytest.mark.parametrize("revision", ["1", "4", "6"])
def test_uv_revisions_never_seen_in_a_real_lock_are_declined(revision: str) -> None:
    lock = edit(UV, "revision = 5", f"revision = {revision}")
    assert lock.reason == "unsupported_lock_revision"
    assert lock.format_version == f"1.{revision}"


@pytest.mark.parametrize(
    ("name", "filters", "wheels"),
    [
        ("cutoff.uv.lock", ("upload_cutoff",), 30),
        ("cutoff-package.uv.lock", ("upload_cutoff",), 30),
        ("cutoff-span.uv.lock", ("upload_cutoff",), 30),
        ("environments.uv.lock", ("environments",), 6),
        ("marker-direct.uv.lock", ("dependency_markers",), 18),
        ("marker-ancestor.uv.lock", ("dependency_markers",), 6),
        ("marker-elsewhere.uv.lock", (), 30),
        ("python-312-only.uv.lock", (), 10),
        ("conflicts.uv.lock", ("conflicts",), 30),
    ],
)
def test_settings_that_make_uv_drop_wheels_become_filters(
    name: str, filters: tuple[str, ...], wheels: int
) -> None:
    lock = read(name)
    assert lock.filters == filters
    assert sum(record.kind == "wheel" for record in lock.files) == wheels


def test_uv_unknown_options_and_fields() -> None:
    name = "cutoff.uv.lock"
    assert "unrecognized_option" in edit(name, "[options]\n", "[options]\nnew = 1\n").filters
    assert edit(name, "[options]\n", "[options]\nfork-strategy = 'x'\n").filters == (
        "upload_cutoff",
    )
    entry = 'name = "demo-pkg"\nversion = "3.0.2"\n'
    assert edit(UV, entry, entry + "new = 1\n").reason == "unknown_lock_field"
    assert edit(UV, ", size = 14274", ", size = 14274, variant = 1").reason == "unknown_lock_field"
    assert edit(UV, entry, 'name = "demo-pkg"\n').reason == "version_not_recorded"
    assert edit(UV, entry, 'name = "demo-pkg"\nversion = "x"\n').reason == "malformed_lock"
    forked = edit(UV, entry, entry + "resolution-markers = [\"sys_platform == 'linux'\"]\n")
    assert forked.filters == ("fork_markers",)


def test_uv_malformed_shapes_are_declined() -> None:
    source = 'version = "3.0.2"\nsource = { registry = "https://pypi.org/simple" }'
    for new in ("source = 1", 'source = { git = "https://x" }', "source = { registry = 1 }"):
        changed = f'version = "3.0.2"\n{new}'
        assert edit(UV, source, changed).reason == "unsupported_source"
    top = 'requires-python = ">=3.12"\n'
    for new, reason in (
        ("requires-python = 3\n", "malformed_lock"),
        (top + "options = 1\n", "malformed_lock"),
    ):
        assert edit(UV, top, new).reason == reason
    dependency = "dependencies = [\n"
    assert edit(UV, dependency, "optional-dependencies = 1\n" + dependency).reason == (
        "malformed_lock"
    )
    assert edit(UV, "version = 1\n", 'version = "1"\n').reason == "malformed_lock"


def test_uv_two_records_of_one_version_are_ambiguous() -> None:
    record = '[[package]]\nname = "demo-pkg"\nversion = "3.0.2"\nsource = { virtual = "x" }\n\n'
    lock = edit(UV, '[[package]]\nname = "probe"', record + '[[package]]\nname = "probe"')
    assert lock.reason == "multiple_records"


def test_uv_dependency_groups_count_as_paths() -> None:
    old = '    { name = "demo-pkg" },\n]'
    grouped = ']\n\n[package.dev-dependencies]\ndev = [\n    { name = "demo-pkg" },\n]'
    assert edit(UV, old, grouped).filters == ()


def test_uv_unknown_hash_algorithm_is_an_absent_digest() -> None:
    text = (LOCKS / UV).read_text("utf-8").replace("sha256:", "blake3:")
    assert {r.sha256 for r in UvLock().read(text.encode(), SUBJECT).files} == {None}


# --- pylock.toml ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "filters", "wheels"),
    [
        (PY, ("unrecorded_scope",), 30),
        ("uv-export-marker.pylock.toml", ("package_marker", "unrecorded_scope"), 18),
        ("uv-export-environments.pylock.toml",
         ("environments", "package_marker", "unrecorded_scope"), 6),
        ("uv-export-python-312-only.pylock.toml", ("unrecorded_scope",), 10),
        ("uv-pip-compile.pylock.toml", ("unrecorded_scope",), 2),
        ("pip-lock.pylock.toml", ("unrecorded_scope",), 1),
    ],
)  # fmt: skip
def test_pylock_omissions_are_never_provable(
    name: str, filters: tuple[str, ...], wheels: int
) -> None:
    lock = read(name)
    assert (lock.status, lock.filters) == ("complete", filters)
    assert sum(record.kind == "wheel" for record in lock.files) == wheels


def test_pylock_uses_the_uploaded_spelling_from_the_url() -> None:
    names = {record.filename for record in read(PY).files}
    assert "Demo_Pkg-3.0.2-cp313-cp313-win_amd64.whl" in names
    assert names == {record.filename for record in read(UV).files}


def test_pylock_sources() -> None:
    index = 'version = "3.0.2"\nindex = "https://pypi.org/simple"\n'
    bare = 'version = "3.0.2"\n'
    assert edit(PY, index, bare).status is StageStatus.COMPLETE  # every URL is on PyPI's host
    text = (LOCKS / PY).read_text("utf-8").replace(index, bare)
    moved = text.replace("https://files.pythonhosted.org", "https://mirror.example")
    assert PyLock().read(moved.encode(), SUBJECT).reason == "unsupported_source"
    assert edit(PY, index, bare + 'vcs = { type = "git" }\n').reason == "unsupported_source"
    local = re.sub(r'url = "[^"]*win_amd64\.whl"', 'path = "x.whl"', text)
    assert PyLock().read(local.encode(), SUBJECT).reason == "unsupported_source"


def test_pylock_malformed_shapes_are_declined() -> None:
    version = 'name = "demo-pkg"\nversion = "3.0.2"\n'
    assert edit(PY, version, 'name = "demo-pkg"\n').reason == "version_not_recorded"
    assert edit(PY, version, 'name = "demo-pkg"\nversion = "x"\n').reason == "malformed_lock"
    assert edit(PY, version, "name = 1\n").reason == "malformed_lock"
    assert edit(PY, version, version + "requires-python = 3\n").reason == "malformed_lock"
    assert edit(PY, version, version + 'requires-python = ">=3.13"\n').requires_python == (
        ">=3.12,>=3.13"
    )
    name = 'name = "demo_pkg-3.0.2-cp313-cp313-win_amd64.whl"'
    assert edit(PY, name, 'name = "demo_pkg-3.0.2-cp313-cp313-win32.whl"').reason == (
        "identity_conflict"
    )
    assert edit(PY, name, "name = 1").reason == "malformed_lock"
    twice = '\n[[packages]]\nname = "demo-pkg"\nversion = "9"\n'
    text = (LOCKS / PY).read_text("utf-8") + twice
    assert PyLock().read(text.encode(), SUBJECT).reason == "multiple_records"


# --- Deliberate omission -------------------------------------------------------------------


@pytest.mark.parametrize(
    "name", ["python-312-only.uv.lock", "uv-export-python-312-only.pylock.toml"]
)
def test_the_python_range_explains_exactly_what_uv_dropped(name: str) -> None:
    lock = read(name)
    everything = {record.filename for record in read(UV).files}
    dropped = everything - {record.filename for record in lock.files}
    assert len(dropped) == 20
    assert set(reader_for(name).excluded(lock, everything)) == dropped


@pytest.mark.parametrize(
    ("filename", "excluded"),
    [
        ("demo_pkg-3.0.2-cp311-cp311-win_amd64.whl", True),
        ("demo_pkg-3.0.2-cp311-cp311t-win_amd64.whl", True),
        ("demo_pkg-3.0.2-cp312-cp312-win_amd64.whl", False),
        ("demo_pkg-3.0.2-cp39-abi3-win_amd64.whl", False),
        ("demo_pkg-3.0.2-cp311-none-win_amd64.whl", False),
        ("demo_pkg-3.0.2-py3-none-any.whl", False),
        ("demo_pkg-3.0.2-cp311.cp312-cp311.cp312-win_amd64.whl", False),
        ("demo_pkg-3.0.2.tar.gz", False),
        ("junk", False),
    ],
)
def test_only_version_specific_wheels_can_be_ruled_out(filename: str, excluded: bool) -> None:
    assert bool(UvLock().excluded(read(UV), [filename])) is excluded


def test_without_a_python_range_nothing_is_ruled_out() -> None:
    lock = edit(UV, 'requires-python = ">=3.12"\n', "")
    assert UvLock().excluded(lock, ["demo_pkg-3.0.2-cp27-cp27m-win_amd64.whl"]) == ()
