"""Black-box acceptance: every supplied case, through a real subprocess.

cases.json was authored outside this repository. Do not edit it to make a change pass.
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

CASES: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent / "cases.json").read_text(encoding="utf-8")
)


def test_the_supplied_suite_is_complete() -> None:
    assert len(CASES) == 34
    assert len({case["id"] for case in CASES}) == 34


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_case(case: dict[str, Any], tmp_path: Path) -> None:
    # A neutral name: the implementation must not be able to key on the case id.
    source = tmp_path / "input.json"
    source.write_text(json.dumps(case["input"]), encoding="utf-8")
    before = source.read_bytes()
    done = subprocess.run(
        [sys.executable, "-m", "wheeltrace", "replay", str(source), "--format", "json"],
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert done.stdout.replace(b"\r\n", b"\n").decode() == case["expected_stdout"]
    assert done.returncode == case["expected_exit"]
    assert source.read_bytes() == before
