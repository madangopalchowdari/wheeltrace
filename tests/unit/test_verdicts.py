"""Decision rules, one behavior per test."""

import pytest
from support import (
    LINUX,
    MAC,
    PURE,
    SDIST,
    TRIO,
    WINDOWS,
    built,
    bundle,
    codes,
    failed,
    finding,
    listed,
    locked,
    record,
    registry,
    states,
    unobserved,
)

from wheeltrace.domain.models import (
    Axis,
    FreshnessStatus,
    LockEvidence,
    LockPolicy,
    Mode,
    Policy,
    Requirements,
    StageStatus,
    State,
    Target,
    YankPolicy,
)
from wheeltrace.domain.verdicts import evaluate
from wheeltrace.formats.targets import cpython_profile

CONSUMER = Policy(mode=Mode.CONSUMER)
LINUX_313 = Target("linux", "3.13", cpython_profile("3.13", "manylinux_2_28_x86_64", False))
WINDOWS_313 = Target("windows", "3.13", cpython_profile("3.13", "win_amd64", False))


def test_a_complete_release_passes_and_unrequested_checks_stay_neutral() -> None:
    report = evaluate(bundle())
    assert (report.outcome, report.exit_code, report.missing) == ("pass", 0, ())
    assert states(report) == {
        "publisher": "listed",
        "availability": "listed",
        "content": "unassessed",
        "compatibility": "unassessed",
        "consumer": "unassessed",
    }


# --- Deadline ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("elapsed", "state", "exit_code"), [(299, "pending", 2), (300, "unseen", 1), (301, "unseen", 1)]
)
def test_deadline_boundary(elapsed: int, state: str, exit_code: int) -> None:
    report = evaluate(bundle(registry=registry(listed(MAC, at=elapsed))))
    assert (report.state(Axis.PUBLISHER), report.exit_code) == (state, exit_code)
    assert report.missing == (LINUX, SDIST)


def test_time_before_the_snapshot_counts_toward_the_deadline() -> None:
    report = evaluate(bundle(registry=registry(listed(MAC, at=10), base_s=290)))
    assert report.state(Axis.PUBLISHER) is State.UNSEEN


def test_a_cached_copy_from_before_the_deadline_cannot_prove_absence_at_the_deadline() -> None:
    report = evaluate(bundle(registry=registry(listed(MAC, at=300, age=1))))
    assert report.state(Axis.PUBLISHER) is State.UNKNOWN
    assert codes(report) == ["DEADLINE_UNOBSERVED"]
    assert report.exit_code == 2


def test_failed_final_lookup_leaves_the_deadline_unobserved() -> None:
    report = evaluate(bundle(registry=registry(listed(MAC, at=285), failed(at=300))))
    assert codes(report, "inconclusive") == ["DEADLINE_UNOBSERVED"]
    assert finding(report, "OBSERVATION_FAILED").observations == (1,)


def test_a_failure_after_full_listing_does_not_erase_it() -> None:
    report = evaluate(bundle(registry=registry(listed(*TRIO, at=10), failed(at=20))))
    assert report.exit_code == 0
    assert report.as_of is not None
    assert report.as_of.observation == 0
    assert "OBSERVATION_FAILED" in codes(report, "note")


def test_listing_after_the_deadline_passes_but_is_noted() -> None:
    report = evaluate(bundle(registry=registry(listed(MAC, at=300), listed(*TRIO, at=400))))
    assert report.exit_code == 0
    assert finding(report, "FIRST_SEEN_AFTER_DEADLINE").ids == (LINUX, SDIST)


# --- Missing or doubtful evidence never passes and never proves absence --------------------


def test_no_registry_snapshot() -> None:
    report = evaluate(bundle(registry=None))
    assert codes(report) == ["REGISTRY_MISSING"]
    assert (report.exit_code, report.as_of, report.missing) == (2, None, ())


@pytest.mark.parametrize("reason", ["timeout", "throttled", "malformed_response"])
def test_only_failed_lookups_are_unknown_even_after_the_deadline(reason: str) -> None:
    report = evaluate(bundle(registry=registry(failed(reason, at=0), failed(reason, at=300))))
    assert codes(report, "inconclusive") == ["REGISTRY_UNUSABLE"]
    assert (report.exit_code, report.missing) == (2, ())


