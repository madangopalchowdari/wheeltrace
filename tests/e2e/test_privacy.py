"""Conspicuous fake secrets must never reach shared output, logs or CI annotations."""

import json
import os
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import Result
from support import FakeTransport, ok, pypi_file, status

Run = Callable[..., Result]
PROJECT = "fake-secret-project"
VERSION = "98.76.54"
WHEEL = f"fake_secret_project-{VERSION}-cp313-cp313-macosx_11_0_arm64.whl"
OTHER = f"fake_secret_project-{VERSION}-py3-none-any.whl"
TOKEN = "pypi-FAKETOKEN0123456789"
USER = "fakeusername"
MARKUP = "<img src=x onerror=alert(1)>"
SECRETS = (
    PROJECT, "fake_secret_project", VERSION, TOKEN, USER, "fake-host.internal", MARKUP, "onerror",
    "files.pythonhosted.org", "d00dfeed", "macosx_11_0", "secret-target", "\x1b",
)  # fmt: skip


@pytest.fixture
def incident(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pypi: Callable[..., FakeTransport]
) -> Path:
    """A release whose every free-text field is hostile, below a private-looking path."""
    monkeypatch.setenv("TWINE_PASSWORD", TOKEN)
    monkeypatch.setenv("UV_PUBLISH_TOKEN", TOKEN)
    folder = tmp_path / "home" / USER / "fake-host.internal"
    (folder / "dist").mkdir(parents=True)
    for name in (WHEEL, OTHER):
        (folder / "dist" / name).write_bytes(TOKEN.encode())
    (folder / "wheeltrace.toml").write_text(
        f'schema=1\nproject="{PROJECT}"\nversion="{VERSION}"\nexpected=["{WHEEL}","{OTHER}"]\n'
        "[policy]\nverify_content=true\n"
        '[[targets]]\nid="secret-target"\npython="3.13"\nplatform="macosx_14_0_arm64"\n',
        encoding="utf-8",
    )
    (folder / "uv.lock").write_text(
        'version = 1\nrevision = 5\nrequires-python = ">=3.13"\n'
        f'[[package]]\nname = "{PROJECT}"\nversion = "{VERSION}"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
        f'wheels = [{{ url = "https://files.pythonhosted.org/{USER}/{OTHER}" }}]\n',
        encoding="utf-8",
    )
    entries = [
        pypi_file(OTHER, digests={"sha256": "d00dfeed" * 8}, requires_python=MARKUP,
                  comment_text=TOKEN, yanked_reason=f"\x1b[2J::error::{TOKEN}"),
    ]  # fmt: skip
    info = {"name": PROJECT, "version": VERSION, "author_email": USER, "description": MARKUP}
    pypi(lambda _: ok(*entries, **info))
    return folder


def assert_clean(text: str) -> None:
    for secret in SECRETS:
        assert secret not in text, f"{secret!r} leaked"
    assert not any(line.startswith(("::", "##[")) for line in text.splitlines())


def test_nothing_private_reaches_a_shared_bundle_or_the_logs(run: Run, incident: Path) -> None:
    config, build, seen = incident / "wheeltrace.toml", incident / "b.json", incident / "r.json"
    logs = []
    logs.append(
        run("inventory", "--config", config, "--dist", incident / "dist", "--output", build)
    )
    logs.append(run("capture", "--project", PROJECT, "--version-id", VERSION, "--online",
                    "--output", seen))  # fmt: skip
    saved = incident / "run.json"
    logs.append(run("check", "--config", config, "--build", build, "--registry", seen, "--save",
                    saved, "--lock", incident / "uv.lock", "--quiet",
                    "--output", incident / "report.txt"))  # fmt: skip
    shared = incident / "share.json"
    logs.append(run("export", saved, "--redact", "--output", shared))
    for log in logs:
        assert_clean(log.out + log.err)
    assert_clean(shared.read_text("utf-8"))

    for command in ("replay", "explain"):
        for style in ("text", "json", "markdown"):
            original = run(command, saved, "--format", style)
            result = run(command, shared, "--format", style)
            assert_clean(result.out + result.err)
            assert result.code == original.code
    # The local, unshared files must not keep more than they need either.
    local = "".join(path.read_text("utf-8") for path in (build, seen, saved))
    for secret in (TOKEN, USER, MARKUP, "https://", "\x1b"):
        assert secret not in local


@pytest.mark.parametrize(
    "answer",
    [
        status(302, location=f"https://{USER}:{TOKEN}@fake-host.internal/"),
        status(500, x_debug=TOKEN),
        ok(f"{TOKEN} {MARKUP}.whl"),
    ],
)
def test_failures_name_a_reason_and_never_the_content(
    run: Run, incident: Path, pypi: Callable[..., FakeTransport], answer: object
) -> None:
    pypi(lambda _: answer)
    result = run("capture", "--project", PROJECT, "--version-id", VERSION, "--online",
                 "--output", incident / "failed.json")  # fmt: skip
    assert result.code == 2
    assert_clean(result.err)
    assert TOKEN not in (incident / "failed.json").read_text("utf-8")


def test_diagnostics_never_repeat_hostile_input(run: Run, incident: Path) -> None:
    path = incident / "bad.json"
    documents = [
        {"schema": "wheeltrace.evidence", "schema_version": 1, f"\x1b[31m{TOKEN} {USER}": 1},
        {"schema": TOKEN},
        {"v": 1, "origin": TOKEN},
        {"v": 1, "origin": "synthetic", "expected": [f"::error::{TOKEN}"]},
    ]
    for document in documents:
        path.write_text(json.dumps(document), encoding="utf-8")
        for command in ("replay", "explain", "export"):
            extra = ("--redact",) if command == "export" else ()
            result = run(command, path, *extra)
            assert result.code == 2
            assert_clean(result.out + result.err)
    config = incident / "bad.toml"
    config.write_text(
        f'schema = 1\nproject = "{TOKEN} \\u001b[31m"\nversion = "{USER}"', encoding="utf-8"
    )
    assert_clean(run("validate", "--config", config).err)
    config.write_text(f"schema = {TOKEN}", encoding="utf-8")
    assert_clean(run("validate", "--config", config).err)


def test_a_shared_bundle_replays_far_from_its_origin(
    run: Run, incident: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, saved = incident / "wheeltrace.toml", incident / "run.json"
    run("capture", "--project", PROJECT, "--version-id", VERSION, "--online",
        "--output", incident / "r.json")  # fmt: skip
    run("check", "--config", config, "--mode", "consumer", "--registry", incident / "r.json",
        "--save", saved)  # fmt: skip
    text = run("export", saved, "--redact", "--quiet").out
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "share.json").write_text(text, "utf-8")
    expected = run("replay", saved).code
    incident.rename(tmp_path / "gone")
    monkeypatch.chdir(elsewhere)
    monkeypatch.setattr(os, "environ", dict(os.environ))
    assert run("replay", "share.json").code == expected
    assert replace(run("replay", "share.json"), out="").err == ""
