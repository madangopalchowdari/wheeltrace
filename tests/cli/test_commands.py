"""Each command, in process, with exact exit codes and clean streams."""

import json
import os
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import Result, save_bundle, save_stage
from support import (
    FIXTURES,
    LINUX,
    MAC,
    SDIST,
    TRIO,
    FakeTransport,
    bundle,
    listed,
    ok,
    record,
    registry,
    status,
)

from wheeltrace import __version__, cli, load_bundle

Run = Callable[..., Result]
Pypi = Callable[..., FakeTransport]


def test_help_and_version(run: Run) -> None:
    assert run("--version") == Result(0, f"wheeltrace {__version__}\n", "")
    assert "2 inconclusive or usage error, 130" in run("--help").out
    for command in ("demo", "init", "validate", "inventory", "capture", "check", "watch",
                    "replay", "explain", "diff", "export", "doctor"):  # fmt: skip
        assert run(command, "--help").code == 0


@pytest.mark.parametrize("args", [(), ("nope",), ("replay",), ("replay", "x", "--form", "json")])
def test_usage_errors(run: Run, args: tuple[str, ...]) -> None:
    result = run(*args)
    assert (result.code, result.out) == (2, "")
    assert "usage: wheeltrace" in result.err


# --- demo, init, validate, doctor ----------------------------------------------------------


@pytest.mark.parametrize("style", ["text", "json", "markdown"])
def test_demo_shows_two_different_next_actions(run: Run, style: str) -> None:
    result = run("demo", "--format", style)
    assert (result.code, result.err) == (0, "")
    assert "upload job log" in result.out
    assert "targeted relock" in result.out
    if style == "json":
        assert json.loads(result.out)["passed"] is True


