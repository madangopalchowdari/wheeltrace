"""Redaction: every decision survives, every identifier goes."""

import json
from dataclasses import replace

import pytest
from hypothesis import given
from strategies import bundles
from support import (
    DEMO,
    LINUX,
    MAC,
    PURE,
    SDIST,
    TRIO,
    built,
    bundle,
    codes,
    failed,
    listed,
    locked,
    record,
    registry,
    states,
)

from wheeltrace import evaluate, load_bundle
from wheeltrace.application import export as export_module
from wheeltrace.application.export import ExportRefused, export_redacted
from wheeltrace.domain.models import EvidenceBundle, Mode, Policy, Requirements, Target
from wheeltrace.formats.strict import EvidenceError
from wheeltrace.formats.targets import cpython_profile

LINUX_313 = Target(
    "fake-corp-linux", "3.13", cpython_profile("3.13", "manylinux_2_28_x86_64", False)
)
WINDOWS_314 = Target("fake-corp-win", "3.14.1", cpython_profile("3.14", "win_amd64", False))


def rich() -> EvidenceBundle:
    digest = "c0ffee" + "0" * 58
    return bundle(
        requirements=Requirements(TRIO, (LINUX_313, WINDOWS_314)),
        policy=Policy(verify_content=True),
        build=replace(
            built(record(MAC, sha256=digest, size=987654), LINUX, SDIST),
            collected_at="2026-01-31T09:30:00Z",
            skipped=3,
        ),
        registry=replace(
            registry(
                failed(at=0),
                listed(
                    record(MAC, sha256=digest, size=987654, requires_python=">=3.9,<4"),
                    record(PURE, requires_python=">=3.13.2", uploaded_at="2026-01-31T09:30:00Z"),
                    at=300,
                    serial=31337,
                ),
            ),
            started_at="2026-01-31T09:30:00Z",
        ),
        lock=replace(locked(MAC, excluded=[LINUX]), requires_python=">=3.13"),
    )


def test_nothing_identifying_remains() -> None:
    text = export_redacted(rich()).text
    secrets = (
        "demo 1.0 whl tar.gz c0ffee 987654 31337 2026-01 fake-corp manylinux cp313 win_amd64 >="
    )
    for secret in secrets.split():
        assert secret not in text.replace("0.1.0", ""), secret


def test_the_shared_verdict_matches_and_equalities_survive() -> None:
    original = evaluate(rich())
    export = export_redacted(rich())
    shared = load_bundle(export.text.encode())
    report = evaluate(shared)
    assert states(report) == states(original)
    assert report.exit_code == original.exit_code
    assert codes(report) == codes(original)
    assert shared.build is not None
    assert shared.registry is not None
    by_name = {item.filename: item for item in shared.registry.observations[1].files}
    same = next(item for item in shared.build.files if item.sha256)
    assert by_name[same.filename].sha256 == same.sha256
    assert by_name[same.filename].size == same.size


@given(bundles())
def test_any_bundle_exports_with_an_equal_verdict(original: EvidenceBundle) -> None:
    report = evaluate(load_bundle(export_redacted(original).text.encode()))
    assert report.exit_code == evaluate(original).exit_code
    assert states(report) == states(evaluate(original))


@pytest.mark.parametrize(
    ("requires_python", "expected"),
    [(None, "compatible"), (">=3.14", "uncovered"), (">=3.13.2", "unknown"), ("junk!", "unknown")],
)
def test_python_ranges_are_replaced_by_equivalents(
    requires_python: str | None, expected: str
) -> None:
    original = bundle(
        requirements=Requirements(targets=(LINUX_313,)),
        build=None,
        policy=Policy(mode=Mode.CONSUMER),
        registry=registry(listed(record(PURE, requires_python=requires_python))),
    )
    assert states(evaluate(original))["compatibility"] == expected
    export = export_redacted(original)
    assert states(export.report)["compatibility"] == expected
    assert requires_python is None or requires_python not in export.text


def test_an_unmatched_target_does_not_become_an_unknown_profile() -> None:
    original = bundle(
        requirements=Requirements(targets=(WINDOWS_314,)),
        build=None,
        policy=Policy(mode=Mode.CONSUMER),
        registry=registry(listed(LINUX)),
    )
    assert states(export_redacted(original).report)["compatibility"] == "uncovered"


def test_a_redacted_bundle_is_not_redacted_again() -> None:
    shared = load_bundle(export_redacted(rich()).text.encode())
    with pytest.raises(ExportRefused, match="already_redacted"):
        export_redacted(shared)


def test_export_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    real = export_module.redact

    def forgets_a_file(source: EvidenceBundle, tokens: object) -> EvidenceBundle:
        return replace(real(source, tokens), lock=None)  # type: ignore[arg-type]

    monkeypatch.setattr(export_module, "redact", forgets_a_file)
    with pytest.raises(ExportRefused, match="verdict_would_change"):
        export_redacted(bundle(lock=locked(MAC)))
    monkeypatch.setattr(export_module, "redact", lambda source, _: source)
    with pytest.raises(ExportRefused, match="identifier_remains"):
        export_redacted(bundle())


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("project",), "demo"),
        (("requirements", "files"), [MAC]),
        (("build", "collected_at"), "2026-01-31T09:30:00Z"),
        (("build", "files", 0, "sha256"), "a" * 64),
        (("build", "files", 0, "requires_python"), ">=3.9"),
        (("build", "files", 0, "tags"), ["cp313-cp313-win_amd64"]),
    ],
)
def test_a_document_cannot_claim_redaction_while_carrying_names(
    path: tuple[str | int, ...], value: object
) -> None:
    document = json.loads(export_redacted(rich()).text)
    node = document
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    with pytest.raises(EvidenceError):
        load_bundle(json.dumps(document).encode())


def test_the_preview_counts_without_naming() -> None:
    preview = "\n".join(export_redacted(rich()).preview)
    assert "Withheld: project, version, filenames" in preview
    assert "3.13, 3.14.1" in preview
    assert DEMO.project not in preview
