# Concepts

## Four records and one question at a time

```text
 manifest          dist/             PyPI               uv.lock / pylock.toml
 (promise)        (build)          (registry)                  (lock)
     |               |                 |                          |
     |           inventory        capture, watch                  |
     |               |                 |                          |
     +-------+-------+--------+--------+-------------+------------+
             |                                       |
             v                                       v
        requirements + policy                     evidence
             |                                       |
             +------------------+--------------------+
                                v
                       pure decision engine
                                |
              +-----------------+------------------+
              v                 v                  v
           report            timeline          next check
```

In words: the manifest states the promise and the policy. Three collectors record evidence about the
build, the registry and the lock. A function without side effects compares them and returns a
report, a timeline and one next manual check. A saved *bundle* holds the inputs, so the same
function can run again later.

| Record | Answers | Does not answer |
| --- | --- | --- |
| Manifest | What did we say we would ship? | Whether that was sensible |
| Inventory | Which files were in this directory? | Whether they were uploaded |
| Registry snapshot | What did PyPI list at this moment? | What it listed before or after |
| Lock | Which files did a resolver record? | When, or with which unrecorded settings |

## Files and targets

An **exact file** is a promise about one filename. Comparison is exact and case-sensitive. Five
files listed is not the same as the five promised files, and WheelTrace names the difference.

A **target** is a promise about an environment, such as CPython 3.13 on `manylinux_2_28_x86_64`. Any
listed wheel whose tags and `Requires-Python` admit it will do. This is a prediction from tags, not
an installation test. A listed wheel for another Python does not count, and neither does a yanked one
while policy forbids yanks. The same rule decides whether a lock serves the target. If every wheel
you built is listed and none fits, the publisher check says `listed` and the compatibility check
reports the gap.

## Five checks

Each check has a state, and each state has an outcome.

| Check | Question | Pass | Gap | Inconclusive |
| --- | --- | --- | --- | --- |
| publisher | Was the promise built and listed by the deadline? | `listed` | `build_gap`, `unseen` | `pending`, `conflicted`, `unknown` |
| availability | Are the requested items listed and not yanked? | `listed` | `absent`, `unobserved`, `yanked` | `pending`, `unknown` |
| content | Do recorded digests agree? | `verified` | `mismatch` | `conflicted`, `unknown` |
| compatibility | Does a listed wheel fit each target? | `compatible` | `uncovered`, `source_only` | `unknown` |
| consumer | Does the lock record the requested items? | `covered` | `lock_gap`, `excluded` | `conflicted`, `unknown` |

`unassessed` means that you did not ask. `deferred` means that an earlier gap has to be fixed first.
Both are neutral. Neither is a pass, and the report says so. `excluded` means that the lock's own
Python range rules out everything you asked for. That is deliberate, but the lock still does not
serve the request. [Outcomes](reference/outcomes.md) shows real output for each state.

One inconclusive check makes the whole result inconclusive, exit 2, even if another check found a
gap. The gap stays in the report.

## Modes

**Publisher mode** is the default. It needs a build inventory and applies the deadline.

**Consumer mode** is for a release that you did not build. It never says anything about the build,
and it has no deadline: an item is either listed as of the observation or it is not.

## Time

A deadline counts from the start of the release. By default that is the first observation. State the
real start with `--release-started` if you began to observe later.

"Not listed by the deadline" needs a usable lookup *at or after* the deadline. If the last
successful look was earlier, the state is `pending` or `unknown`. A response that a cache stored
before the deadline does not count either.

`unseen` is not "failed". The files may appear a minute later, and then the report records that they
were first seen after the deadline.

## What makes an observation unusable

| Situation | Treatment |
| --- | --- |
| Timeout, throttling, server error, malformed data | The lookup failed. Earlier observations stand. |
| 404 | The release was *unobserved*, which is a finding. That differs from a release that exists with no files. |
| Older registry serial than before | Stale. Ignored for decisions, kept in the timeline. |
| Files vanished but the serial did not change | Ambiguous. Ignored, kept. |
| 404 after the release had been seen | Ambiguous. A 404 has no serial to compare. |

## Evidence origin

`synthetic` evidence comes from fixtures. `recorded` evidence came from a collector. Combining the
two gives a synthetic bundle. Every report prints the origin.

## One example per role

- **Release manager.** The CI job ends with exit 1 and `UNSEEN_AT_DEADLINE` for the Windows wheel.
  The next check points to the upload log, which shows a rejected file.
- **Package user.** `uv sync` builds from source on Windows. Consumer mode says that a Windows wheel
  is listed and that the lock omits it: `LOCK_GAP`. The lock predates the end of the upload.
- **Maintainer who receives the report.** The user attaches a redacted bundle. The maintainer
  replays it, sees which token is missing at which relative time, and compares that with the release
  log.
