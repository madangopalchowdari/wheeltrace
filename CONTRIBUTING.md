# Contributing

Thank you for helping. A report of a real incident, a clearer sentence or one more regression case
are all useful.

## Set up a fresh checkout

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git. uv installs Python
3.12 or later if it is missing.

Linux and macOS:

```sh
git clone https://github.com/madangopalchowdari/wheeltrace.git
cd wheeltrace
uv sync --locked --all-groups
uv run --locked python -m wheeltrace demo
```

Windows, in PowerShell, without WSL:

```powershell
winget install --id astral-sh.uv
git clone https://github.com/madangopalchowdari/wheeltrace.git
cd wheeltrace
uv sync --locked --all-groups
uv run --locked python -m wheeltrace demo
```

All commands below are the same on every system. CI runs the tests on Linux, macOS and
Windows. The Windows setup above has not been tried by a person yet, so a report is welcome.

## A first contribution in fifteen minutes

Add one case to the compact format, which describes files by letters.

1. Create `fixtures/two-extras.json`:

    ```json
    {"v":1,"origin":"synthetic","expected":["A","B"],"built":["A","B"],"registry":["X","A","W"],"elapsed_s":300,"deadline_s":300}
    ```

2. Decide by hand what the answer is, with the [table](docs/reference/compact.md). `B` is missing at
   the deadline. `W` and `X` do not matter.
3. Compare: `uv run --locked wheeltrace replay fixtures/two-extras.json --format json`
4. Add a test to `tests/unit/test_verdicts.py` that states the answer you worked out, not the output
   you copied.
5. Run it: `uv run --locked pytest -q tests/unit/test_verdicts.py`

[Prepared tasks](docs/contributing/issues/README.md) are the next step.

## Commands

Run all of these before you open a pull request. CI runs the same.

```sh
uv sync --locked --all-groups
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy --strict src/wheeltrace
uv run --locked pytest -q --cov=wheeltrace --cov-branch --cov-report=term-missing --cov-fail-under=90
uv run --locked coverage report --include "*/domain/verdicts.py" --fail-under=100
uv run --locked mkdocs build --strict
uv build
uv run --locked python -m wheeltrace demo
```

`uv run --locked ruff format .` and `uv run --locked ruff check --fix .` repair most style problems.
`uv run --locked mkdocs serve` shows the documentation at `http://127.0.0.1:8000`.

## Which tests to run

| You changed | Run |
| --- | --- |
| A decision rule | `pytest tests/acceptance tests/unit tests/property` |
| A lock reader or a schema | `pytest tests/contract` |
| The PyPI client or `watch` | `pytest tests/integration` |
| The command line | `pytest tests/cli tests/e2e` |
| Rendering, export or error messages | `pytest tests/unit/test_reports.py tests/unit/test_export.py tests/e2e/test_privacy.py` |
| Documentation | `pytest tests/docs` |
| Packaging | `pytest -m packaging` |

Tests never contact the internet. The packaging tests are the exception: they let uv download the
dependencies if they are not in its cache. `WHEELTRACE_LIVE=1 pytest -m live` contacts PyPI and is
optional.

## Conventions

- A change of a decision starts with a failing test. Work out the expected value by hand.
- `domain/` has no input or output. See [architecture](docs/architecture.md).
- Uncertainty is `inconclusive`. Never return a pass or a gap because it is more convenient.
- An error message contains a stable code and a field path, and never the rejected value.
- Text from outside is escaped in `reports/`, and only there.
- Comments explain why. Names explain what.
- Some files are generated. After a change in code, run what applies:

```sh
uv run --locked python scripts/make_schemas.py
uv run --locked python scripts/make_reference.py
uv run --locked python scripts/docs_examples.py --update
```

- Never regenerate `tests/golden`. A difference there means that saved evidence would change its
  meaning.

## Fixtures and privacy

Before you add a fixture, confirm each line:

- [ ] It is synthetic, or it comes from a public package and was sanitized.
- [ ] It has no private project name, host name, user name, path, token or e-mail address.
- [ ] It is as small as the case allows.
- [ ] `tests/fixtures/README.md` says which tool and version produced it.
- [ ] The expected result is in a test, not in the fixture.

Never commit a lock from a customer or an employer, even if it looks harmless.
`scripts/make_lock_fixtures.py` shows how the existing ones were made.

## Add a lock reader or a revision

1. Produce a real lock with the new tool version in an empty folder, for a small public package.
2. Compare it with the older fixtures. For every new field, ask: *can it explain a missing file?*
3. Sanitize it, add it to `tests/fixtures/locks`, and write the expected result first.
4. If you cannot tell what a field does, decline the lock. A declined lock is a correct answer.
5. Update the table in [lock files](docs/reference/locks.md) with the versions that you really
   tested.

A new reader follows the same steps and implements `LockReader`. See [extending
it](docs/architecture.md#extending-it). New formats first need two independent real uses, as
described in the [proposals](docs/proposals/README.md).

## Pull requests

Keep one topic per pull request. Describe the problem, not only the change. A reviewer checks:

- [ ] A test fails without the change.
- [ ] No case that was inconclusive becomes a pass without new evidence.
- [ ] Output, errors and fixtures contain no private data.
- [ ] Documentation, example and [changelog](CHANGELOG.md) are updated, including limits.
- [ ] Schemas and golden files still read old evidence.
- [ ] New dependencies have a decision record.

By contributing you agree that your work is published under the license of the project, once the
owner has confirmed it.
