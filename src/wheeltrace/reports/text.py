"""Plain-text reports: ASCII only, no meaning carried by color."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from wheeltrace.domain.findings import CATALOGUE
from wheeltrace.domain.models import CompactDecision, Diff, Finding, Report, Severity
from wheeltrace.reports.escape import plain

MAX_IDS = 20
MAX_EVENTS = 40
LISTING_LIMIT = (
    "A listed file was available when observed. This does not show that it installs or works."
)


def capped(ids: Iterable[str], limit: int = MAX_IDS) -> Iterator[str]:
    items = list(ids)
    yield from items[:limit]
    if len(items) > limit:
        yield f"... and {len(items) - limit} more (use --format json for all)"


def seconds(milliseconds: int) -> str:
    return f"{milliseconds / 1000:g} s"


def labels(report: Report) -> str:
    return f"{report.origin.value} evidence" + (", redacted" if report.redacted else "")


def decisive(report: Report) -> list[Finding]:
    return [finding for finding in report.findings if finding.severity is not Severity.NOTE]


def _title(report: Report) -> list[str]:
    return [
        f"{plain(report.subject.project)} {plain(report.subject.version)} ({labels(report)})",
        f"Result: {report.outcome.value.upper()} (exit {report.exit_code})",
    ]


def _finding_lines(finding: Finding) -> Iterator[str]:
    reason = f" [{plain(finding.reason)}]" if finding.reason else ""
    summary = CATALOGUE[finding.code].summary
    yield f"  {finding.severity.value}: {finding.code}{reason}"
    yield f"    {summary}"
    for identifier in capped(finding.ids):
        yield f"    - {plain(identifier)}"


def render_report(report: Report) -> str:
    lines = [*_title(report), "", "Checks"]
    for result in report.axes:
        lines.append(f"  {result.axis.value:<14}{result.state.value:<13}{result.outcome.value}")
    if report.as_of is not None:
        as_of = report.as_of
        when = f", at {plain(as_of.observed_at)}" if as_of.observed_at else ""
        lines += [
            "",
            f"Registry state as of observation {as_of.observation}, "
            f"{seconds(as_of.elapsed_ms)} after the start{when}.",
        ]
    if report.findings:
        lines += ["", "Findings"]
        for finding in report.findings:
            lines += _finding_lines(finding)
    first = next(iter(decisive(report)), None)
    if first is not None:
        lines += ["", "Next check", f"  {CATALOGUE[first.code].next_check}"]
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
            f"{number}. {finding.code} ({finding.severity.value}, {finding.axis.value})",
            f"   What:       {text.summary}",
            *(f"               - {plain(item)}" for item in capped(finding.ids)),
            f"   Basis:      {text.basis}",
            f"   Evidence:   {evidence_reference(report, finding)}",
            f"   Limit:      {text.limit}",
            f"   Next check: {text.next_check}",
        ]
    if report.timeline:
        lines += ["", "Timeline"]
        for event in report.timeline[:MAX_EVENTS]:
            detail = f" ({plain(event.reason)})" if event.reason else ""
            count = f": {len(event.ids)} file(s)" if event.ids else ""
            lines.append(
                f"  {seconds(event.elapsed_ms):>10}  observation {event.observation}  "
                f"{event.kind}{count}{detail}"
            )
        if len(report.timeline) > MAX_EVENTS:
            lines.append(f"  ... and {len(report.timeline) - MAX_EVENTS} more events")
    return "\n".join([*lines, "", LISTING_LIMIT])


def render_code(name: str) -> str:
    text = CATALOGUE[name]
    return (
        f"{name}\n  What:       {text.summary}\n  Basis:      {text.basis}"
        f"\n  Limit:      {text.limit}\n  Next check: {text.next_check}"
    )


def evidence_reference(report: Report, finding: Finding) -> str:
    parts = []
    if finding.observations:
        shown = ", ".join(str(index) for index in finding.observations[:MAX_IDS])
        parts.append(f"registry observation {shown}")
    if finding.reason:
        parts.append(f"reason {plain(finding.reason)}")
    if finding.code in ("UNSEEN_AT_DEADLINE", "PENDING", "DEADLINE_UNOBSERVED"):
        parts.append(f"deadline {report.policy.deadline_s} s")
    return ", ".join(parts) or f"{finding.axis.value} evidence in this bundle"


def render_diff(diff: Diff) -> str:
    if not diff.comparable:
        return f"Not comparable: {plain(diff.reason or 'unknown')}"
    lines = []
    if diff.subject:
        lines.append(f"{plain(diff.subject.project)} {plain(diff.subject.version)}")
    if diff.outcome_before and diff.outcome_after:
        lines.append(f"Result: {diff.outcome_before.value} -> {diff.outcome_after.value}")
    for stage in diff.stages:
        lines += ["", stage.stage.capitalize()]
        if not stage.assessed:
            lines.append(f"  unassessed ({plain(stage.reason or '')})")
            continue
        if not stage.differs:
            lines.append("  no change")
        for label, ids in (
            ("added", stage.added),
            ("newly observed", stage.newly_observed),
            ("missing", stage.missing),
            ("changed", stage.changed),
        ):
            lines += [f"  {label}: {plain(item)}" for item in capped(ids)]
    return "\n".join(lines)


def render_decision(decision: CompactDecision) -> str:
    lines = [
        f"publisher: {decision.publisher}",
        f"missing:   {', '.join(plain(item) for item in capped(decision.missing)) or 'none'}",
        f"consumer:  {decision.consumer}",
    ]
    return "\n".join(lines)