@pytest.mark.parametrize("doubt", [FreshnessStatus.STALE, FreshnessStatus.AMBIGUOUS])
def test_doubtful_freshness_supports_no_conclusion(doubt: FreshnessStatus) -> None:
    report = evaluate(bundle(registry=registry(listed(MAC, at=300, status=doubt))))
    assert report.exit_code == 2
    assert "OBSERVATION_DISCOUNTED" in codes(report)


def test_an_observed_empty_list_is_evidence_of_absence() -> None:
    report = evaluate(bundle(registry=registry(listed(at=300))))
    assert states(report)["availability"] == "absent"
    assert "RELEASE_UNOBSERVED" not in codes(report)


def test_not_found_is_distinct_from_an_empty_release() -> None:
    report = evaluate(bundle(registry=registry(unobserved(at=300))))
    assert states(report)["availability"] == "unobserved"
    assert states(report)["publisher"] == "unseen"
    assert "RELEASE_UNOBSERVED" in codes(report, "note")


# --- Build ---------------------------------------------------------------------------------


def test_build_gap_is_the_only_decisive_finding_when_it_explains_the_absence() -> None:
    report = evaluate(bundle(build=built(MAC), registry=registry(listed(MAC, at=300))))
    assert codes(report, "gap") == ["BUILD_GAP"]
    assert report.missing == (LINUX, SDIST)
    assert report.exit_code == 1


@pytest.mark.parametrize("at", [10, 300])
def test_a_file_that_was_never_built_is_not_pending(at: int) -> None:
    # Found by a property test: availability stayed pending with no finding to explain it.
    report = evaluate(bundle(build=built(MAC), registry=registry(listed(MAC, at=at))))
    assert states(report)["availability"] == "deferred"
    assert report.exit_code == 1


def test_build_gap_does_not_hide_a_built_file_that_is_also_unlisted() -> None:
    report = evaluate(bundle(build=built(MAC, LINUX), registry=registry(listed(MAC, at=300))))
    assert codes(report, "gap") == ["BUILD_GAP", "UNSEEN_AT_DEADLINE"]


def test_confirmed_build_gap_survives_an_inconclusive_registry() -> None:
    report = evaluate(bundle(build=built(MAC), registry=None))
    assert "BUILD_GAP" in codes(report, "gap")
    assert report.exit_code == 2


def test_listed_but_not_built_is_a_conflict() -> None:
    report = evaluate(bundle(build=built(MAC, LINUX)))
    assert report.state(Axis.PUBLISHER) is State.CONFLICTED
    assert finding(report, "LISTED_NOT_BUILT").ids == (SDIST,)
    assert report.exit_code == 2


def test_publisher_mode_requires_a_build_inventory() -> None:
    report = evaluate(bundle(build=None))
    assert codes(report, "inconclusive") == ["BUILD_MISSING"]


@pytest.mark.parametrize("status", ["partial", "failed"])
def test_an_unfinished_inventory_cannot_establish_a_gap_or_a_pass(status: str) -> None:
    for names in ((), TRIO):
        report = evaluate(bundle(build=built(*names, status=status)))
        assert codes(report, "inconclusive") == ["BUILD_INCOMPLETE"]
        assert report.exit_code == 2


def test_unpromised_files_are_noted_without_changing_the_verdict() -> None:
    report = evaluate(
        bundle(build=built(*TRIO, WINDOWS), registry=registry(listed(*TRIO, WINDOWS)))
    )
    assert report.exit_code == 0
    assert codes(report) == ["UNPROMISED_BUILT", "UNEXPECTED_LISTED"]


def test_a_near_match_in_spelling_is_named_but_does_not_count() -> None:
    odd = "Demo-1.0-cp313-cp313-macosx_11_0_arm64.whl"
    report = evaluate(bundle(registry=registry(listed(odd, LINUX, SDIST, at=300))))
    assert report.missing == (MAC,)
    assert finding(report, "NAME_VARIANT").ids == (MAC,)


# --- Yanks ---------------------------------------------------------------------------------


