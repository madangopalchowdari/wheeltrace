# Progress

Read this first when you resume work. Update it when a milestone changes. Last update: 2026-12-22.

| Milestone | State | Proof |
| --- | --- | --- |
| M0 Foundation | done | Both entry points print help and version, [decisions](adr/README.md), [comparison](comparison.md) |
| M1 Engine, compact format, demo | done | `pytest tests/acceptance` passes 34 of 34 cases |
| M2 Evidence, reports, export | done | `tests/e2e/test_privacy.py`, `tests/unit/test_export.py` |
| M3 PyPI capture and watch | done | `tests/integration`, and the live test |
| M4 Consumer mode, `uv.lock`, `pylock.toml` | done | `tests/contract/test_locks.py`, [lock files](reference/locks.md) |
| M5 Targets and content | done as simulation | `tests/unit/test_compatibility.py`. Not executed on Linux or Windows |
| M6 CI and contributor material | written, CI never run | `tests/cli/test_ci_example.py` |
| M7 Release candidate | local part done | [Evidence](release/evidence.md), [checklist](release/checklist.md) |

## State of the repository

The source is public at <https://github.com/madangopalchowdari/wheeltrace>. No package is published.

## Blocked on the owner

Copyright holder, package name, security contact, conduct contact and publishing rights. The
[checklist](release/checklist.md) has the details.

## Next steps

1. Read the first CI runs on Linux and Windows and fix what they find.
2. Let someone else review the privacy boundary.
3. Try the tool on a real release of a willing project, first in advisory mode.
4. Decide about the [validation protocol](validation-protocol.md).

Next useful task for a contributor: [consumer example in the
quickstart](contributing/issues/02-consumer-quickstart.md).

## Notes for the next session

- Run `uv run --locked pytest -q` first. It takes about 20 seconds.
- Do not regenerate `tests/golden`.
- After code changes, run the generators listed in `CONTRIBUTING.md`.
- uv lock revisions 1 and 4 were not found in any tested uv version, so they are declined on
  purpose.
