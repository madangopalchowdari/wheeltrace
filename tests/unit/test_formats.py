"""Validation of untrusted documents and names."""

import json
from dataclasses import replace
from typing import Any

import pytest
from support import (
    DEMO,
    LINUX,
    MAC,
    PURE,
    SDIST,
    TRIO,
    built,
    bundle,
    failed,
    listed,
    locked,
    record,
    registry,
    unobserved,
)

from wheeltrace.application.check import assemble
from wheeltrace.application.replay import load_bundle, load_comparable
from wheeltrace.domain.models import FileKind, Mode, Origin, Requirements, Target
from wheeltrace.formats.bundles import PartialEvidence, dump_bundle, dump_partial, parse_document
from wheeltrace.formats.manifests import parse_manifest
from wheeltrace.formats.names import (
    NameProblem,
    classify,
    parse_subject,
    safe_specifier,
    same_file_ignoring_spelling,
    url_filename,
)
from wheeltrace.formats.strict import EvidenceError, decode_json


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"\xff\xfe", "not_utf8"),
        (b'{"a":1,"a":1}', "duplicate_key"),
        (b'{"a":{"b":1,"b":2}}', "duplicate_key"),
        (b"[NaN]", "nonfinite_number"),
        (b"[-Infinity]", "nonfinite_number"),
        (b"{", "not_json"),
        (b"", "not_json"),
        (b"[" * 200_000, "too_deep"),
        (b"9" * 5000, "not_json"),
        (b"\xef\xbb\xbf{}", "not_json"),
    ],
)
def test_strict_json(data: bytes, code: str) -> None:
    with pytest.raises(EvidenceError) as caught:
        decode_json(data)
    assert caught.value.code == code


def test_documents_have_a_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("wheeltrace.formats.strict.MAX_DOCUMENT_BYTES", 10)
    with pytest.raises(EvidenceError, match="too_large"):
        decode_json(b" " * 11)


def document(**changes: Any) -> dict[str, Any]:
    full = bundle(
        build=built(record(MAC, sha256="a" * 64, size=5), LINUX, SDIST),
        registry=registry(unobserved(), failed(at=1), listed(*TRIO, at=2, age=1, serial=7)),
        lock=locked(MAC, filters=["environments"], excluded=[LINUX]),
        requirements=Requirements(TRIO, (Target("t1", "3.13", ("cp313-cp313-win_amd64",)),)),
    )
    result: dict[str, Any] = json.loads(dump_bundle(full))
    return result | changes


def test_the_reference_document_is_valid() -> None:
    assert load_bundle(json.dumps(document()).encode()).subject == DEMO


def mutate(path: str, value: Any) -> dict[str, Any]:
    root = document()
    node: Any = root
    *parents, last = path.split(".")
    for part in parents:
        node = node[int(part) if part.isdigit() else part]
    if value is KeyError:
        del node[last]
    else:
        node[int(last) if last.isdigit() else last] = value
    return root


