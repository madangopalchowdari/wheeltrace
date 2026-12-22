"""Installed entry points in real processes: parity, pipes, encodings and permissions."""

import os
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = shutil.which("wheeltrace", path=str(Path(sys.executable).parent))
MODULE = [sys.executable, "-m", "wheeltrace"]


def execute(
    command: list[str], *args: str | Path, **options: object
) -> subprocess.CompletedProcess[bytes]:
    full = [*command, *(str(arg) for arg in args)]
    return subprocess.run(full, capture_output=True, check=False, timeout=60, **options)  # type: ignore[call-overload,no-any-return]


@pytest.mark.parametrize(
    "args", [("--version",), ("--help",), ("demo",), ("replay",), ("replay", "missing.json")]
)
def test_both_entry_points_behave_alike(args: tuple[str, ...]) -> None:
    assert SCRIPT is not None, "install the project first"
    script, module = execute([SCRIPT], *args), execute(MODULE, *args)
    assert (script.returncode, script.stdout, script.stderr) == (
        module.returncode,
        module.stdout,
        module.stderr,
    )


def test_output_is_utf8_with_lf_whatever_the_locale(workspace: Path) -> None:
    env = os.environ | {"LC_ALL": "C", "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"}
    done = execute(MODULE, "replay", workspace / "run.json", "--format", "json", env=env)
    assert done.returncode == 0
    assert done.stdout.count(b"\n") == 1
    assert b"\r" not in done.stdout


def test_piped_output_has_no_color_even_when_forced(workspace: Path) -> None:
    env = os.environ | {"FORCE_COLOR": "1"}
    assert b"\x1b" not in execute(MODULE, "replay", workspace / "run.json", env=env).stdout


@pytest.mark.skipif(os.name == "nt", reason="uses a POSIX pipe")
def test_a_closed_pipe_keeps_the_verdict_and_stays_quiet(workspace: Path) -> None:
    reader, writer = os.pipe()
    os.close(reader)
    process = subprocess.run(
        [*MODULE, "replay", str(workspace / "run.json")],
        stdout=writer, stderr=subprocess.PIPE, check=False, timeout=60,
    )  # fmt: skip
    os.close(writer)
    assert (process.returncode, process.stderr) == (0, b"")


@pytest.mark.skipif(os.name == "nt", reason="needs POSIX permissions")
def test_saved_evidence_is_private_and_read_only_directories_fail_safely(workspace: Path) -> None:
    target = workspace / "share.json"
    assert (
        execute(MODULE, "export", workspace / "run.json", "--redact", "--output", target).returncode
        == 0
    )
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert not list(workspace.glob(".wheeltrace-*"))
    locked = workspace / "locked"
    locked.mkdir(mode=0o500)
    if os.geteuid() != 0:
        done = execute(MODULE, "replay", workspace / "run.json", "--output", locked / "x")
        assert done.returncode == 2
        assert b"permission_denied" in done.stderr
        assert str(workspace).encode() not in done.stderr


@pytest.mark.skipif(os.name == "nt", reason="sends POSIX signals")
@pytest.mark.parametrize("sent", [signal.SIGINT, signal.SIGTERM])
def test_a_signal_during_watch_saves_evidence(workspace: Path, sent: signal.Signals) -> None:
    # A stub transport answers "not found" at once, so the process is asleep when stopped.
    program = (
        "import sys\n"
        "from wheeltrace import cli\n"
        "from wheeltrace.adapters.http import Response\n"
        "class Stub:\n"
        "    def get(self, path, headers, budget_s): return Response(404, {}, b'')\n"
        "cli.https_transport = lambda host: Stub()\n"
        "sys.argv[0] = 'wheeltrace'\n"
        "cli.entry()\n"
    )
    saved = workspace / "timeline.json"
    process = subprocess.Popen(
        [sys.executable, "-c", program, "watch", "--online", "--config",
         str(workspace / "wheeltrace.toml"), "--build", str(workspace / "build.json"),
         "--save", str(saved)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )  # fmt: skip
    assert process.stderr is not None
    assert b"0 s" in process.stderr.readline()
    time.sleep(0.2)
    process.send_signal(sent)
    process.communicate(timeout=30)
    assert process.returncode == 130
    assert b'"interrupted":true' in saved.read_bytes()
