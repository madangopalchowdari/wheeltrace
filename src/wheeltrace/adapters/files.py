"""Bounded reads and atomic writes that never overwrite by accident."""

from __future__ import annotations

import contextlib
import os
import secrets
from pathlib import Path


class FileProblem(OSError):
    """A file operation failed. code is stable and safe to print. The path is not included."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def read_bounded(path: Path, limit: int) -> bytes:
    try:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except FileNotFoundError:
        raise FileProblem("file_not_found") from None
    except IsADirectoryError:
        raise FileProblem("is_a_directory") from None
    except PermissionError:
        # Windows reports a directory this way.
        raise FileProblem("is_a_directory" if path.is_dir() else "permission_denied") from None
    except (OSError, ValueError):
        raise FileProblem("unreadable_file") from None
    if len(data) > limit:
        raise FileProblem("file_too_large")
    return data


def ensure_absent(path: Path, force: bool) -> None:
    """Fail before slow or networked work instead of after it."""
    if not force and os.path.lexists(path):
        raise FileProblem("output_exists")
    if not path.parent.is_dir():
        raise FileProblem("output_directory_missing")


def write_atomic(path: Path, text: str, force: bool = False) -> None:
    """Write UTF-8 so that readers see the whole file or nothing, readable by the owner."""
    ensure_absent(path, force)
    temporary = path.with_name(f".wheeltrace-{secrets.token_hex(8)}.tmp")
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        _publish(temporary, path, force)
    except FileProblem:
        raise
    except FileExistsError:
        raise FileProblem("output_exists") from None
    except PermissionError:
        raise FileProblem("permission_denied") from None
    except OSError:
        raise FileProblem("write_failed") from None
    finally:
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)


def _publish(temporary: Path, path: Path, force: bool) -> None:
    if force:
        temporary.replace(path)
    elif os.name == "nt":
        temporary.rename(path)  # refuses an existing target on Windows
    else:
        try:
            os.link(temporary, path)  # fails if the target appeared meanwhile
        except FileExistsError:
            raise
        except OSError:
            # Some file systems have no hard links. Claim the name, then replace it.
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
            temporary.replace(path)