@pytest.mark.parametrize(
    ("path", "value", "code"),
    [
        ("schema", "wheeltrace.other", "unsupported_schema"),
        ("schema", 1, "unsupported_schema"),
        ("schema_version", 2, "unsupported_schema_version"),
        ("schema_version", True, "not_an_integer"),
        ("future", 1, "unknown_field"),
        ("policy.future", 1, "unknown_field"),
        ("policy.mode", "auto", "unsupported_value"),
        ("policy.deadline_s", 1.5, "not_an_integer"),
        ("policy.deadline_s", -1, "out_of_range"),
        ("policy.verify_content", 1, "not_a_boolean"),
        ("policy", KeyError, "missing_field"),
        ("policy", [], "not_an_object"),
        ("origin", "live", "unsupported_value"),
        ("project", "../demo", "invalid_text"),
        ("version", "not a version", "invalid_text"),
        ("version", "abc", "bad_version"),
        ("requirements.files", [], None),
        ("requirements.files", [MAC, MAC], "duplicate_item"),
        ("requirements.files", ["other-1.0-py3-none-any.whl"], "identity_conflict"),
        ("requirements.files", ["demo-1.0.exe"], "not_a_distribution"),
        ("requirements.targets.0.python", "2.7", "invalid_text"),
        ("requirements.targets.0.tags", ["a b-c-d"], "invalid_text"),
        ("build.files.0.filename", "../x.whl", "invalid_text"),
        ("build.files.0.filename", "demo-2.0-py3-none-any.whl", "identity_conflict"),
        ("build.files.0.filename", LINUX, "duplicate_file"),
        ("build.files.0.sha256", "A" * 64, "invalid_text"),
        ("build.files.0.kind", "wheel", "unknown_field"),
        ("build.files.0.size", -1, "out_of_range"),
        ("build.status", "partial", "inconsistent_status"),
        ("build.reason", "timeout", "inconsistent_status"),
        ("registry.observations", [], "empty_list"),
        ("registry.observations.0.offset_ms", 9000, "out_of_order"),
        ("registry.observations.0.reason", "timeout", "inconsistent_status"),
        ("registry.observations.1.reason", KeyError, "inconsistent_status"),
        ("registry.observations.1.files", [], "unknown_field"),
        ("registry.observations.2.files", {}, "not_an_array"),
        ("registry.observations.2.freshness.status", "fresh", "unsupported_value"),
        ("registry.observations.0.observed_at", "2026-02-30T00:00:00Z", "invalid_time"),
        ("registry.observations.0.observed_at", "2026-01-01 00:00", "invalid_text"),
        ("lock.status", "failed", "inconsistent_status"),
        ("lock.filters", ["Bad Code"], "invalid_text"),
    ],
)
def test_invalid_documents_are_refused(path: str, value: Any, code: str | None) -> None:
    changed = mutate(path, value)
    if code is None:
        load_bundle(json.dumps(changed).encode())
        return
    with pytest.raises(EvidenceError) as caught:
        load_bundle(json.dumps(changed).encode())
    assert caught.value.code == code


def test_a_bundle_must_require_something() -> None:
    changed = mutate("requirements", {"files": [], "targets": []})
    with pytest.raises(EvidenceError, match="empty_list"):
        load_bundle(json.dumps(changed).encode())


def test_duplicate_targets_are_refused() -> None:
    target = {"id": "t", "python": "3.13", "tags": []}
    changed = mutate("requirements", {"files": [], "targets": [target, target]})
    with pytest.raises(EvidenceError, match="duplicate_item"):
        load_bundle(json.dumps(changed).encode())


def test_unknown_field_names_are_echoed_only_when_harmless() -> None:
    with pytest.raises(EvidenceError, match=r"\$\.surprise"):
        parse_document(document(surprise=1))
    with pytest.raises(EvidenceError) as caught:
        parse_document(document(**{"\x1b[31m /home/fake-user": 1}))
    assert "fake-user" not in str(caught.value)


def test_too_many_files_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    changed = mutate("registry.observations.2.files", [{"filename": MAC}] * 100_001)
    with pytest.raises(EvidenceError, match="too_many_items"):
        parse_document(changed)


def test_partial_documents_round_trip_and_cannot_be_replayed() -> None:
    text = dump_partial(PartialEvidence("wheeltrace.inventory", DEMO, build=built(MAC)))
    parsed = parse_document(json.loads(text))
    assert isinstance(parsed, PartialEvidence)
    assert dump_partial(parsed) == text
    with pytest.raises(EvidenceError, match="not_a_bundle"):
        load_bundle(text.encode())
    assert load_comparable(text.encode()).requirements == Requirements()


