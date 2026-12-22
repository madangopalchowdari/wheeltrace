"""render(): turn a report, diff or compact decision into text, JSON or Markdown."""

from __future__ import annotations

from enum import StrEnum
from types import ModuleType

from wheeltrace.domain.models import CompactDecision, Diff, Report
from wheeltrace.reports import json, markdown, text


class Format(StrEnum):
    TEXT = "text"
    JSON = "json"
    MARKDOWN = "markdown"


_RENDERERS: dict[Format, ModuleType] = {
    Format.TEXT: text,
    Format.JSON: json,
    Format.MARKDOWN: markdown,
}


def render(report: Report | Diff | CompactDecision, format: Format | str = Format.TEXT) -> str:
    """Return the rendering without a trailing newline. Deterministic for equal input."""
    renderer = _RENDERERS[Format(format)]
    if isinstance(report, Report):
        return str(renderer.render_report(report))
    if isinstance(report, Diff):
        return str(renderer.render_diff(report))
    return str(renderer.render_decision(report))


def explain(report: Report, format: Format | str = Format.TEXT) -> str:
    """Return the next safe manual check, with its basis, evidence and limits."""
    return str(_RENDERERS[Format(format)].render_explanation(report))


def explain_code(code: str, format: Format | str = Format.TEXT) -> str:
    """Describe one finding code from the catalogue. Raises KeyError for an unknown code."""
    return str(_RENDERERS[Format(format)].render_code(code))
