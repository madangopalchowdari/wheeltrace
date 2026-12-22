# Replay evidence offline

A bundle contains the evidence and the policy. It does not contain the verdict, so `replay` decides
again from the same facts. It needs no network, and it never uses the current time.

```console
$ wheeltrace replay run.json
demo 1.0 (synthetic evidence)
Result: GAP (exit 1)

Checks
  publisher     unseen       gap
  availability  absent       gap
  content       unassessed   neutral
  compatibility unassessed   neutral
  consumer      unassessed   neutral

Registry state as of observation 2, 300 s after the start, at 2026-01-31T09:35:00Z.

Findings
  gap: UNSEEN_AT_DEADLINE
    Promised items were built but not listed at the deadline.
    - demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl
    - demo-1.0-cp313-cp313-win_amd64.whl
    - demo-1.0.tar.gz

Next check
  Read the upload job log for the first missing file and look for a rejection or an early exit. Compare with the release page before uploading anything again.

A listed file was available when observed. This does not show that it installs or works.
```

Use it to

- check a colleague's result on another machine,
- keep proof of what was listed when a release was announced,
- turn an incident into a regression test. `CONTRIBUTING.md` in the repository shows how.

`wheeltrace explain run.json` adds the basis of each finding and the timeline.

Bundles from an earlier WheelTrace version stay readable. If a later version corrects a rule, the
verdict of an old bundle can change, and the changelog says so. The evidence does not change.

Only save-files of `check`, `watch` and `export` can be replayed. An inventory or a snapshot alone
has no promise to compare with.