def test_demo_fails_if_its_own_expectations_break(
    run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = tuple(replace(item, passed=False) for item in cli.run_demo())
    monkeypatch.setattr(cli, "run_demo", lambda: broken)
    result = run("demo")
    assert result.code == 2
    assert "did NOT match" in result.out


def test_init_writes_only_to_a_new_path(run: Run, tmp_path: Path) -> None:
    target = tmp_path / "wheeltrace.toml"
    assert run("init", "--output", target).code == 0
    first = target.read_bytes()
    again = run("init", "--output", target)
    assert (again.code, target.read_bytes()) == (2, first)
    assert "output_exists" in again.err
    assert run("validate", "--config", target).out.startswith("Valid manifest for demo 1.0")


def test_validate_explains_the_problem(run: Run, workspace: Path) -> None:
    config = workspace / "wheeltrace.toml"
    good = run("validate", "--config", config, "--format", "json")
    assert json.loads(good.out)["expected_files"] == 3
    config.write_text(config.read_text("utf-8") + 'deadline_s = "5"\n', "utf-8")
    bad = run("validate", "--config", config)
    assert (bad.code, bad.out) == (2, "")
    assert "(manifest.deadline_s): whole seconds, for example deadline_s = 300" in bad.err


def test_validate_warns_about_incomplete_targets(run: Run, workspace: Path) -> None:
    config = workspace / "wheeltrace.toml"
    config.write_text(
        config.read_text("utf-8") + '[[targets]]\nid = "x"\npython = "3.13"\n', "utf-8"
    )
    assert "reported as unknown: x" in run("validate", "--config", config).out


def test_tags_file_is_read_relative_to_the_manifest(
    run: Run, workspace: Path, tmp_path: Path
) -> None:
    config = workspace / "wheeltrace.toml"
    entry = '[[targets]]\nid = "x"\npython = "3.13"\ntags_file = "tags.txt"\n'
    config.write_text(config.read_text("utf-8") + entry, "utf-8")
    assert "file_not_found (tags_file)" in run("validate", "--config", config).err
    if os.name != "nt":
        (tmp_path / "outside.txt").write_text("py3-none-any", encoding="utf-8")
        (workspace / "tags.txt").symlink_to(tmp_path / "outside.txt")
        assert "unsafe_path" in run("validate", "--config", config).err
        (workspace / "tags.txt").unlink()
    (workspace / "tags.txt").write_text("py3-none-any\n", encoding="utf-8")
    assert run("validate", "--config", config).code == 0


def test_doctor(run: Run, workspace: Path) -> None:
    good = run("doctor", "--config", workspace / "wheeltrace.toml", "--format", "json")
    assert good.code == 0
    assert all(check["passed"] for check in json.loads(good.out)["checks"])
    bad = run("doctor", "--config", workspace / "missing.toml")
    assert bad.code == 2
    assert "FAIL manifest: file_not_found" in bad.out


# --- inventory -----------------------------------------------------------------------------


def test_inventory(run: Run, workspace: Path) -> None:
    dist = workspace / "dist"
    dist.mkdir()
    for name in TRIO:
        (dist / name).write_bytes(name.encode())
    (dist / "other-1.0.tar.gz").touch()
    args = ("inventory", "--config", workspace / "wheeltrace.toml", "--dist", dist)
    saved = run(*args, "--output", workspace / "new.json")
    assert (saved.code, saved.out) == (0, "")
    assert "complete: 3 file(s), 1 unrelated file(s) skipped" in saved.err
    printed = run(*args, "--no-hash", "--quiet")
    assert printed.err == ""
    assert "sha256" not in printed.out
    assert run(*args, "--output", workspace / "new.json").code == 2
    assert run(*args, "--output", workspace / "new.json", "--force").code == 0


def test_failed_inventory_is_saved_and_reported(run: Run, workspace: Path) -> None:
    config = workspace / "wheeltrace.toml"
    target = workspace / "failed.json"
    result = run("inventory", "--config", config, "--dist", workspace / "no", "--output", target)
    assert result.code == 2
    checked = run("check", "--config", config, "--build", target,
                  "--registry", workspace / "registry.json")  # fmt: skip
    assert checked.code == 2
    assert "BUILD_INCOMPLETE [directory_not_found]" in checked.out


# --- capture and watch ---------------------------------------------------------------------


def test_going_online_is_always_explicit(run: Run, workspace: Path, pypi: Pypi) -> None:
    transport = pypi(lambda _: ok(MAC))
    config = workspace / "wheeltrace.toml"
    for args in (("capture", "--project", "demo", "--version-id", "1.0"),
                 ("watch", "--config", config, "--build", workspace / "build.json")):  # fmt: skip
        result = run(*args)
        assert (result.code, result.out) == (2, "")
        assert "add --online" in result.err
    assert transport.requests == []


def test_capture(run: Run, workspace: Path, pypi: Pypi) -> None:
    transport = pypi(lambda _: ok(*TRIO))
    target = workspace / "fresh.json"
    args = ("capture", "--project", "Demo", "--version-id", "1.0", "--online", "--output", target)
    result = run(*args)
    assert (result.code, result.out) == (0, "")
    assert "SECRET-BODY" not in target.read_text("utf-8")
    assert run(*args).code == 2
    assert len(transport.requests) == 1, "an existing output must stop the command first"


@pytest.mark.parametrize(("option", "value"), [("--project", "a/b"), ("--version-id", "x y")])
def test_capture_validates_the_release(run: Run, pypi: Pypi, option: str, value: str) -> None:
    transport = pypi(lambda _: ok())
    args = {"--project": "demo", "--version-id": "1.0"} | {option: value}
    result = run("capture", "--online", *[item for pair in args.items() for item in pair])
    assert (result.code, transport.requests) == (2, [])
    assert option in result.err


def test_failed_capture_is_evidence_with_exit_2(run: Run, workspace: Path, pypi: Pypi) -> None:
    pypi(lambda _: status(500))
    args = ("capture", "--project", "demo", "--version-id", "1.0", "--online")
    result = run(*args)
    assert result.code == 2
    assert json.loads(result.out)["registry"]["observations"][0]["reason"] == "server_error"


def test_watch_saves_a_timeline_that_replays_alike(run: Run, workspace: Path, pypi: Pypi) -> None:
    pypi(lambda now: ok(*TRIO) if now > 20 else ok(MAC))
    timeline = workspace / "timeline.json"
    result = run("watch", "--config", workspace / "wheeltrace.toml", "--online", "--format", "json",
                 "--build", workspace / "build.json", "--save", timeline)  # fmt: skip
    assert result.code == 0
    assert "inconclusive at 0 s, 2 item(s) not listed" in result.err
    replayed = run("replay", timeline, "--format", "json")
    assert (replayed.code, replayed.out, replayed.err) == (0, result.out, "")


def test_watch_deadline_override_is_recorded(run: Run, workspace: Path, pypi: Pypi) -> None:
    pypi(lambda _: ok(MAC))
    result = run("watch", "--config", workspace / "wheeltrace.toml", "--online",
                 "--deadline", "30", "--interval", "10", "--format", "json",
                 "--build", workspace / "build.json")  # fmt: skip
    document = json.loads(result.out)
    assert (result.code, document["policy"]["deadline_s"]) == (1, 30)
    assert document["as_of"]["elapsed_ms"] == 30_000


def test_watch_without_a_build_only_assesses_listing(run: Run, workspace: Path, pypi: Pypi) -> None:
    pypi(lambda _: ok(*TRIO))
    base = ("watch", "--config", workspace / "wheeltrace.toml", "--online")
    assert run(*base).code == 0
    refused = run(*base, "--mode", "publisher")
    assert (refused.code, "build_required" in refused.err) == (2, True)


def test_watch_counts_from_the_release_start(run: Run, workspace: Path, pypi: Pypi) -> None:
    pypi(lambda _: ok(MAC))
    base = ("watch", "--config", workspace / "wheeltrace.toml", "--online",
            "--build", workspace / "build.json", "--release-started")  # fmt: skip
    assert run(*base, "2026-01-31T09:00:00Z").code == 1
    assert "release_started_later" in run(*base, "2026-01-31T10:00:00Z").err
    assert "--release-started" in run(*base, "yesterday").err


def test_interrupted_watch_saves_partial_evidence(run: Run, workspace: Path, pypi: Pypi) -> None:
    transport = pypi(lambda _: ok(MAC))

    def stop() -> None:
        cli._interrupt()

    transport.clock.on_sleep = stop
    timeline = workspace / "partial.json"
    result = run("watch", "--config", workspace / "wheeltrace.toml", "--online",
                 "--build", workspace / "build.json", "--save", timeline)  # fmt: skip
    assert result.code == 130
    assert "saved evidence is partial" in result.err
    saved = load_bundle(timeline.read_bytes())
    assert saved.registry is not None
    assert saved.registry.interrupted
    assert run("replay", timeline).code == 2


def test_interruption_elsewhere(run: Run, workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "load", cli._interrupt)
    result = run("replay", workspace / "run.json")
    assert result == Result(130, "", "wheeltrace: interrupted\n")


# --- check, replay, explain ----------------------------------------------------------------


def test_check_save_and_replay(run: Run, workspace: Path) -> None:
    args = ("check", "--config", workspace / "wheeltrace.toml", "--format", "json",
            "--registry", workspace / "registry.json",
            "--build", workspace / "build.json")  # fmt: skip
    saved = workspace / "saved.json"
    result = run(*args, "--save", saved)
    assert (result.code, result.err) == (0, "")
    assert run("replay", saved, "--format", "json").out == result.out
    assert "output_exists (--save)" in run(*args, "--save", saved).err


def test_check_counts_from_the_release_start(run: Run, workspace: Path) -> None:
    seen = replace(registry(listed(MAC)), started_at="2026-01-31T09:35:00Z")
    save_stage(workspace / "late.json", "registry", registry=seen)
    base = ("check", "--config", workspace / "wheeltrace.toml",
            "--build", workspace / "build.json", "--registry", workspace / "late.json")  # fmt: skip
    assert run(*base).code == 2
    assert run(*base, "--release-started", "2026-01-31T09:30:00Z").code == 1
    assert run(*base, "--release-started", "2026-01-31T09:30:01Z").code == 2
    assert "release_started_later" in run(*base, "--release-started", "2026-02-01T00:00:00Z").err
    undated = ("--registry", workspace / "registry.json", "--release-started")
    assert "started_at" in run(*base, *undated, "2026-01-31T09:30:00Z").err


def test_check_with_missing_stages_never_passes(run: Run, workspace: Path) -> None:
    base = ("check", "--config", workspace / "wheeltrace.toml")
    assert run(*base).code == 2
    assert run(*base, "--build", workspace / "build.json").code == 2
    assert run(*base, "--registry", workspace / "registry.json").code == 2
    assert run(*base, "--mode", "consumer").code == 2


@pytest.mark.parametrize(
    ("args", "code"),
    [
        (("--build", "registry.json"), "wrong_document (--build)"),
        (("--registry", "run.json"), "wrong_document (--registry)"),
        (("--build", "wheeltrace.toml"), "not_json (--build $)"),
        (("--build", "missing.json"), "file_not_found (--build)"),
        (("--build", "."), "is_a_directory (--build)"),
        (("--mode", "consumer", "--build", "build.json"), "unexpected_build"),
        (("--lock", "poetry.lock"), "unknown_lock_name"),
        (("--lock", "uv.lock"), "file_not_found (--lock)"),
        (("--save", "no/such/x.json"), "output_directory_missing (--save)"),
    ],
)
def test_check_input_problems(
    run: Run, workspace: Path, monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...], code: str
) -> None:
    monkeypatch.chdir(workspace)
    result = run("check", "--config", "wheeltrace.toml", *args, "--format", "json")
    assert result.code == 2
    assert code in result.err
    error = json.loads(result.out)
    assert error["schema"] == "wheeltrace.error"
    assert error["code"] in code