def test_a_yanked_file_is_present_but_fails_by_default() -> None:
    seen = registry(listed(record(MAC, yanked=True), LINUX, SDIST))
    report = evaluate(bundle(registry=seen))
    assert states(report)["publisher"] == "listed"
    assert states(report)["availability"] == "yanked"
    assert (report.exit_code, report.missing) == (1, ())


def test_policy_can_allow_yanks() -> None:
    seen = registry(listed(record(MAC, yanked=True), LINUX, SDIST))
    report = evaluate(bundle(registry=seen, policy=Policy(yanked=YankPolicy.ALLOW)))
    assert report.exit_code == 0
    assert codes(report) == ["YANKED_ALLOWED"]


def test_a_yank_stays_visible_beside_a_missing_file() -> None:
    seen = registry(listed(record(MAC, yanked=True), LINUX, at=300))
    report = evaluate(bundle(registry=seen))
    assert codes(report, "gap") == ["UNSEEN_AT_DEADLINE", "YANKED"]
    assert states(report)["availability"] == "absent"


def test_a_target_is_not_yanked_while_another_wheel_serves_it() -> None:
    needs = Requirements(targets=(LINUX_313,))
    seen = registry(listed(record(LINUX, yanked=True), PURE))
    report = evaluate(bundle(requirements=needs, build=built(LINUX, PURE), registry=seen))
    assert report.exit_code == 0


# --- Consumer ------------------------------------------------------------------------------


def test_consumer_mode_reports_absence_without_blaming_a_build() -> None:
    report = evaluate(bundle(policy=CONSUMER, build=None, registry=registry(listed(MAC))))
    assert states(report)["publisher"] == "unassessed"
    assert codes(report, "gap") == ["ABSENT"]
    assert (report.exit_code, report.compact) == (1, None)


def test_consumer_mode_ignores_the_publisher_deadline() -> None:
    for at in (0, 300, 10_000):
        report = evaluate(bundle(policy=CONSUMER, build=None, registry=registry(listed(at=at))))
        assert states(report)["availability"] == "absent"
        assert "FIRST_SEEN_AFTER_DEADLINE" not in codes(report)


def test_consumer_mode_release_not_found() -> None:
    report = evaluate(bundle(policy=CONSUMER, build=None, registry=registry(unobserved())))
    assert states(report)["availability"] == "unobserved"


def test_lock_covers_everything() -> None:
    report = evaluate(bundle(lock=locked(*TRIO)))
    assert (states(report)["consumer"], report.exit_code) == ("covered", 0)


def test_unexplained_omission_is_a_lock_gap() -> None:
    report = evaluate(bundle(lock=locked(MAC)))
    assert (states(report)["consumer"], report.exit_code) == ("lock_gap", 1)
    assert finding(report, "LOCK_GAP").ids == (LINUX, SDIST)
    assert report.missing == ()


def test_a_filter_turns_an_omission_into_unknown_but_never_spoils_coverage() -> None:
    omitted = evaluate(bundle(lock=locked(MAC, filters=["environments", "upload_cutoff"])))
    assert (states(omitted)["consumer"], omitted.exit_code) == ("unknown", 2)
    assert finding(omitted, "LOCK_FILTER_UNDECIDED").reason == "environments+upload_cutoff"
    complete = evaluate(bundle(lock=locked(*TRIO, filters=["environments"])))
    assert complete.exit_code == 0


def test_deliberate_omission_is_accepted_for_files_under_the_scoped_policy() -> None:
    lock = locked(LINUX, SDIST, excluded=[MAC])
    report = evaluate(bundle(lock=lock))
    assert (states(report)["consumer"], report.exit_code) == ("covered", 0)
    assert finding(report, "LOCK_EXCLUDED").severity == "note"


def test_deliberate_omission_is_a_gap_under_the_all_policy() -> None:
    lock = locked(LINUX, SDIST, excluded=[MAC])
    report = evaluate(bundle(lock=lock, policy=Policy(lock=LockPolicy.ALL)))
    assert (states(report)["consumer"], report.exit_code) == ("excluded", 1)


