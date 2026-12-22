import hashlib
import os
from pathlib import Path

import pytest
from support import DEMO, LINUX, MAC, SDIST, FakeClock

from wheeltrace.adapters import dist
from wheeltrace.adapters.dist import DistDirectory
from wheeltrace.domain.models import BuildEvidence


def collect(folder: Path, hashing: bool = True) -> BuildEvidence:
    return DistDirectory(folder, FakeClock(), hashing).collect(DEMO)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "my dist é"
    path.mkdir()
    (path / MAC).write_bytes(b"mac")
    (path / SDIST).write_bytes(b"")
    return path


def test_names_sizes_and_digests(folder: Path) -> None:
    build = collect(folder)
    assert (build.status, build.reason, build.skipped) == ("complete", None, 0)
    mac, sdist = build.files
    assert (mac.filename, mac.size) == (MAC, 3)
    assert mac.sha256 == hashlib.sha256(b"mac").hexdigest()
    assert (sdist.filename, sdist.size) == (SDIST, 0)


def test_hashing_is_optional(folder: Path) -> None:
    assert [item.sha256 for item in collect(folder, hashing=False).files] == [None, None]


def test_unrelated_entries_are_not_evidence(folder: Path) -> None:
    (folder / "other-1.0-py3-none-any.whl").touch()
    (folder / "demo-2.0.tar.gz").touch()
    (folder / "broken.whl").touch()
    (folder / "notes.txt").touch()
    (folder / LINUX).mkdir()
    build = collect(folder)
    assert (len(build.files), build.skipped, build.status) == (2, 3, "complete")


@pytest.mark.skipif(os.name == "nt", reason="creating symlinks needs a privilege on Windows")
def test_symlinks_are_ignored(folder: Path, tmp_path: Path) -> None:
    (tmp_path / "elsewhere").write_bytes(b"secret")
    (folder / LINUX).symlink_to(tmp_path / "elsewhere")
    assert LINUX not in {item.filename for item in collect(folder).files}


def test_missing_and_wrong_directories(folder: Path, tmp_path: Path) -> None:
    assert collect(tmp_path / "none").reason == "directory_not_found"
    assert collect(folder / MAC).reason in ("not_a_directory", "directory_unreadable")
    assert collect(tmp_path / "none").status == "failed"


def test_an_empty_directory_is_complete_evidence(tmp_path: Path) -> None:
    assert (collect(tmp_path).status, collect(tmp_path).files) == ("complete", ())


def test_too_many_files(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dist, "MAX_FILES", 1)
    assert collect(folder).reason == "too_many_files"


class Meddler:
    """Runs an action the first time the inventory hashes something."""

    def __init__(self, action: object) -> None:
        self.action = action

    def __call__(self) -> object:
        action, self.action = self.action, None
        if action is not None:
            action()  # type: ignore[operator]
        return hashlib.new("sha256")


@pytest.mark.parametrize("change", ["grow", "replace", "remove", "add"])
def test_a_directory_that_changes_is_partial(
    folder: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    def act() -> None:
        if change == "grow":
            with (folder / MAC).open("ab") as stream:
                stream.write(b"more")
        elif change == "replace":
            (folder / "new").write_bytes(b"new")
            (folder / "new").replace(folder / MAC)
        elif change == "remove":
            (folder / MAC).unlink()
        else:
            (folder / LINUX).touch()

    if os.name == "nt" and change in ("replace", "remove"):
        pytest.skip("Windows does not replace open files")
    monkeypatch.setattr(dist.hashlib, "sha256", Meddler(act))
    build = collect(folder)
    assert (build.status, build.reason) == ("partial", "changed_during_collection")
    assert (MAC in {item.filename for item in build.files}) == (change == "add")


@pytest.mark.skipif(
    os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs POSIX permissions and a normal user",
)
def test_unreadable_files_and_directories(folder: Path) -> None:
    (folder / MAC).chmod(0)
    assert (collect(folder).status, collect(folder).reason) == ("partial", "file_unreadable")
    folder.chmod(0)
    try:
        assert collect(folder).reason == "directory_unreadable"
    finally:
        folder.chmod(0o700)
