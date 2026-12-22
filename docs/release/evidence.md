# Release evidence for 0.1.0rc1

Measured on 2026-12-23 on one machine: MacBook Pro, Apple M5 Pro, 48 GB, macOS 27.3. The
section on CI has its own source. No package was published.

## Tests

| Check | Result |
| --- | --- |
| Supplied acceptance cases | 34 of 34, with exact output and exit code |
| Full suite on Python 3.12, 3.13, 3.14 and 3.15 | 795 passed, 1 skipped (the live test) on each |
| Full suite from the unpacked source distribution, Python 3.12 | 795 passed, 1 skipped |
| Live test against pypi.org | 1 passed, run separately |
| Coverage with branches | 98.35% overall, 100% of `domain/verdicts.py` (407 statements, 208 branches) |
| `ruff format --check`, `ruff check`, `mypy --strict` | no findings |
| `mkdocs build --strict` | no warnings |
| `twine check --strict` | both files passed |
| Mutated input: 30000 evidence documents and 8000 locks, fixed seed, one run on 2026-12-22 | no unexpected exception |
| Random targets against a separately written rule, 100000 cases, one run | no disagreement |
| Random redacted bundles with targets, 20000 cases, one run | every verdict kept, no refusal |
| Property tests with 80 seeds, 8 at a time | all passed |

No line or branch is excluded from coverage except `TYPE_CHECKING` blocks, overloads and protocol
bodies.

## CI

[Run for commit 0f05470](https://github.com/madangopalchowdari/wheeltrace/actions/runs/51160447810), 2026-12-23, on GitHub-hosted runners. All 13 jobs passed:

| System | Python | Result |
| --- | --- | --- |
| Ubuntu 24.04, x86_64 | 3.12, 3.13, 3.14, 3.15 | 795 passed, 1 skipped on each |
| Windows Server 2025, x64 | 3.12, 3.15 | 784 passed, 12 skipped on each. Coverage 97.88% |
| macOS 15, arm64 | 3.12, 3.15 | 795 passed, 1 skipped on each |
| Ubuntu 24.04, lowest dependencies | 3.12 | 790 passed, 1 skipped |
| Ubuntu 24.04, experimental | 3.16 prerelease | 787 passed, 4 skipped |

The sample release check returned the expected exit code 1.

## Regression suites

[wheeltrace-regression](https://github.com/madangopalchowdari/wheeltrace-regression) installs a commit
of WheelTrace and runs 38 cases on every change and once a week. The
[latest results](https://github.com/madangopalchowdari/wheeltrace-regression/blob/results/README.md)
are published there.

- **Real releases.** For 16 releases on PyPI and 21 targets each, WheelTrace's prediction was compared
  with uv 0.13.13, which was asked separately. All 336 agree: 228 with a usable wheel and 108
  without. This covers tags and `Requires-Python` as PyPI showed them on the day of capture.
- **Project cases.** 9 for a publisher and 13 for a consumer, with expectations written before the
  first run.
- **Sensitivity.** The suites notice two of the defects that the audit fixed when they run on the
  commit before it. The other four need metadata that these real releases do not have, so only the
  tests in this repository cover them.

## Clean installation

The wheel and the source distribution were each installed in new environments with Python 3.12, 3.13
and 3.15, outside the source tree. In all six, `demo` returned 0 and `replay late.json` printed the
expected line with exit 1.

## Performance

`uv run --locked python scripts/benchmark.py`, Python 3.12.16, seven runs in fresh processes,
synthetic data with one build, two observations, one lock and content comparison. The measurement
includes reading, deciding and JSON output, and excludes starting Python.

| Files per record | Median time | Slowest | Peak memory of Python objects |
| --- | --- | --- | --- |
| 1000 | 0.029 s | 0.031 s | 2.2 MiB |
| 10000 | 0.318 s | 0.376 s | 23.2 MiB |

The proposed budget is 2 s and 128 MiB for 10000. It is not enforced, because it has not been
calibrated on CI machines.

## Reproducible build

Two builds with `SOURCE_DATE_EPOCH=1767225600` gave identical SHA-256 digests for both files. The
second was made from a copy in another folder, with changed file times and another Python version.
Without the variable, the digests differ, because hatchling then uses a fixed default date instead.
The release template sets it to the time of the commit. Not tested: another operating system, and
another hatchling version.

## Found by verification

- With `packaging` 25.0 and 26.0, a wheel with the tag `cp315-abi3t` was reported as unusable. The
  minimum is now 26.1.
- A refused connection was reported as a timeout.
- A build gap before the deadline gave exit 2 instead of 1.
- A declared target that the lock excludes was reported as covered.

An audit of the finished code on 2026-12-23 found more. Six defects could give a wrong verdict for
declared targets, and four of those could pass a release that should not pass. The earlier tests
missed them because the random evidence never contained targets or `Requires-Python`. It does now.
`CHANGELOG.md` lists them. The audit also found that a property test discarded
most of its input and failed at random on a busy machine.

Each defect has a regression test.

## Accessibility

Checked: reports use words for every state and use colour only in addition. `NO_COLOR`, `--no-color`
and redirected output give plain text. Diagrams in the documentation have a description in words.
All documentation pages state their language, have one main heading, no skipped level in the content
and header cells in every table.

Not checked: a screen reader, colour contrast of the theme, and keyboard use of the search dialog.

## Open risks

- Tests that need links, file modes or signals of Linux and macOS are skipped on Windows, so these paths
  are less tested there.
- An old first response from PyPI cannot be detected if it does not state its age.
- The privacy tests were written by the author of the code. Nobody else has reviewed them.
- Many real locks have markers and will get an inconclusive result. How often is unknown.
- It is not shown that people reach the right action faster with WheelTrace.