def test_a_lock_that_excludes_everything_covers_nothing() -> None:
    report = evaluate(bundle(lock=locked(excluded=TRIO)))
    assert (states(report)["consumer"], report.exit_code) == ("excluded", 1)


def test_a_declared_target_is_never_waved_through_as_out_of_scope() -> None:
    needs = Requirements(files=(SDIST,), targets=(LINUX_313,))
    report = evaluate(
        bundle(
            requirements=needs,
            policy=CONSUMER,
            build=None,
            registry=registry(listed(LINUX, SDIST)),
            lock=locked(SDIST, excluded=[LINUX]),
        )
    )
    assert (states(report)["consumer"], report.exit_code) == ("excluded", 1)
    assert finding(report, "LOCK_EXCLUDED").ids == ("linux",)


def test_explained_and_unexplained_omissions_are_reported_apart() -> None:
    report = evaluate(bundle(lock=locked(SDIST, excluded=[MAC])))
    assert finding(report, "LOCK_EXCLUDED").ids == (MAC,)
    assert finding(report, "LOCK_GAP").ids == (LINUX,)


def test_a_locked_file_the_registry_does_not_list_is_a_conflict() -> None:
    report = evaluate(bundle(lock=locked(*TRIO, WINDOWS)))
    assert (states(report)["consumer"], report.exit_code) == ("conflicted", 2)
    assert finding(report, "LOCK_NOT_LISTED").ids == (WINDOWS,)


def test_a_digest_disagreement_with_the_lock_is_a_conflict_even_if_unrequested() -> None:
    seen = registry(listed(record(MAC, sha256="a" * 64), LINUX, SDIST))
    lock = locked(record(MAC, sha256="b" * 64), LINUX, SDIST)
    report = evaluate(bundle(registry=seen, lock=lock))
    assert (states(report)["consumer"], report.exit_code) == ("conflicted", 2)


def test_an_unsupported_lock_is_unknown() -> None:
    lock = LockEvidence(StageStatus.UNSUPPORTED, "uv-lock/1", reason="unsupported_lock_revision")
    report = evaluate(bundle(lock=lock))
    assert finding(report, "LOCK_UNSUPPORTED").reason == "unsupported_lock_revision"
    assert report.exit_code == 2


def test_lock_is_deferred_until_the_release_is_complete() -> None:
    report = evaluate(bundle(registry=registry(listed(MAC, at=300)), lock=locked(MAC)))
    assert (states(report)["consumer"], report.exit_code) == ("deferred", 1)


def test_lock_without_a_usable_registry_is_unknown() -> None:
    report = evaluate(bundle(registry=registry(failed()), lock=locked(MAC)))
    assert states(report)["consumer"] == "unknown"


# --- Content -------------------------------------------------------------------------------

VERIFY = Policy(verify_content=True)


@pytest.mark.parametrize(
    ("remote", "local", "state", "code", "exit_code"),
    [
        ({"sha256": "a" * 64}, {"sha256": "a" * 64}, "verified", None, 0),
        ({"sha256": "a" * 64}, {"sha256": "b" * 64}, "mismatch", "CONTENT_MISMATCH", 1),
        ({"sha256": "a" * 64}, {}, "unknown", "CONTENT_UNVERIFIED", 2),
        ({}, {"sha256": "a" * 64}, "unknown", "CONTENT_UNVERIFIED", 2),
        ({"size": 1}, {"size": 2}, "mismatch", "CONTENT_MISMATCH", 1),
        ({"size": 1}, {"size": 1}, "unknown", "CONTENT_UNVERIFIED", 2),
        (
            {"sha256": "a" * 64, "size": 1},
            {"sha256": "a" * 64, "size": 2},
            "conflicted",
            "CONTENT_CONFLICT",
            2,
        ),
    ],
)
def test_content(
    remote: dict[str, object],
    local: dict[str, object],
    state: str,
    code: str | None,
    exit_code: int,
) -> None:
    report = evaluate(
        bundle(
            policy=VERIFY,
            requirements=Requirements(files=(MAC,)),
            build=built(record(MAC, **local)),
            registry=registry(listed(record(MAC, **remote))),
        )
    )
    assert (states(report)["content"], report.exit_code) == (state, exit_code)
    assert codes(report) == ([code] if code else [])


