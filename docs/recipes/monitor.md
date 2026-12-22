# Monitor an upload

`watch` observes a release until the answer is settled or the deadline passes.

```sh
wheeltrace watch --config wheeltrace.toml --build build.json --online \
  --deadline 600 --interval 30 --save run.json
```

- The last lookup starts at the deadline, because an earlier one cannot show what was listed then.
  The command ends at the latest after the deadline plus one `--timeout`.
- A failed lookup is recorded and does not end the watch. If the lookups at the end fail, the result
  is inconclusive, even if earlier ones worked.
- If PyPI asks clients to wait, `watch` waits. If that exceeds the time limit, it stops and reports
  what it knows.
- Ctrl+C ends with exit code 130. With `--save`, the observations so far are written and can be
  replayed.
- The minimum interval is 5 seconds. PyPI caches responses, so shorter intervals would not show
  more.

Without `--build`, `watch` uses consumer mode and answers only whether the items are listed.

WheelTrace has no background service. For a check on a schedule, use your CI system or `cron` with
`capture`, and compare the snapshots.