def test_check_refuses_evidence_about_another_release(run: Run, workspace: Path) -> None:
    config = workspace / "other.toml"
    config.write_text(
        'schema=1\nproject="demo"\nversion="2.0"\nexpected=["demo-2.0.tar.gz"]\n', encoding="utf-8"
    )
    result = run("check", "--config", config, "--registry", workspace / "registry.json")
    assert (result.code, result.out) == (2, "")
    assert "different_release" in result.err


def consumer(run: Run, folder: Path, lock: str, *expected: str) -> dict[str, object]:
    """Check a sanitized real lock against a snapshot that lists everything."""
    names = ", ".join(f'"{name}"' for name in expected)
    (folder / "pkg.toml").write_text(
        f'schema=1\nproject="demo-pkg"\nversion="3.0.2"\nexpected=[{names}]\n', encoding="utf-8"
    )
    from support import classify  # the shared builder is fixed to another project

    from wheeltrace.adapters.uv_lock import UvLock
    from wheeltrace.domain.models import Subject
    from wheeltrace.formats.bundles import PartialEvidence, dump_partial

    subject = Subject("demo-pkg", "3.0.2")
    full = UvLock().read((FIXTURES / "locks" / "uv-0.13.13-rev5.uv.lock").read_bytes(), subject)
    files = {record.filename: record for record in full.files}
    files |= {name: classify(name, subject) for name in expected if name not in files}
    snapshot = registry(replace(listed(), files=tuple(files.values())))
    (folder / "pkg.json").write_text(
        dump_partial(PartialEvidence("wheeltrace.registry", subject, registry=snapshot)),
        encoding="utf-8",
    )
    target = folder / ("pylock.toml" if "pylock" in lock else "uv.lock")
    shutil.copy(FIXTURES / "locks" / lock, target)
    before = target.read_bytes()
    result = run("check", "--config", folder / "pkg.toml", "--registry", folder / "pkg.json",
                 "--lock", target, "--mode", "consumer", "--format", "json")  # fmt: skip
    assert target.read_bytes() == before
    document: dict[str, object] = json.loads(result.out)
    checks = document["checks"]
    assert isinstance(checks, dict)
    return {"code": result.code, "state": checks["consumer"]["state"]}


