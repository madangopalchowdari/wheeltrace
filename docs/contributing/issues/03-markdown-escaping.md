# 3. Add an escaping case for a malformed label (beginner)

**Problem.** Labels from files could contain markup. The tests cover common cases. A nested
combination such as a link in a table cell in a code span is not among them.

**Expected result.** One more entry in `HOSTILE` in `tests/unit/test_reports.py` with an invented
label. All existing assertions pass for it: no active markup, no control characters, no line that
starts a workflow command. If one fails, you have found a bug. Describe it in the pull request.

**Files to inspect.** `src/wheeltrace/reports/escape.py`, `tests/unit/test_reports.py`,
`tests/e2e/test_privacy.py`

**Not part of this.** A Markdown library, HTML output, looser rules for names in `formats/names.py`.

**Verify.**

```sh
uv run --locked pytest -q tests/unit/test_reports.py tests/e2e/test_privacy.py
```

**Reviewer checklist.**

- [ ] The label is invented and contains no real name, address or token.
- [ ] The case differs from the existing ones, and a comment says how.
- [ ] No assertion was weakened.
- [ ] The rendered text was looked at in a Markdown viewer.
