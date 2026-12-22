"""Produce a shareable bundle, or refuse if it would tell a different story."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from wheeltrace.application.replay import load_bundle
from wheeltrace.domain.models import EvidenceBundle, Report
from wheeltrace.domain.verdicts import evaluate
from wheeltrace.formats.bundles import dump_bundle
from wheeltrace.formats.redaction import (
    UNPROJECTED_FINDINGS,
    WITHHELD_FIELDS,
    Tokens,
    redact,
    tokenize,
)


class ExportRefused(ValueError):
    """args[0] is a stable reason code."""


@dataclass(frozen=True, slots=True)
class Export:
    text: str
    report: Report
    preview: tuple[str, ...]


def export_redacted(bundle: EvidenceBundle) -> Export:
    """Redact, serialize, read back and compare every decision with the original."""
    if bundle.redaction is not None:
        raise ExportRefused("already_redacted")
    tokens = tokenize(bundle)
    text = dump_bundle(redact(bundle, tokens))
    if leaked(text, tokens):
        raise ExportRefused("identifier_remains")
    report = evaluate(load_bundle(text.encode("utf-8")))
    if _story(report, lambda value: value) != _story(evaluate(bundle), tokens.identifier):
        raise ExportRefused("verdict_would_change")
    return Export(text, report, _preview(bundle, tokens))


def leaked(text: str, tokens: Tokens) -> bool:
    """A second line of defense. Reading the text back already allows only opaque tokens."""
    return any(f'"{name}"' in text for group in (tokens.files, tokens.digests) for name in group)


def _story(report: Report, name: object) -> object:
    """Everything a reader could conclude, with identifiers passed through name."""

    def names(ids: Iterable[str]) -> frozenset[str]:
        return frozenset(name(item) for item in ids)  # type: ignore[operator]

    compact = report.compact
    return (
        report.outcome,
        report.exit_code,
        report.axes,
        names(report.missing),
        report.as_of and (report.as_of.observation, report.as_of.elapsed_ms),
        frozenset(
            (item.code, item.axis, item.severity, names(item.ids), item.observations, item.reason)
            for item in report.findings
            if item.code not in UNPROJECTED_FINDINGS
        ),
        tuple(
            (event.observation, event.elapsed_ms, event.kind, names(event.ids), event.reason)
            for event in report.timeline
        ),
        compact
        and (compact.publisher, names(compact.missing), compact.consumer, compact.exit_code),
    )


def _preview(bundle: EvidenceBundle, tokens: Tokens) -> tuple[str, ...]:
    observations = len(bundle.registry.observations) if bundle.registry else 0
    pythons = sorted({target.python for target in bundle.requirements.targets})
    return (
        "Withheld: " + ", ".join(WITHHELD_FIELDS),
        f"Replaced by tokens: {len(tokens.files)} filenames, {len(tokens.digests)} digests, "
        f"{len(tokens.sizes)} sizes, {len(tokens.tags)} tags, {len(tokens.targets)} target ids",
        f"Still visible: file counts per stage, {observations} observation(s) with relative "
        "times, yanked flags, policy, reason codes, lock format and filters"
        + (f", target Python versions {', '.join(pythons)}" if pythons else ""),
        "Still visible: which tokens are equal, and their relative alphabetical and size order",
        "The verdict of the shared bundle matches the original.",
    )
