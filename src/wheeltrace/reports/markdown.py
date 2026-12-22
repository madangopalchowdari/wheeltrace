"""Markdown reports for job summaries and issues."""

from __future__ import annotations

from wheeltrace.domain.findings import CATALOGUE
from wheeltrace.domain.models import CompactDecision, Diff, Report
from wheeltrace.reports.escape import code, markdown
from wheeltrace.reports.text import (
    LISTING_LIMIT,
    MAX_EVENTS,
    capped,
    decisive,
    evidence_reference,
    labels,
    seconds,
)


def _items(ids: tuple[str, ...], indent: str = "") -> list[str]:
    return [f"{indent}- {code(item)}" for item in capped(ids)]


def _title(report: Report) -> list[str]:
    subject = f"{code(report.subject.project)} {code(report.subject.version)}"
    return [
        f"## WheelTrace: {report.outcome.value}",
        "",
        f"Release {subject}, {labels(report)}, exit code {report.exit_code}.",
    ]


def render_report(report: Report) -> str:
    lines = [*_title(report), "", "| Check | State | Outcome |", "| --- | --- | --- |"]
    lines += [
        f"| {result.axis.value} | {code(result.state.value)} | {result.outcome.value} |"
        for result in report.axes
    ]
    if report.as_of is not None:
        as_of = report.as_of
        when = f" at {code(as_of.observed_at)}" if as_of.observed_at else ""
        lines += [
            "",
            f"Registry state as of observation {as_of.observation}{when}, "
            f"{seconds(as_of.elapsed_ms)} after the start.",
        ]
    if report.findings:
        lines += ["", "### Findings", ""]
        for finding in report.findings:
            reason = f" ({code(finding.reason)})" if finding.reason else ""
            summary = CATALOGUE[finding.code].summary
            lines.append(f"- **{finding.severity.value}** {code(finding.code)}{reason}: {summary}")
            lines += _items(finding.ids, "  ")
    first = next(iter(decisive(report)), None)
    if first is not None:
        lines += ["", "### Next check", "", markdown(CATALOGUE[first.code].next_check)]
    return "\n".join([*lines, "", LISTING_LIMIT])


def render_explanation(report: Report) -> str:
    lines = _title(report)
    reasons = decisive(report)
    if not reasons:
        lines += ["", "Every requested check passed. There is no next check."]
    for number, finding in enumerate(reasons, 1):
        text = CATALOGUE[finding.code]
        lines += [
            "",
            f"### {number}. {code(finding.code)} ({finding.severity.value})",
            "",
            text.summary,
            "",
            *_items(finding.ids),
            *([""] if finding.ids else []),
            f"- **Basis:** {markdown(text.basis)}",
            f"- **Evidence:** {markdown(evidence_reference(report, finding))}",
            f"- **Limit:** {markdown(text.limit)}",
            f"- **Next check:** {markdown(text.next_check)}",
        ]
    if report.timeline:
        lines += ["", "### Timeline", "", "| Elapsed | Observation | Event | Files | Reason |"]
        lines.append("| --- | --- | --- | --- | --- |")
        lines += [
            f"| {seconds(event.elapsed_ms)} | {event.observation} | {code(event.kind)} "
            f"| {len(event.ids)} | {code(event.reason) if event.reason else ''} |"
            for event in report.timeline[:MAX_EVENTS]
        ]
        if len(report.timeline) > MAX_EVENTS:
            lines += ["", f"{len(report.timeline) - MAX_EVENTS} more events are not shown."]
    return "\n".join([*lines, "", LISTING_LIMIT])


def render_code(name: str) -> str:
    text = CATALOGUE[name]
    return "\n".join(
        [
            f"### {code(name)}",
            "",
            markdown(text.summary),
            "",
            f"- **Basis:** {markdown(text.basis)}",
            f"- **Limit:** {markdown(text.limit)}",
            f"- **Next check:** {markdown(text.next_check)}",
        ]
    )


def render_diff(diff: Diff) -> str:
    if not diff.comparable:
        return f"## WheelTrace diff\n\nNot comparable: {code(diff.reason or 'unknown')}"
    lines = ["## WheelTrace diff"]
    if diff.subject:
        lines += ["", f"Release {code(diff.subject.project)} {code(diff.subject.version)}."]
    if diff.outcome_before and diff.outcome_after:
        lines += ["", f"Outcome: {diff.outcome_before.value} to {diff.outcome_after.value}."]
    for stage in diff.stages:
        lines += ["", f"### {stage.stage.capitalize()}", ""]
        if not stage.assessed:
            lines.append(f"Unassessed: {code(stage.reason or '')}")
            continue
        if not stage.differs:
            lines.append("No change.")
        for label, ids in (
            ("added", stage.added),
            ("newly observed", stage.newly_observed),
            ("missing", stage.missing),
            ("changed", stage.changed),
        ):
            lines += [f"- {label}: {code(item)}" for item in capped(ids)]
    return "\n".join(lines)


def render_decision(decision: CompactDecision) -> str:
    missing = ", ".join(code(item) for item in capped(decision.missing)) or "none"
    return "\n".join(
        [
            "| Publisher | Missing | Consumer |",
            "| --- | --- | --- |",
            f"| {code(decision.publisher)} | {missing} | {code(decision.consumer)} |",
        ]
    )
