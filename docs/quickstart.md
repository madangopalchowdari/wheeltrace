# Quickstart

This page diagnoses one incident with saved, synthetic evidence. It takes about five minutes and
needs no network. Run it from the example folder of a source checkout:

```sh
uv sync --locked
cd examples/incident
```

The commands below start with `wheeltrace`. In a checkout, write `uv run --locked wheeltrace`.

## 1. See what was promised

A manifest lists the exact files a release should contain.

```console
$ cat wheeltrace.toml
schema = 1
project = "demo"
version = "1.0"
deadline_s = 300
expected = [
  "demo-1.0-cp313-cp313-macosx_11_0_arm64.whl",
  "demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl",
  "demo-1.0-cp313-cp313-win_amd64.whl",
  "demo-1.0.tar.gz",
]
$ wheeltrace validate --config wheeltrace.toml
...
```

## 2. Compare it with the evidence

`build.json` records what the build made. `registry-partial.json` records three looks at PyPI, the
last one 300 seconds after the start.

```console
$ wheeltrace check --config wheeltrace.toml --build build.json --registry registry-partial.json --save incident.json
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
$ echo $?
1
```

Read the result from the top. `GAP` means that the evidence establishes a problem. Exit code 1 says
the same to a script. The finding lists the missing files, and the next check says where to look.
WheelTrace does not claim to know why the upload stopped.

## 3. Ask why

```console
$ wheeltrace explain incident.json
demo 1.0 (synthetic evidence)
Result: GAP (exit 1)

1. UNSEEN_AT_DEADLINE (gap, publisher)
   What:       Promised items were built but not listed at the deadline.
               - demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl
               - demo-1.0-cp313-cp313-win_amd64.whl
               - demo-1.0.tar.gz
   Basis:      A usable observation at or after the deadline did not list them.
   Evidence:   registry observation 2, deadline 300 s
   Limit:      They may appear later. This does not establish a permanent failure.
   Next check: Read the upload job log for the first missing file and look for a rejection or an early exit. Compare with the release page before uploading anything again.

Timeline
       150 s  observation 1  first_listed: 1 file(s)

A listed file was available when observed. This does not show that it installs or works.
```

The timeline shows when each file was first seen. Every finding states its basis and its limit.

## 4. Replay it

The saved bundle holds the evidence and the policy, not the verdict. Replaying computes the verdict
again, on any machine and at any later time, and gives the same answer.

```console
$ wheeltrace replay incident.json
demo 1.0 (synthetic evidence)
Result: GAP (exit 1)
...
```

Add `--format json` for a program, or `--format markdown` for a comment.

## 5. Compare with a later look

The upload was resumed, and someone captured the registry again.

```console
$ wheeltrace diff registry-partial.json registry-complete.json
demo 1.0

Build
  unassessed (no_usable_evidence_before_and_after)

Registry
  newly observed: demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl
  newly observed: demo-1.0-cp313-cp313-win_amd64.whl
  newly observed: demo-1.0.tar.gz

Lock
  unassessed (no_usable_evidence_before_and_after)
$ echo $?
1
```

For `diff`, exit code 1 means that the two documents differ.

## 6. Share it safely

```console
$ wheeltrace export incident.json --redact --output share.json
wheeltrace: Withheld: project, version, filenames, digests, sizes, tags, requires_python, utc_times, registry_serials, skipped_count
wheeltrace: Replaced by tokens: 4 filenames, 0 digests, 0 sizes, 0 tags, 0 target ids
wheeltrace: Still visible: file counts per stage, 3 observation(s) with relative times, yanked flags, policy, reason codes, lock format and filters
wheeltrace: Still visible: which tokens are equal, and their relative alphabetical and size order
wheeltrace: The verdict of the shared bundle matches the original.
$ wheeltrace replay share.json
withheld 0 (synthetic evidence, redacted)
Result: GAP (exit 1)

Checks
  publisher     unseen       gap
  availability  absent       gap
  content       unassessed   neutral
  compatibility unassessed   neutral
  consumer      unassessed   neutral

Registry state as of observation 2, 300 s after the start.

Findings
  gap: UNSEEN_AT_DEADLINE
    Promised items were built but not listed at the deadline.
    - file-0002
    - file-0003
    - file-0004

Next check
  Read the upload job log for the first missing file and look for a rejection or an early exit. Compare with the release page before uploading anything again.

A listed file was available when observed. This does not show that it installs or works.
```

The copy gives the same result without your project name, filenames, digests or dates.

## With your own release

```sh
wheeltrace init --output wheeltrace.toml       # then edit it
wheeltrace inventory --config wheeltrace.toml --dist dist --output build.json
wheeltrace watch --config wheeltrace.toml --build build.json --online --save run.json
```

Next: [check a release](recipes/check-a-release.md), [run it in CI](recipes/ci.md), or [diagnose a
release you did not build](recipes/consumer.md).
