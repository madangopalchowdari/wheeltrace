# 4. Support a future `uv.lock` revision (advanced)

**Problem.** The reader accepts revisions none, 2, 3 and 5. Newer uv versions will raise the number,
and then every lock is declined with `unsupported_lock_revision`.

**Expected result.** The new revision is read, or a documented reason says why it cannot be.
Restrictions that the reader does not evaluate appear as a filter and lead to an inconclusive
result. All older fixtures give the same result as before.

**Files to inspect.** `src/wheeltrace/adapters/uv_lock.py`, `tests/contract/test_locks.py`,
`scripts/make_lock_fixtures.py`, `tests/fixtures/README.md`, `docs/reference/locks.md`,
`docs/adr/0005-lock-omissions.md`

**Not part of this.** Evaluating markers, resolving dependencies, writing locks, calling uv from
WheelTrace.

**Steps.**

1. Generate locks with the new uv for each setting in the fixture table. Read the uv changelog for
   the reason of the new number.
2. List each new field and what it does. If you do not know, the reader must decline it.
3. Write the expected results first.
4. Extend `SUPPORTED_REVISIONS` and the known fields.

**Verify.**

```sh
uv run --locked pytest -q tests/contract/test_locks.py tests/docs
```

**Reviewer checklist.**

- [ ] The fixtures are real tool output, sanitized, with the tool version in the name.
- [ ] A test shows that an unknown field and the next revision are declined.
- [ ] The shared suite shows no network access and no written file.
- [ ] No older expectation changed.
- [ ] The documentation lists only versions that were tested.