def test_a_synthetic_stage_stays_synthetic() -> None:
    manifest = parse_manifest(
        b'schema=1\nproject="demo"\nversion="1.0"\nexpected=["%s"]' % MAC.encode(), bytes
    )
    build = PartialEvidence("wheeltrace.inventory", DEMO, build=built(MAC))
    synthetic = parse_document(json.loads(dump_partial(replace(build, origin=Origin.SYNTHETIC))))
    assert isinstance(synthetic, PartialEvidence)
    snapshot = PartialEvidence("wheeltrace.registry", DEMO, registry=registry(listed(MAC)))
    assert assemble(manifest, Mode.PUBLISHER, build, snapshot).origin is Origin.RECORDED
    assert assemble(manifest, Mode.PUBLISHER, synthetic, snapshot).origin is Origin.SYNTHETIC


# --- Names ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"https://files.pythonhosted.org/packages/aa/{MAC}", MAC),
        (f"https://files.pythonhosted.org/packages/aa/{MAC}#sha256=00", MAC),
        ("https://x/demo-1.0%2Blocal-py3-none-any.whl", "demo-1.0+local-py3-none-any.whl"),
    ],
)
def test_url_filename(url: str, expected: str) -> None:
    assert url_filename(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://x/a%2Fdemo-1.0-py3-none-any.whl",
        "https://x/a%5Cdemo-1.0-py3-none-any.whl",
        "https://x/demo%252B1.0.whl",
        "https://x/%2e%2e",
        "https://x/dir/",
        "https://x/demo%00.whl",
        "https://x/demo%0a.whl",
        "https://[bad/demo.whl",
        "",
    ],
)
def test_ambiguous_urls_are_refused(url: str) -> None:
    with pytest.raises(NameProblem, match="bad_file_url"):
        url_filename(url)


def test_subjects_are_normalized() -> None:
    assert parse_subject("Demo_Pkg.X", "1.0.0") == parse_subject("demo-pkg-x", "1.0.0")
    for project, version, reason in (
        ("a/b", "1", "bad_project"),
        ("demo", "1/2", "bad_version"),
        ("demo", "one", "bad_version"),
        ("", "1", "bad_project"),
    ):
        with pytest.raises(NameProblem, match=reason):
            parse_subject(project, version)


def test_classify() -> None:
    assert classify(PURE, DEMO).kind is FileKind.WHEEL
    assert classify("demo-1.0.0-py3-none-any.whl", DEMO).kind is FileKind.WHEEL  # same version
    assert classify("demo-1.0-1build-py3-none-any.whl", DEMO).tags == ("py3-none-any",)
    assert classify("demo-1.0.win32-py2.7.exe", DEMO).kind is FileKind.OTHER
    assert classify("demo-broken.whl", DEMO).kind is FileKind.OTHER
    assert classify("other-1.0.tar.gz", DEMO).kind is FileKind.OTHER
    with pytest.raises(NameProblem, match="identity_conflict"):
        classify("other-1.0-py3-none-any.whl", DEMO)
    with pytest.raises(NameProblem, match="unsafe_filename"):
        classify("a b.whl", DEMO)


@pytest.mark.parametrize(
    ("left", "right", "same"),
    [
        ("Demo_Pkg-1.0-py3-none-any.whl", "demo_pkg-1.0-py3-none-any.whl", True),
        ("demo-1.0-py3-none-any.whl", "demo-1.0-py2-none-any.whl", False),
        ("demo-1.0-1-py3-none-any.whl", "demo-1.0-2-py3-none-any.whl", False),
        ("Demo-1.0.tar.gz", "demo-1.0.tar.gz", True),
        ("demo-1.0.tar.gz", "demo-1.0.zip", False),
        ("demo-1.0.tar.gz", "demo-1.0-py3-none-any.whl", False),
        ("junk.whl", "demo-1.0-py3-none-any.whl", False),
        ("junk", "junk", True),
    ],
)
def test_spelling_variants(left: str, right: str, same: bool) -> None:
    assert same_file_ignoring_spelling(left, right) is same


def test_safe_specifier() -> None:
    assert safe_specifier(">=3.9, <4") == ">=3.9, <4"
    assert safe_specifier("") is None
    assert safe_specifier(None) is None
    assert safe_specifier("<script>'\n") == "unparsed"
