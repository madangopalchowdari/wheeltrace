"""Machine-readable reports. Key order and codes are stable within a schema version."""

from __future__ import annotations

from wheeltrace.domain.findings import CATALOGUE
from wheeltrace.domain.models import CompactDecision, Diff, Finding, Report
from wheeltrace.formats.bundles import policy_out
from wheeltrace.formats.compact import dump_decision
from wheeltrace.formats.migrations import DIFF, ERROR, REPORT
from wheeltrace.formats.strict import encode_json

EXPLANATION = "wheeltrace.explanation"
CODE = "wheeltrace.code"


def _finding(finding: Finding) -> dict[str, object]:
    text = CATALOGUE[finding.code]
    return {
        "code": finding.code,
        "axis": finding.axis.value,
        "severity": finding.severity.value,
        "ids": list(finding.ids),
        "observations": list(finding.observations),
        "reason": finding.reason,
        "summary": text.summary,
        "basis": text.basis,
        "limit": text.limit,
        "next_check": text.next_check,
    }


def render_code(name: str) -> str:
    text = CATALOGUE[name]
    return encode_json(
        {
            "schema": CODE,
            "schema_version": 1,
            "code": name,
            "summary": text.summary,
            "basis": text.basis,
            "limit": text.limit,
            "next_check": text.next_check,
        }
    )


def _compact(decision: CompactDecision | None) -> dict[str, object] | None:
    if decision is None:
        return None
    return {
        "publisher": decision.publisher,
        "missing": list(decision.missing),
        "consumer": decision.consumer,
    }


def _identity(schema: str, report: Report) -> dict[str, object]:
    return {
        "schema": schema,
        "schema_version": 1,
        "project": report.subject.project,
        "version": report.subject.version,
        "origin": report.origin.value,
        "redacted": report.redacted,
        "outcome": report.outcome.value,
        "exit_code": report.exit_code,
    }


def render_report(report: Report) -> str:
    as_of = report.as_of
    return encode_json(
        _identity(REPORT, report)
        | {
            "policy": policy_out(report.policy),
            "as_of": None
            if as_of is None
            else {
                "observation": as_of.observation,
                "elapsed_ms": as_of.elapsed_ms,
                "observed_at": as_of.observed_at,
            },
            "checks": {
                result.axis.value: {"state": result.state.value, "outcome": result.outcome.value}
                for result in report.axes
            },
            "missing": list(report.missing),
            "findings": [_finding(finding) for finding in report.findings],
            "timeline": [
                {
                    "observation": event.observation,
                    "elapsed_ms": event.elapsed_ms,
                    "event": event.kind,
                    "ids": list(event.ids),
                    "reason": event.reason,
                }
                for event in report.timeline
            ],
            "compact": _compact(report.compact),
        }
    )


def render_explanation(report: Report) -> str:
    reasons = [_finding(finding) for finding in report.findings]
    decisive = [reason for reason in reasons if reason["severity"] != "note"]
    first = decisive[0] if decisive else None
    return encode_json(
        _identity(EXPLANATION, report)
        | {
            "next_check": first["next_check"] if first else None,
            "next_check_for": first["code"] if first else None,
            "findings": reasons,
        }
    )


def render_diff(diff: Diff) -> str:
    return encode_json(
        {
            "schema": DIFF,
            "schema_version": 1,
            "comparable": diff.comparable,
            "reason": diff.reason,
            "project": diff.subject.project if diff.subject else None,
            "version": diff.subject.version if diff.subject else None,
            "outcome_before": diff.outcome_before.value if diff.outcome_before else None,
            "outcome_after": diff.outcome_after.value if diff.outcome_after else None,
            "stages": {
                stage.stage: {
                    "assessed": stage.assessed,
                    "reason": stage.reason,
                    "added": list(stage.added),
                    "newly_observed": list(stage.newly_observed),
                    "missing": list(stage.missing),
                    "changed": list(stage.changed),
                }
                for stage in diff.stages
            },
        }
    )


def render_decision(decision: CompactDecision) -> str:
    return dump_decision(decision)


def render_error(code: str, path: str) -> str:
    return encode_json({"schema": ERROR, "schema_version": 1, "code": code, "path": path})
