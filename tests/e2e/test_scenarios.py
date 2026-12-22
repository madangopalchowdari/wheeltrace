"""Whole incidents through the command line, with synthetic evidence."""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import Result, save_bundle
from support import (
    LINUX,
    MAC,
    SDIST,
    TRIO,
    WINDOWS,
    built,
    bundle,
    failed,
    listed,
    locked,
    record,
    registry,
)

from wheeltrace.domain.models import EvidenceBundle, Policy

Run = Callable[..., Result]
GOLDEN = Path(__file__).parents[1] / "golden"
DIGEST = {"sha256": "a" * 64}
FIFTH = "demo-1.0-1-cp313-cp313-win_amd64.whl"  # a wrong build number, so the count still fits

SCENARIOS: dict[str, tuple[EvidenceBundle, int, str | None]] = {
    "complete release": (bundle(), 0, None),
    "partial upload": (bundle(registry=registry(listed(MAC, at=300))), 1, "UNSEEN_AT_DEADLINE"),
    "partial upload that completed": (
        bundle(registry=registry(listed(MAC), failed(at=15), listed(*TRIO, at=30))),
        0,
        None,
    ),
    "stale lock": (bundle(lock=locked(MAC)), 1, "LOCK_GAP"),
    "misidentified file": (
        bundle(
            requirements=replace(bundle().requirements, files=(*TRIO, WINDOWS)),
            build=built(*TRIO, WINDOWS),
            registry=registry(listed(*TRIO, FIFTH, at=300)),
        ),
        1,
        "UNSEEN_AT_DEADLINE",
    ),
    "failed inventory": (bundle(build=built(status="failed")), 2, "BUILD_INCOMPLETE"),
    "yanked file": (
        bundle(registry=registry(listed(record(MAC, yanked=True), LINUX, SDIST))),
        1,
        "YANKED",
    ),
    "metadata-only mismatch": (
        bundle(
            policy=Policy(verify_content=True),
            build=built(*(record(name, size=1, **DIGEST) for name in TRIO)),
            registry=registry(listed(*(record(name, size=2, **DIGEST) for name in TRIO))),
        ),
        2,
        "CONTENT_CONFLICT",
    ),
    "interrupted watch": (
        bundle(registry=replace(registry(listed(MAC)), interrupted=True)),
        2,
        "PENDING",
    ),
    "intentional exclusion": (bundle(lock=locked(LINUX, SDIST, excluded=[MAC])), 0, None),
    "unsupported filter": (
        bundle(lock=locked(MAC, filters=["environments"])),
        2,
        "LOCK_FILTER_UNDECIDED",
    ),
    "contradictory records": (bundle(build=built(MAC)), 2, "LISTED_NOT_BUILT"),
}


@pytest.mark.parametrize("name", SCENARIOS)
def test_scenario(run: Run, tmp_path: Path, name: str) -> None:
    evidence, code, decisive = SCENARIOS[name]
    path, shared = tmp_path / "run.json", tmp_path / "share.json"
    save_bundle(path, evidence)
    before = path.read_bytes()

    replayed = run("replay", path, "--format", "json")
    assert replayed.code == code
    explained = json.loads(run("explain", path, "--format", "json").out)
    assert explained["next_check_for"] == decisive

    # The shared copy tells the same story to someone without the original.
    assert run("export", path, "--redact", "--output", shared).code == 0
    path.unlink()
    assert run("replay", shared).code == code
    shared_story = json.loads(run("explain", shared, "--format", "json").out)
    assert shared_story["next_check_for"] == decisive
    assert shared_story["next_check"] == explained["next_check"]
    path.write_bytes(before)


def test_before_and_after_a_repair(run: Run, tmp_path: Path) -> None:
    save_bundle(tmp_path / "before.json", bundle(registry=registry(listed(MAC, at=300))))
    save_bundle(tmp_path / "after.json", bundle())
    result = run("diff", tmp_path / "before.json", tmp_path / "after.json")
    assert result.code == 1
    assert "Result: gap -> pass" in result.out
    assert result.out.count("newly observed:") == 2


def test_an_equal_count_of_files_does_not_hide_a_wrong_one(run: Run, tmp_path: Path) -> None:
    save_bundle(tmp_path / "run.json", SCENARIOS["misidentified file"][0])
    report: dict[str, Any] = json.loads(
        run("replay", tmp_path / "run.json", "--format", "json").out
    )
    assert report["missing"] == [WINDOWS]
    notes = {item["code"]: item["ids"] for item in report["findings"]}
    assert notes["UNEXPECTED_LISTED"] == [FIFTH]


def test_a_bundle_from_the_first_release_still_replays_identically(run: Run) -> None:
    """Never regenerate these files. A difference here breaks saved evidence."""
    result = run("replay", GOLDEN / "evidence-v1.json", "--format", "json")
    assert result.code == 1
    assert json.loads(result.out) == json.loads((GOLDEN / "report-v1.json").read_text("utf-8"))
    shared = run("replay", GOLDEN / "redacted-v1.json", "--format", "json")
    assert shared.code == 1
