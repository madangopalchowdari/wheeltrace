"""Invariants, checked against an oracle written from the contract's table."""

import json
import string
from dataclasses import replace

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st
from strategies import bundles
from support import (
    failed,
)

from wheeltrace import evaluate, load_bundle, render
from wheeltrace.domain.models import (
    EvidenceBundle,
    Mode,
)
from wheeltrace.formats.bundles import dump_bundle

IDS = st.text(string.ascii_uppercase + string.digits + "_", min_size=1, max_size=5).filter(
    lambda value: value[0] in string.ascii_uppercase
)
LISTS = st.lists(IDS, unique=True, max_size=6)


@st.composite
def compact_inputs(draw: st.DrawFn) -> dict[str, object]:
    pool = draw(st.lists(IDS, unique=True, min_size=1, max_size=7))
    some = st.lists(st.sampled_from(pool), unique=True)
    document: dict[str, object] = {
        "v": 1,
        "origin": "synthetic",
        "expected": draw(st.lists(st.sampled_from(pool), unique=True, min_size=1)),
        "built": draw(some | st.just(pool)),
        "registry": draw(some | st.just(pool)),
        "elapsed_s": draw(st.integers(298, 302)),
        "deadline_s": 300,
    }
    if draw(st.booleans()):
        document |= {"lock": draw(some | st.just(pool)), "lock_policy": "all"}
    return document


def oracle(d: dict[str, object]) -> tuple[str, list[str], str, int]:
    """A direct transcription of section 5's ordered table."""
    expected, build, seen = (set(d[k]) for k in ("expected", "built", "registry"))  # type: ignore[call-overload]
    lock = set(d["lock"]) if "lock" in d else None  # type: ignore[call-overload]
    if (expected & seen) - build or (lock or set()) - seen:
        return "unknown", [], "unknown", 2
    if expected - build:
        return "build_gap", sorted(expected - build), "deferred", 1
    if expected - seen:
        before = d["elapsed_s"] < d["deadline_s"]  # type: ignore[operator]
        state, code = ("pending", 2) if before else ("unseen", 1)
        return state, sorted(expected - seen), "deferred", code
    if lock is None:
        return "listed", [], "unassessed", 0
    return ("listed", [], "lock_gap", 1) if expected - lock else ("listed", [], "covered", 0)


def decide(document: dict[str, object]) -> tuple[str, list[str], str, int]:
    decision = evaluate(load_bundle(json.dumps(document).encode())).compact
    assert decision is not None
    return decision.publisher, list(decision.missing), decision.consumer, decision.exit_code


@given(compact_inputs())
def test_the_engine_agrees_with_the_contract_table(document: dict[str, object]) -> None:
    assert decide(document) == oracle(document)


@given(compact_inputs(), st.randoms(use_true_random=False))
def test_order_never_matters(document: dict[str, object], random: object) -> None:
    shuffled = dict(document)
    for key in ("expected", "built", "registry", "lock"):
        if key in shuffled:
            values = list(shuffled[key])  # type: ignore[call-overload]
            random.shuffle(values)  # type: ignore[attr-defined]
            shuffled[key] = values
    assert decide(shuffled) == decide(document)


@given(compact_inputs(), LISTS)
def test_unrelated_registry_entries_never_matter(
    document: dict[str, object], more: list[str]
) -> None:
    used = {i for k in ("expected", "built", "registry", "lock") for i in document.get(k, [])}  # type: ignore[attr-defined]
    extra = [identifier for identifier in more if identifier not in used]
    grown = document | {"registry": [*document["registry"], *extra]}  # type: ignore[misc]
    assert decide(grown) == decide(document)


@given(compact_inputs())
def test_renaming_ids_only_renames_the_answer(document: dict[str, object]) -> None:
    used = sorted(
        {i for k in ("expected", "built", "registry", "lock") for i in document.get(k, [])}
    )  # type: ignore[attr-defined]
    names = {old: f"R{index:03d}" for index, old in enumerate(used)}
    renamed = {
        key: [names[i] for i in value] if isinstance(value, list) else value
        for key, value in document.items()
    }
    publisher, missing, consumer, code = decide(document)
    assert decide(renamed) == (publisher, [names[i] for i in missing], consumer, code)


# --- Full bundles --------------------------------------------------------------------------


@given(bundles())
def test_saving_and_replaying_gives_the_same_report(original: EvidenceBundle) -> None:
    text = dump_bundle(original)
    loaded = load_bundle(text.encode())
    assert render(evaluate(loaded), "json") == render(evaluate(original), "json")
    assert dump_bundle(loaded) == text


@given(bundles())
def test_removing_required_evidence_never_gives_a_pass(original: EvidenceBundle) -> None:
    assert evaluate(replace(original, registry=None)).exit_code == 2
    if original.policy.mode is Mode.PUBLISHER:
        assert evaluate(replace(original, build=None)).exit_code == 2


@given(bundles())
def test_exit_code_follows_from_the_findings(original: EvidenceBundle) -> None:
    report = evaluate(original)
    severities = {finding.severity.value for finding in report.findings}
    if report.exit_code == 0:
        assert severities <= {"note"}
    if report.exit_code == 1:
        assert "gap" in severities
        assert "inconclusive" not in severities
    if report.exit_code == 2:
        assert "inconclusive" in severities


@settings(suppress_health_check=[HealthCheck.filter_too_much])
@given(bundles())
def test_a_pass_means_every_need_was_seen_listed(original: EvidenceBundle) -> None:
    report = evaluate(original)
    assume(report.exit_code == 0)
    assert report.as_of is not None
    assert original.registry is not None
    seen = {r.filename for r in original.registry.observations[report.as_of.observation].files}
    assert set(original.requirements.files) <= seen


@given(bundles())
def test_a_trailing_failure_never_improves_a_verdict(original: EvidenceBundle) -> None:
    assert original.registry is not None
    observations = (*original.registry.observations, failed(at=400))
    worse = evaluate(
        replace(original, registry=replace(original.registry, observations=observations))
    )
    if evaluate(original).exit_code != 0:
        assert worse.exit_code != 0
