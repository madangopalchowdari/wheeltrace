"""Invariants, checked against an oracle written from the contract's table."""

import json
import string
from dataclasses import replace

from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import bundles
from support import built, bundle, failed, listed, locked, record, registry

from wheeltrace import evaluate, load_bundle, render
from wheeltrace.domain.models import (
    EvidenceBundle,
    Mode,
    Policy,
    Requirements,
    Target,
    YankPolicy,
)
from wheeltrace.formats.bundles import dump_bundle
from wheeltrace.formats.targets import cpython_profile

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


@given(bundles())
def test_a_need_that_was_not_seen_listed_never_passes(original: EvidenceBundle) -> None:
    report = evaluate(original)
    if report.as_of is None:
        assert report.exit_code == 2
        return
    assert original.registry is not None
    seen = {r.filename for r in original.registry.observations[report.as_of.observation].files}
    if not set(original.requirements.files) <= seen:
        assert report.exit_code != 0


@given(bundles())
def test_a_trailing_failure_never_improves_a_verdict(original: EvidenceBundle) -> None:
    assert original.registry is not None
    observations = (*original.registry.observations, failed(at=400))
    worse = evaluate(
        replace(original, registry=replace(original.registry, observations=observations))
    )
    if evaluate(original).exit_code != 0:
        assert worse.exit_code != 0


# --- A pass in target mode, checked against an independent and deliberately naive oracle ---

_WHEELS = {
    "demo-1.0-py3-none-any.whl": {"3.12", "3.13", "3.14"},
    "demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl": {"3.13"},
    "demo-1.0-cp312-abi3-manylinux_2_17_x86_64.whl": {"3.12", "3.13", "3.14"},
    "demo-1.0-cp313-cp313-win_amd64.whl": set[str](),
}
# Requires-Python value -> the Linux targets it certainly admits.
_RANGES = {
    None: {"3.12", "3.13", "3.14"},
    "<3.13": {"3.12"},
    ">=3.13": {"3.13", "3.14"},
    ">=3.13.2": {"3.14"},
}


@settings(max_examples=1000)
@given(st.data())
def test_a_target_passes_only_if_a_wheel_serves_it(data: st.DataObject) -> None:
    pythons = data.draw(
        st.lists(st.sampled_from(["3.12", "3.13", "3.14"]), min_size=1, unique=True)
    )
    names = st.lists(st.sampled_from(sorted(_WHEELS)), unique=True)
    seen = {
        name: record(
            name,
            requires_python=data.draw(st.sampled_from(list(_RANGES))),
            yanked=data.draw(st.booleans()),
        )
        for name in data.draw(names)
    }
    publisher, allow = data.draw(st.booleans()), data.draw(st.booleans())
    some = st.lists(st.sampled_from(sorted(seen)), unique=True) if seen else st.just([])
    lock = data.draw(st.none() | some)
    report = evaluate(
        bundle(
            requirements=Requirements(
                targets=tuple(
                    Target(p, p, cpython_profile(p, "manylinux_2_28_x86_64", False))
                    for p in pythons
                )
            ),
            policy=Policy(
                mode=Mode.PUBLISHER if publisher else Mode.CONSUMER,
                yanked=YankPolicy.ALLOW if allow else YankPolicy.FAIL,
            ),
            build=built(*data.draw(names)) if publisher else None,
            registry=registry(listed(*seen.values(), at=data.draw(st.sampled_from([0, 300])))),
            lock=None if lock is None else locked(*lock),
        )
    )
    serving = {
        python: {
            name
            for name, item in seen.items()
            if python in _WHEELS[name] & _RANGES[item.requires_python]
            and (allow or not item.yanked)
        }
        for python in pythons
    }
    if report.exit_code == 0:
        assert all(serving.values())
        assert lock is None or all(names & set(lock) for names in serving.values())
    if not publisher and all(serving.values()) and (lock is None or set(lock) == set(seen)):
        assert report.exit_code == 0  # and no false alarm
