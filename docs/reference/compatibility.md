# Compatibility and test coverage

## What has been executed

| System | Python | Tests | When |
| --- | --- | --- | --- |
| macOS 27.3, Apple silicon | 3.12.16, 3.13.18, 3.14.10, 3.15.3 | full suite, 795 passed on each | 2026-12-23 |
| macOS 27.3, Apple silicon | 3.12.16, 3.13.18, 3.15.3 | wheel and source distribution installed in clean environments | 2026-12-22 |
| macOS 27.3, Apple silicon | 3.16.0a2, experimental | suite without the packaging tests, 787 passed | 2026-12-23 |
| macOS 27.3, Apple silicon | 3.12.16 with packaging 26.1 and urllib3 2.5.0 | suite without the packaging tests, 790 passed | 2026-12-23 |
| Linux x86_64, Ubuntu 24.04 | 3.12, 3.13, 3.14, 3.15 | full suite in [CI](https://github.com/madangopalchowdari/wheeltrace/actions/runs/51160447810) | 2026-12-23 |
| Windows x64, Server 2025 | 3.12, 3.15 | full suite in CI, 11 tests for other systems skipped | 2026-12-23 |
| macOS 15, arm64 | 3.12, 3.15 | full suite in CI | 2026-12-23 |

Platform fixtures for Windows and Linux are *simulated*. They test how WheelTrace judges wheels for
those systems, not that such a wheel installs. The CI runs above show that WheelTrace itself runs there.

## Versioned interfaces

| Interface | Version | Promise |
| --- | --- | --- |
| Evidence, inventory and registry documents | 1 | Later releases keep reading version 1. Files are never rewritten in place. |
| Compact format | 1 | Permanent. |
| Report and other JSON output | 1 | Fields may be added in a minor release. Meaning does not change within a version. |
| Finding and reason codes | | Never reused with another meaning. |
| Manifest | 1 | Same as evidence. |
| Python API | `__all__` in `wheeltrace` | Follows the package version. Before 1.0, a minor release may change it, with a note in the changelog. |
| Command line | | Same as the Python API. |

Unknown major versions and unknown fields are rejected, because a field that is ignored could change
the decision. An old WheelTrace may therefore refuse evidence from a newer one. Upgrade to read it.