def test_unverified_content_outranks_a_mismatch_but_keeps_it_visible() -> None:
    report = evaluate(
        bundle(
            policy=VERIFY,
            requirements=Requirements(files=(MAC, LINUX)),
            build=built(record(MAC, sha256="a" * 64), LINUX),
            registry=registry(listed(record(MAC, sha256="b" * 64), LINUX)),
        )
    )
    assert (states(report)["content"], report.exit_code) == ("unknown", 2)
    assert codes(report, "gap") == ["CONTENT_MISMATCH"]


def test_content_needs_something_to_compare_with() -> None:
    policy = Policy(mode=Mode.CONSUMER, verify_content=True)
    report = evaluate(bundle(policy=policy, build=None))
    assert finding(report, "CONTENT_UNVERIFIED").ids == tuple(sorted(TRIO))


def test_content_is_deferred_when_nothing_is_listed_and_unknown_without_a_registry() -> None:
    nothing = evaluate(bundle(policy=VERIFY, registry=registry(listed(at=300))))
    assert (states(nothing)["content"], nothing.exit_code) == ("deferred", 1)
    assert states(evaluate(bundle(policy=VERIFY, registry=None)))["content"] == "unknown"


def test_a_lock_can_serve_as_the_content_baseline() -> None:
    digest = {"sha256": "a" * 64}
    report = evaluate(
        bundle(
            policy=Policy(mode=Mode.CONSUMER, verify_content=True),
            requirements=Requirements(files=(MAC,)),
            build=None,
            registry=registry(listed(record(MAC, **digest))),
            lock=locked(record(MAC, **digest)),
        )
    )
    assert states(report)["content"] == "verified"


# --- Targets -------------------------------------------------------------------------------


def targets(*items: Target, **changes: object) -> dict[str, object]:
    return {"requirements": Requirements(targets=items)} | changes


def test_one_pure_wheel_satisfies_many_targets() -> None:
    report = evaluate(
        bundle(
            **targets(LINUX_313, WINDOWS_313), build=built(PURE), registry=registry(listed(PURE))
        )
    )
    assert states(report)["compatibility"] == "compatible"
    assert report.exit_code == 0


def test_an_uncovered_target_and_a_source_only_target_are_told_apart() -> None:
    both = targets(LINUX_313, WINDOWS_313, policy=CONSUMER, build=None)
    no_sdist = evaluate(bundle(**both, registry=registry(listed(LINUX))))
    assert states(no_sdist)["compatibility"] == "uncovered"
    assert finding(no_sdist, "TARGET_UNCOVERED").ids == ("windows",)
    sdist = evaluate(bundle(**both, registry=registry(listed(LINUX, SDIST))))
    assert states(sdist)["compatibility"] == "source_only"
    assert sdist.exit_code == 1


def test_a_target_that_was_never_built_is_a_build_gap_first() -> None:
    report = evaluate(
        bundle(
            **targets(LINUX_313, WINDOWS_313),
            build=built(LINUX),
            registry=registry(listed(LINUX, at=300)),
        )
    )
    assert codes(report, "gap") == ["BUILD_GAP"]
    assert states(report)["compatibility"] == "deferred"


def test_target_coverage_is_deferred_while_uploads_may_continue() -> None:
    report = evaluate(
        bundle(
            **targets(LINUX_313, WINDOWS_313),
            build=built(LINUX, WINDOWS),
            registry=registry(listed(LINUX, at=10)),
        )
    )
    assert states(report)["compatibility"] == "deferred"
    assert states(report)["publisher"] == "pending"


def test_requires_python_can_rule_out_a_wheel_with_matching_tags() -> None:
    seen = registry(listed(record(PURE, requires_python=">=3.14")))
    report = evaluate(bundle(**targets(LINUX_313), build=built(PURE), registry=seen))
    assert states(report)["publisher"] == "listed"  # listing and compatibility stay separate
    assert states(report)["compatibility"] == "uncovered"


OLD_PURE = record(PURE, requires_python="<3.13")  # right tags, wrong Python


