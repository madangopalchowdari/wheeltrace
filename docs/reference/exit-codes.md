# Exit codes

| Code | Meaning | Typical reaction in CI |
| --- | --- | --- |
| 0 | Every requested check passed. | Continue. |
| 1 | The evidence establishes a gap. | Stop and read the next check. |
| 2 | Evidence is missing, pending, conflicting or unusable, or the command or a file is wrong. | Stop. Do not treat it as a pass or as a gap. |
| 130 | Interrupted. Evidence collected so far is saved if `--save` was given. | Run again. |

Rules:

- One inconclusive check gives 2, even next to an established gap. The gap stays in the report.
- Checks that you did not request do not affect the code.
- `inventory` and `capture` return 0 when the record is complete, and 2 when it is partial or the
  lookup failed. A 404 is a complete record. They write the record in both cases.
- `diff` returns 0 for no difference, 1 for a difference, and 2 if the two cannot be compared.
- `demo`, `init`, `validate`, `doctor`, `explain` and `export` return 0 or 2.
- With `--format json`, a usage problem in `check`, `watch`, `replay`, `explain` or `diff` also
  prints a `wheeltrace.error` document. Invalid compact evidence prints the `unknown` decision.

To let a job continue on code 1 without hiding it, see [advisory mode](../recipes/ci.md).
