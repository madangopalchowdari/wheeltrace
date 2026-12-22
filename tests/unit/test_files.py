"""Reads are bounded, writes are atomic, and nothing is overwritten by accident."""

import os
import stat
from pathlib import Path

import pytest

from wheeltrace.adapters import files
from wheeltrace.adapters.files import FileProblem, read_bounded, write_atomic


def leftovers(folder: Path) -> list[str]:
    return [item.name for item in folder.iterdir() if item.name.startswith(".wheeltrace-")]


def test_reads_are_bounded(tmp_path: Path) -> None:
    path = tmp_path / "x"
    path.write_bytes(b"12345")
    assert read_bounded(path, 5) == b"12345"
    with pytest.raises(FileProblem, match="file_too_large"):
        read_bounded(path, 4)


def test_read_problems_have_stable_codes_and_no_path(tmp_path: Path) -> None:
    for path, code in (
        (tmp_path / "missing", "file_not_found"),
        (tmp_path, "is_a_directory"),
        (tmp_path / "nul\0name", "unreadable_file"),
    ):
        with pytest.raises(FileProblem) as caught:
            read_bounded(path, 5)
        assert str(caught.value) == code


@pytest.mark.parametrize(
    ("raised", "code"), [(PermissionError, "permission_denied"), (OSError, "unreadable_file")]
)
def test_other_read_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raised: type[OSError], code: str
) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise raised

    monkeypatch.setattr(Path, "open", refuse)
    with pytest.raises(FileProblem, match=code):
        read_bounded(tmp_path / "x", 5)


def test_a_write_is_private_and_leaves_nothing_behind(tmp_path: Path) -> None:
    path = tmp_path / "out.json"
    write_atomic(path, "café\n")
    assert path.read_bytes() == "café\n".encode()
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert leftovers(tmp_path) == []


def test_an_existing_file_or_dangling_link_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "out"
    path.write_text("keep", encoding="utf-8")
    with pytest.raises(FileProblem, match="output_exists"):
        write_atomic(path, "new")
    assert path.read_text("utf-8") == "keep"
    write_atomic(path, "new", force=True)
    assert path.read_text("utf-8") == "new"
    if os.name == "posix":
        (tmp_path / "link").symlink_to(tmp_path / "nowhere")
        with pytest.raises(FileProblem, match="output_exists"):
            write_atomic(tmp_path / "link", "new")
        assert not (tmp_path / "nowhere").exists()


def test_a_missing_directory_is_reported_before_any_work(tmp_path: Path) -> None:
    with pytest.raises(FileProblem, match="output_directory_missing"):
        write_atomic(tmp_path / "a" / "b", "x")


@pytest.mark.skipif(os.name == "nt", reason="Windows renames instead of linking")
def test_a_file_that_appears_during_the_write_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "out"
    real = os.link

    def racing(source: Path, target: Path) -> None:
        path.write_text("theirs", encoding="utf-8")
        real(source, target)

    monkeypatch.setattr(os, "link", racing)
    with pytest.raises(FileProblem, match="output_exists"):
        write_atomic(path, "ours")
    assert path.read_text("utf-8") == "theirs"
    assert leftovers(tmp_path) == []


@pytest.mark.skipif(os.name == "nt", reason="Windows renames instead of linking")
def test_a_file_system_without_hard_links_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unsupported(*_: object) -> None:
        raise OSError

    monkeypatch.setattr(os, "link", unsupported)
    write_atomic(tmp_path / "out", "x")
    assert (tmp_path / "out").read_text("utf-8") == "x"
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize(
    ("raised", "code"),
    [
        (PermissionError(), "permission_denied"),
        (OSError(), "write_failed"),
        (FileProblem("write_failed"), "write_failed"),
    ],
)
def test_a_failed_write_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raised: OSError, code: str
) -> None:
    def refuse(*_: object) -> None:
        raise raised

    path = tmp_path / "out"
    path.write_text("keep", encoding="utf-8")
    monkeypatch.setattr(files, "_publish", refuse)
    with pytest.raises(FileProblem, match=code):
        write_atomic(path, "new", force=True)
    assert path.read_text("utf-8") == "keep"
    assert leftovers(tmp_path) == []
