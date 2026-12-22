from dataclasses import replace

from support import (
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
)

from wheeltrace import compare, evaluate, render
from wheeltrace.domain.models import Origin, Redaction, Requirements, Subject
from wheeltrace.reports import Format


def test_every_kind_of_change() -> None:
    before = bundle(build=built(MAC), registry=registry(listed(MAC, PURE)), lock=locked(MAC))
    after = bundle(
        build=built(MAC, LINUX), registry=registry(listed(record(MAC, yanked=True), SDIST))
    )
    diff = compare(before, after)
    build, seen, lock = diff.stages
    assert (build.added, build.newly_observed) == ((LINUX,), ())
    assert (seen.added, seen.newly_observed) == ((), (SDIST,))
    assert (seen.missing, seen.changed) == ((PURE,), (MAC,))
    assert (lock.assessed, lock.reason) == (False, "no_usable_evidence_after")
    assert diff.exit_code == 1


def test_no_difference_and_nothing_to_compare() -> None:
    assert compare(bundle(), bundle()).exit_code == 0
    empty = bundle(build=None, registry=registry(failed()))
    assert compare(empty, empty).exit_code == 2


def test_a_failed_lookup_is_unassessed_and_earlier_evidence_is_kept() -> None:
    after = bundle(registry=registry(listed(*TRIO), failed(at=1)))
    assert compare(bundle(), after).stages[1].assessed
    assert not compare(bundle(), bundle(registry=registry(failed()))).stages[1].assessed


def test_incomparable_scopes() -> None:
    other = replace(bundle(), subject=Subject("demo", "2.0"))
    assert compare(bundle(), other).reason == "different_release"
    synthetic = replace(bundle(), origin=Origin.SYNTHETIC)
    assert compare(bundle(), synthetic).reason == "different_origin"
    shared = replace(bundle(), redaction=Redaction((), ()))
    assert compare(shared, shared).reason == "redacted"
    assert compare(bundle(), other).exit_code == 2


def test_snapshots_without_requirements_have_no_outcome() -> None:
    snapshot = bundle(requirements=Requirements())
    diff = compare(snapshot, snapshot)
    assert (diff.outcome_before, diff.outcome_after) == (None, None)


def test_rendering_is_deterministic_in_every_format() -> None:
    changed = compare(bundle(), bundle(registry=registry(listed(MAC, PURE)), lock=locked(MAC)))
    refused = compare(bundle(), replace(bundle(), subject=Subject("demo", "2.0")))
    for item in (changed, refused, evaluate(bundle(registry=registry(listed(at=300))))):
        for style in Format:
            text = render(item, style)
            assert text == render(item, style)
            assert not text.endswith("\n")
    assert "newly observed: `demo-1.0-py3-none-any.whl`" in render(changed, "markdown")
    assert "Not comparable: different_release" in render(refused)