def test_a_wheel_for_another_python_does_not_end_the_wait_for_the_right_one() -> None:
    needs = targets(LINUX_313, build=built(PURE, LINUX))
    early = evaluate(bundle(**needs, registry=registry(listed(OLD_PURE, at=10))))
    assert (states(early)["publisher"], early.exit_code) == ("pending", 2)
    assert states(early)["compatibility"] == "deferred"
    late = evaluate(bundle(**needs, registry=registry(listed(OLD_PURE, at=300))))
    assert (states(late)["publisher"], late.missing, late.exit_code) == ("unseen", ("linux",), 1)
    seen = registry(listed(OLD_PURE, at=300), listed(OLD_PURE, LINUX, at=400))
    assert finding(evaluate(bundle(**needs, registry=seen)), "FIRST_SEEN_AFTER_DEADLINE").ids


def test_a_target_is_yanked_when_its_only_usable_wheel_is() -> None:
    seen = registry(listed(OLD_PURE, record(LINUX, yanked=True)))
    needs = targets(LINUX_313, policy=CONSUMER, build=None, registry=seen)
    report = evaluate(bundle(**needs))
    assert (codes(report, "gap"), report.exit_code) == (["YANKED"], 1)


def test_a_yanked_wheel_does_not_settle_an_undecided_target() -> None:
    seen = registry(listed(record(PURE, requires_python=">=3.13.2"), record(LINUX, yanked=True)))
    report = evaluate(bundle(**targets(LINUX_313, policy=CONSUMER, build=None, registry=seen)))
    assert codes(report) == ["TARGET_UNDECIDED"]


def test_a_lock_with_only_an_unusable_wheel_does_not_cover_the_target() -> None:
    seen = registry(listed(OLD_PURE, LINUX))
    needs = targets(LINUX_313, policy=CONSUMER, build=None, registry=seen)
    report = evaluate(bundle(**needs, lock=locked(PURE)))
    assert (codes(report, "gap"), report.exit_code) == (["LOCK_GAP"], 1)
    assert states(report)["consumer"] == "lock_gap"
    assert evaluate(bundle(**needs, lock=locked(PURE, LINUX))).exit_code == 0


def test_a_lock_that_offers_only_a_yanked_wheel_follows_the_yank_policy() -> None:
    seen = registry(listed(record(PURE, yanked=True), LINUX))
    for yanked, exit_code in ((YankPolicy.FAIL, 1), (YankPolicy.ALLOW, 0)):
        policy = Policy(mode=Mode.CONSUMER, yanked=yanked)
        needs = targets(LINUX_313, policy=policy, build=None, registry=seen)
        assert evaluate(bundle(**needs, lock=locked(PURE))).exit_code == exit_code


def test_an_allowed_yanked_wheel_can_settle_a_target() -> None:
    seen = registry(listed(record(PURE, requires_python=">=3.13.2"), record(LINUX, yanked=True)))
    policy = Policy(mode=Mode.CONSUMER, yanked=YankPolicy.ALLOW)
    needs = targets(LINUX_313, policy=policy, build=None, registry=seen)
    assert evaluate(bundle(**needs)).exit_code == 0


def test_a_lock_with_only_an_undecided_wheel_is_unknown() -> None:
    seen = registry(listed(record(PURE, requires_python=">=3.13.2"), LINUX))
    needs = targets(LINUX_313, policy=CONSUMER, build=None, registry=seen)
    report = evaluate(bundle(**needs, lock=locked(PURE)))
    assert states(report)["compatibility"] == "compatible"
    assert states(report)["consumer"] == "unknown"
    assert finding(report, "TARGET_UNDECIDED").axis is Axis.CONSUMER


def test_a_lock_is_not_judged_for_a_target_that_no_listed_wheel_serves() -> None:
    needs = targets(LINUX_313, policy=CONSUMER, build=None, registry=registry(listed(OLD_PURE)))
    report = evaluate(bundle(**needs, lock=locked(PURE)))
    assert codes(report) == ["TARGET_UNCOVERED"]
    assert states(report)["consumer"] == "deferred"


