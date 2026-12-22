"""Replay two bundled synthetic incidents that need different next actions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.resources import files

from wheeltrace.application.replay import load_bundle
from wheeltrace.domain.models import Report
from wheeltrace.domain.verdicts import evaluate


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    story: str
    report: Report
    passed: bool


def run_demo() -> tuple[Scenario, ...]:
    folder = files("wheeltrace.resources") / "demo"
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    scenarios = []
    for entry in index:
        report = evaluate(load_bundle((folder / entry["file"]).read_bytes()))
        codes = [finding.code for finding in report.findings if finding.severity != "note"]
        passed = report.exit_code == entry["exit_code"] and codes == entry["findings"]
        scenarios.append(Scenario(entry["name"], entry["story"], report, passed))
    return tuple(scenarios)