WIN = "Demo_Pkg-3.0.2-cp313-cp313-win_amd64.whl"
WIN312 = "Demo_Pkg-3.0.2-cp312-cp312-win_amd64.whl"
PKG_MAC = "Demo_Pkg-3.0.2-cp313-cp313-macosx_11_0_arm64.whl"
NEW = "Demo_Pkg-3.0.2-cp314-cp314-win_amd64.whl"


@pytest.mark.parametrize(
    ("lock", "expected", "state", "code"),
    [
        ("uv-0.13.13-rev5.uv.lock", (WIN, PKG_MAC), "covered", 0),
        ("uv-0.13.13-rev5.uv.lock", (WIN, NEW), "lock_gap", 1),
        ("cutoff.uv.lock", (WIN, NEW), "unknown", 2),
        ("environments.uv.lock", (PKG_MAC,), "covered", 0),
        ("environments.uv.lock", (WIN,), "unknown", 2),
        ("marker-ancestor.uv.lock", (PKG_MAC,), "unknown", 2),
        ("python-312-only.uv.lock", (WIN312, WIN), "covered", 0),
        ("python-312-only.uv.lock", (WIN,), "excluded", 1),
        ("uv-export.pylock.toml", (WIN,), "covered", 0),
        ("uv-export.pylock.toml", (WIN, NEW), "unknown", 2),
        ("pip-lock.pylock.toml", (WIN,), "unknown", 2),
    ],
)
def test_consumer_diagnosis_of_real_lock_shapes(
    run: Run, tmp_path: Path, lock: str, expected: tuple[str, ...], state: str, code: int
) -> None:
    assert consumer(run, tmp_path, lock, *expected) == {"code": code, "state": state}


