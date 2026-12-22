"""The CI wrapper keeps the verdict and shares only sanitized files."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import wheeltrace

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "examples" / "ci" / "run_check.py"
INCIDENT = ROOT / "examples" / "incident"
WORKFLOWS = [
    *(ROOT / ".github/workflows").glob("*.yml"),
    ROOT / "examples/ci/github-actions.yml",
    ROOT / "docs/release/release-workflow.yml",
]


def wrap(tmp_path: Path, *words: str, registry: str = "partial", flags: tuple[str, ...] = ()):  # type: ignore[no-untyped-def]
    command = words or (
        "check", "--config", str(INCIDENT / "wheeltrace.toml"),
        "--build", str(INCIDENT / "build.json"),
        "--registry", str(INCIDENT / f"registry-{registry}.json"),
    )  # fmt: skip
    return subprocess.run(
        [sys.executable, SCRIPT, "--share", tmp_path / "share", *flags, "--", *command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env=os.environ | {"GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md")},
    )


@pytest.mark.parametrize(
    ("registry", "flags", "expected"),
    [("complete", (), 0), ("partial", (), 1), ("partial", ("--advisory",), 0)],
)
def test_the_original_code_is_kept(
    tmp_path: Path, registry: str, flags: tuple[str, ...], expected: int
) -> None:
    result = wrap(tmp_path, registry=registry, flags=flags)
    assert result.returncode == expected, result.stderr
    original = 0 if registry == "complete" else 1
    summary = (tmp_path / "summary.md").read_text("utf-8")
    assert f"WheelTrace exit code: {original} (" in summary
    assert ("advisory" in summary) == bool(flags)
    assert (tmp_path / "share" / "report.md").read_text("utf-8") == summary


def test_only_sanitized_files_are_shared(tmp_path: Path) -> None:
    result = wrap(tmp_path)
    share = tmp_path / "share"
    assert {item.name for item in share.iterdir()} == {"evidence.redacted.json", "report.md"}
    texts = [item.read_text("utf-8") for item in share.iterdir()]
    for text in [
        *texts,
        result.stdout,
        result.stderr,
        (tmp_path / "summary.md").read_text("utf-8"),
    ]:
        assert "demo-1.0" not in text
        assert str(tmp_path) not in text
    bundle = json.loads((share / "evidence.redacted.json").read_text("utf-8"))
    assert bundle["project"] == "withheld"
    assert wheeltrace.evaluate(wheeltrace.load_bundle(json.dumps(bundle).encode())).exit_code == 1


def test_unknown_is_never_a_pass_when_required(tmp_path: Path) -> None:
    config = str(INCIDENT / "wheeltrace.toml")
    result = wrap(tmp_path, "check", "--config", config)
    assert result.returncode == 2
    assert "inconclusive" in result.stdout


def test_a_failure_before_any_evidence_is_kept_too(tmp_path: Path) -> None:
    result = wrap(tmp_path, "check", "--config", str(tmp_path / "missing.toml"))
    assert result.returncode == 2
    assert "nothing to share" in result.stdout
    (tmp_path / "share").rename(tmp_path / "old")
    (tmp_path / "share").mkdir()
    again = wrap(tmp_path, registry="complete")
    assert again.returncode == 2, "an existing folder could mix two runs"


@pytest.mark.parametrize("words", [("demo",), ("check", "--save", "x"), ("check", "--output=x")])
def test_misuse_is_refused(tmp_path: Path, words: tuple[str, ...]) -> None:
    assert wrap(tmp_path, *words).returncode == 2


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_workflow_safety(path: Path) -> None:
    yaml = pytest.importorskip("yaml")
    text = path.read_text("utf-8")
    workflow = yaml.safe_load(text)
    assert workflow["permissions"] == {}
    assert "pull_request_target" not in text
    assert "secrets." not in text
    for use in re.findall(r"uses: (.+)", text):
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+", use), use
    for name, job in workflow["jobs"].items():
        if "uses" in job:  # a called workflow sets its own time limit
            assert job["uses"].startswith("madangopalchowdari/wheeltrace-regression/")
            assert job["permissions"] == {"contents": "read"}
            assert "secrets" not in job
            continue
        assert "timeout-minutes" in job, name
        if "write" in str(job["permissions"]):
            assert (name, job["permissions"]) == ("publish", {"id-token": "write"})
            assert job["environment"] == "pypi"
        for step in job["steps"]:
            assert "${{" not in step.get("run", ""), "pass values through env"
            if "checkout" in step.get("uses", ""):
                assert step["with"]["persist-credentials"] is False
