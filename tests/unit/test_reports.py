"""Rendering of untrusted text, and completeness of the finding catalogue."""

import re
from dataclasses import replace
from pathlib import Path

import pytest
from support import MAC, bundle, failed, listed, registry

import wheeltrace
from wheeltrace import evaluate, explain, render
from wheeltrace.domain.findings import CATALOGUE
from wheeltrace.domain.models import UNKNOWN_DECISION, Report, Subject
from wheeltrace.reports import Format, escape

HOSTILE = [
    "\x1b[31mred\x1b[0m",
    "\x1b]0;title\x07",
    "\x9b2J",
    "a\u202eb",
    "a\u200bb",
    "\ufeffx",
    "line\nbreak\r\x85",
    "<script>alert(1)</script>",
    "[x](javascript:alert(1))",
    "![x](https://evil.example/p.png)",
    "`code` ``` fence",
    "a | b | c",
    "::error file=x::boom",
    "::add-mask::x",
    "##[error]boom",
    "@everyone",
    "\\` escape",
]


@pytest.mark.parametrize("text", HOSTILE)
def test_escaped_text_is_inert(text: str) -> None:
    for rendered in (escape.plain(text), escape.markdown(text), escape.code(text)):
        assert rendered.isascii()
        assert rendered.isprintable()
        assert "::" not in rendered
        assert "##[" not in rendered
    assert not re.search(r"(?<!\\)[<>\[\]`|@]", escape.markdown(text))
    inner = escape.code(text)[1:-1]
    assert not set("`|<>") & set(inner)


def test_long_text_is_bounded() -> None:
    assert len(escape.plain("x" * 10_000)) == escape.MAX_TEXT + 3


@pytest.mark.parametrize("text", HOSTILE)
@pytest.mark.parametrize("style", [Format.TEXT, Format.MARKDOWN])
def test_a_hostile_label_cannot_escape_a_report(text: str, style: Format) -> None:
    # The readers refuse such labels. This covers a future mistake in one of them.
    report = replace(evaluate(bundle()), subject=Subject(text, text), missing=(text,))
    finding = replace(evaluate(bundle(registry=None)).findings[0], ids=(text,), reason=text)
    report = replace(report, findings=(finding,))
    for output in (render(report, style), explain(report, style)):
        assert output.isascii()
        assert "\x1b" not in output
        if style is Format.MARKDOWN:
            assert not re.search(r"(?<!\\)<script", output)
        assert not re.search(r"^::|^##\[", output, re.M)


def test_long_lists_are_capped_in_text_but_complete_in_json() -> None:
    names = tuple(f"demo-1.0-{n}-py3-none-any.whl" for n in range(50))
    base = evaluate(bundle(registry=registry(listed(MAC, at=300))))
    report = replace(base, findings=(replace(base.findings[0], ids=names),))
    assert "... and 30 more" in render(report)
    assert names[-1] not in render(report)
    assert names[-1] in render(report, "json")
    noisy = evaluate(bundle(registry=registry(*(failed(at=n) for n in range(60)))))
    assert "20 more events" in explain(noisy)
    assert "20 more events" in explain(noisy, "markdown")


def test_compact_decisions_render_everywhere() -> None:
    assert render(UNKNOWN_DECISION) == "publisher: unknown\nmissing:   none\nconsumer:  unknown"
    assert "| `unknown` | none | `unknown` |" in render(UNKNOWN_DECISION, "markdown")


def test_every_code_used_in_the_engine_is_explained() -> None:
    source = Path(wheeltrace.__file__).parent / "domain" / "verdicts.py"
    used = set(re.findall(r'"([A-Z][A-Z_]+[A-Z])"', source.read_text("utf-8")))
    assert used == set(CATALOGUE)


def test_advice_never_suggests_destructive_or_automatic_repair() -> None:
    for code, text in CATALOGUE.items():
        for sentence in (text.summary, text.basis, text.limit, text.next_check):
            assert sentence.endswith((".", '".')), code
            assert not re.search(r"\bdelete (the|your) lock|--upgrade|reinstall", sentence, re.I)


def test_text_says_what_a_listing_does_not_show() -> None:
    report: Report = evaluate(bundle())
    for style in (Format.TEXT, Format.MARKDOWN):
        assert "does not show that it installs or works" in render(report, style)