@pytest.mark.skipif(os.name == "nt", reason="needs POSIX permissions")
def test_an_unreadable_lock_is_recorded_as_unknown(run: Run, workspace: Path) -> None:
    lock = workspace / "uv.lock"
    lock.mkdir()
    result = run("check", "--config", workspace / "wheeltrace.toml", "--lock", lock,
                 "--registry", workspace / "registry.json", "--mode", "consumer")  # fmt: skip
    assert result.code == 2
    assert "LOCK_UNSUPPORTED [is_a_directory]" in result.out


def test_replay_of_invalid_input(run: Run, workspace: Path) -> None:
    unknown = '{"publisher":"unknown","missing":[],"consumer":"unknown"}\n'
    path = workspace / "x.json"
    for data in (b"", b"[]", b"\xff", b'{"v":1,"v":1}', b"[" * 100_000):
        path.write_bytes(data)
        result = run("replay", path, "--format", "json")
        assert (result.code, result.out) == (2, unknown)
        assert result.err.startswith("wheeltrace: invalid evidence: ")
        assert path.read_bytes() == data
    path.write_text('{"schema":"wheeltrace.evidence","schema_version":9}', encoding="utf-8")
    result = run("replay", path, "--format", "json")
    assert (result.code, json.loads(result.out)["code"]) == (2, "unsupported_schema_version")
    missing = run("replay", workspace / "missing.json")
    assert (missing.code, missing.out) == (2, "")


def test_explain(run: Run, workspace: Path) -> None:
    save_bundle(workspace / "gap.json", bundle(registry=registry(listed(MAC, at=300))))
    result = run("explain", workspace / "gap.json")
    assert result.code == 0
    assert "Next check: Read the upload job log" in result.out
    assert "registry observation 0, deadline 300 s" in result.out
    as_json = json.loads(run("explain", workspace / "gap.json", "--format", "json").out)
    assert (as_json["next_check_for"], as_json["exit_code"]) == ("UNSEEN_AT_DEADLINE", 1)
    healthy = run("explain", workspace / "run.json", "--format", "markdown")
    assert "There is no next check" in healthy.out
    assert "Basis" in run("explain", "--code", "LOCK_GAP").out
    assert "unknown_code" in run("explain", "--code", "NOPE").err
    assert "missing_argument" in run("explain").err


def test_diff(run: Run, workspace: Path) -> None:
    after = bundle(registry=registry(listed(record(MAC, yanked=True), LINUX)))
    save_bundle(workspace / "after.json", after)
    result = run("diff", workspace / "run.json", workspace / "after.json", "--format", "json")
    stage = json.loads(result.out)["stages"]["registry"]
    assert (result.code, stage["changed"], stage["missing"]) == (1, [MAC], [SDIST])
    assert run("diff", workspace / "run.json", workspace / "run.json").code == 0
    assert run("diff", workspace / "registry.json", workspace / "registry.json").code == 0
    broken = run("diff", workspace / "run.json", workspace / "wheeltrace.toml")
    assert (broken.code, "not_json (after $)" in broken.err) == (2, True)