def test_every_wheel_that_serves_a_target_must_be_verified() -> None:
    digest = "a" * 64
    pure, linux = record(PURE, sha256=digest), record(LINUX, sha256=digest)
    seen = registry(listed(pure, linux))
    needs = targets(LINUX_313, policy=Policy(verify_content=True), registry=seen)
    report = evaluate(bundle(**needs, build=built(pure)))
    assert (states(report)["content"], report.exit_code) == ("unknown", 2)
    assert finding(report, "CONTENT_UNVERIFIED").ids == (LINUX,)
    assert evaluate(bundle(**needs, build=built(pure, linux))).exit_code == 0


def test_requires_python_that_splits_micro_releases_is_undecided() -> None:
    seen = registry(listed(record(PURE, requires_python=">=3.13.2")))
    report = evaluate(bundle(**targets(LINUX_313), build=built(PURE), registry=seen))
    assert codes(report, "inconclusive") == ["TARGET_UNDECIDED"]


def test_an_incomplete_profile_is_unknown_and_never_vacuously_listed() -> None:
    report = evaluate(bundle(**targets(Target("mystery", "3.13", ()))))
    assert states(report)["publisher"] == "unknown"
    assert states(report)["compatibility"] == "unknown"
    assert codes(report) == ["TARGET_PROFILE_INCOMPLETE"]
    with_lock = evaluate(bundle(**targets(Target("mystery", "3.13", ())), lock=locked(MAC, LINUX)))
    assert states(with_lock)["consumer"] == "unknown"


def test_a_deferred_target_does_not_hide_an_unknown_one() -> None:
    items = (WINDOWS_313, Target("mystery", "3.13", ()))
    report = evaluate(bundle(**targets(*items), build=built(LINUX), registry=registry(listed())))
    assert codes(report, "gap") == ["BUILD_GAP"]
    assert states(report)["compatibility"] == "unknown"
    assert report.exit_code == 2


def test_targets_without_a_registry_are_unknown() -> None:
    report = evaluate(bundle(**targets(LINUX_313), registry=None))
    assert states(report)["compatibility"] == "unknown"


# --- Timeline ------------------------------------------------------------------------------


def test_timeline_records_what_changed_and_when() -> None:
    report = evaluate(
        bundle(
            registry=registry(
                unobserved(at=0),
                listed(MAC, LINUX, at=15),
                failed(at=30),
                listed(record(MAC, yanked=True), at=45),
                listed(MAC, LINUX, SDIST, at=60),
                base_s=5,
            )
        )
    )
    assert [(e.observation, e.elapsed_ms, e.kind, e.ids) for e in report.timeline] == [
        (0, 5000, "release_unobserved", ()),
        (1, 20000, "first_listed", (MAC, LINUX)),
        (2, 35000, "lookup_failed", ()),
        (3, 50000, "disappeared", (LINUX,)),
        (3, 50000, "changed", (MAC,)),
        (4, 65000, "first_listed", (SDIST,)),
        (4, 65000, "relisted", (LINUX,)),
        (4, 65000, "changed", (MAC,)),
    ]
    assert {"FILE_DISAPPEARED", "FILE_CHANGED", "OBSERVATION_FAILED"} <= set(codes(report, "note"))


# --- Compact projection --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, ("listed", "unassessed", 0)),
        ({"registry": registry(listed(MAC, at=300))}, ("unseen", "deferred", 1)),
        ({"registry": registry(listed(MAC))}, ("pending", "deferred", 2)),
        ({"build": built(MAC), "registry": registry(listed(MAC))}, ("build_gap", "deferred", 1)),
        ({"lock": locked(MAC)}, ("listed", "lock_gap", 1)),
        ({"lock": locked(MAC, filters=["environments"])}, ("unknown", "unknown", 2)),
        ({"build": None}, ("unknown", "unknown", 2)),
        ({"lock": locked(*TRIO, WINDOWS)}, ("unknown", "unknown", 2)),
    ],
)
def test_full_bundles_project_onto_the_compact_contract(
    changes: dict[str, object], expected: tuple[str, str, int]
) -> None:
    compact = evaluate(bundle(**changes)).compact
    assert compact is not None
    assert (compact.publisher, compact.consumer, compact.exit_code) == expected
