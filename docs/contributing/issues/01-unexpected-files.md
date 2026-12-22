# 1. Add a regression fixture with two unexpected files (beginner)

**Problem.** Five listed files can hide a missing one if two of them are wrong. The tests have one
unexpected file but no case with two unexpected files and a different order.

**Expected result.** A compact fixture promises `A`, `B`, `C`. The registry lists two ids that were
not promised and lacks one that was. The decision names exactly the missing id, with exit 1, in
every order of the lists.

**Files to inspect.** `fixtures/equal-count.json`, `docs/reference/compact.md`,
`tests/unit/test_verdicts.py`

**Not part of this.** Changes in `src/`. Changes of `tests/acceptance/cases.json`, which is supplied
data.

**Verify.**

```sh
uv run --locked pytest -q tests/unit/test_verdicts.py
uv run --locked wheeltrace replay fixtures/two-unexpected.json --format json
```

**Reviewer checklist.**

- [ ] The expected value was worked out by hand and is written in the test.
- [ ] The test tries more than one order.
- [ ] The test compares the complete output and the exit code.
- [ ] Only ids are used, no real filenames.