def test_export(run: Run, workspace: Path) -> None:
    source, target = workspace / "run.json", workspace / "share.json"
    assert "redact_required" in run("export", source, "--output", target).err
    preview = run("export", source, "--redact", "--preview", "--output", target)
    assert (preview.code, target.exists()) == (0, False)
    assert "Withheld:" in preview.out
    result = run("export", source, "--redact", "--output", target)
    assert (result.code, result.out) == (0, "")
    assert run("replay", target).code == run("replay", source).code
    again = run("export", target, "--redact")
    assert (again.code, again.out) == (2, "")
    assert "already_redacted" in again.err


# --- Output --------------------------------------------------------------------------------


def test_results_can_go_to_a_file(run: Run, workspace: Path) -> None:
    target = workspace / "report.md"
    args = ("replay", workspace / "run.json", "--format", "markdown", "--output", target)
    assert run(*args) == Result(0, "", "")
    assert target.read_bytes().endswith(b"works.\n")
    assert run(*args).code == 2


def test_color_needs_a_terminal_and_permission(
    run: Run, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = ("replay", workspace / "run.json")
    assert "\x1b" not in run(*args).out
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert "Result: \x1b[32mPASS\x1b[0m (exit 0)" in run(*args).out
    assert "\x1b" not in run(*args, "--no-color").out
    monkeypatch.setenv("NO_COLOR", "1")
    assert "\x1b" not in run(*args).out


# --- Outputs never destroy evidence --------------------------------------------------------


def test_an_existing_output_is_refused_before_anything_is_saved(run: Run, workspace: Path) -> None:
    taken, saved = workspace / "taken.txt", workspace / "saved.json"
    taken.write_text("keep", encoding="utf-8")
    result = run("check", "--config", workspace / "wheeltrace.toml", "--save", saved,
                 "--output", taken)  # fmt: skip
    assert (result.code, result.out) == (2, "")
    assert "output_exists (--output)" in result.err
    assert taken.read_text("utf-8") == "keep"
    assert not saved.exists()


def test_the_report_cannot_replace_the_evidence_it_is_about(run: Run, workspace: Path) -> None:
    target = workspace / "same.json"
    result = run("check", "--config", workspace / "wheeltrace.toml", "--save", target,
                 "--output", workspace / "." / "x" / ".." / "same.json", "--force")  # fmt: skip
    assert (result.code, "same_output" in result.err) == (2, True)
    assert not target.exists()


@pytest.mark.parametrize("option", ["--save", "--output"])
def test_an_input_is_never_overwritten_even_with_force(
    run: Run, workspace: Path, option: str
) -> None:
    lock = workspace / "uv.lock"
    lock.write_bytes(b"version = 1\n")
    alias = workspace / "alias.lock"
    alias.hardlink_to(lock)
    for path in (lock, alias):
        result = run("check", "--config", workspace / "wheeltrace.toml", "--mode", "consumer",
                     "--lock", lock, option, path, "--force")  # fmt: skip
        assert (result.code, f"output_is_input ({option})" in result.err) == (2, True)
    assert lock.read_bytes() == b"version = 1\n"


@pytest.mark.parametrize("value", ["000000000000999999999999", "1" * 5000, "-1", "1.5", "\u0663"])
def test_numeric_options_stay_inside_their_bounds(run: Run, value: str) -> None:
    result = run("watch", "--config", "none.toml", f"--deadline={value}")
    assert result.code == 2
    assert "use a whole number from 0 to" in result.err


def test_explain_a_code_in_each_format(run: Run) -> None:
    document = json.loads(run("explain", "--code", "LOCK_GAP", "--format", "json").out)
    assert (document["schema"], document["code"]) == ("wheeltrace.code", "LOCK_GAP")
    assert document.keys() > {"summary", "basis", "limit", "next_check"}
    assert run("explain", "--code", "LOCK_GAP", "--format", "markdown").out.startswith("### ")
    assert run("explain", "--code", "LOCK_GAP").out.startswith("LOCK_GAP\n  What:")
