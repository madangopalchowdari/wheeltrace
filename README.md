# WheelTrace

WheelTrace shows which files of a Python release were promised, built, listed on PyPI by a deadline,
and captured by a downstream lock, and it saves that evidence so anyone can replay it.

> **Status: unreleased release candidate.** No package is published. Install from source.

## Why

A release upload can stop halfway. PyPI then shows a valid release with some files missing, and
anyone who runs `uv lock` in that window saves the incomplete list. Later the upload finishes, but
the lock does not change. Two people now see the same symptom, a source build or a failed install,
and need different actions.

WheelTrace tells them apart.

**The upload stopped.** Four files were built, and one was listed after five minutes.

```console
$ wheeltrace check --config wheeltrace.toml --build build.json --registry registry-partial.json
demo 1.0 (synthetic evidence)
Result: GAP (exit 1)
...
Findings
  gap: UNSEEN_AT_DEADLINE
    Promised items were built but not listed at the deadline.
    - demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl
    - demo-1.0-cp313-cp313-win_amd64.whl
    - demo-1.0.tar.gz

Next check
  Read the upload job log for the first missing file and look for a rejection or an early exit. Compare with the release page before uploading anything again.
...
```

**The upload finished, but the lock is stale.** The registry has every file, and the lock has one.

```console
$ wheeltrace check --config wheeltrace.toml --build build.json --registry registry-complete.json --lock uv.lock
demo 1.0 (synthetic evidence)
Result: GAP (exit 1)
...
Findings
  gap: LOCK_GAP
    The lock omits listed items that nothing in its recorded scope explains.
    - demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl
    - demo-1.0-cp313-cp313-win_amd64.whl
    - demo-1.0.tar.gz

Next check
  Compare the lock's date with the upload times. If the lock predates the last upload, and no filter is intended, a targeted relock of this one package may help.
...
```

## Try it

You need [uv](https://docs.astral.sh/uv/) and Python 3.12 or later. The demo is offline.

```sh
git clone https://github.com/madangopalchowdari/wheeltrace.git
cd wheeltrace
uv sync --locked
uv run --locked wheeltrace demo
```

To install a distribution that you built yourself:

```sh
uv build
uv tool install dist/wheeltrace-0.1.0rc1-py3-none-any.whl
```

Future, not available yet: `uv tool install wheeltrace` or `pip install wheeltrace`. The name is not
registered, so a package with that name would not be this project.

## Use it

| You are | Start here |
| --- | --- |
| New, with five minutes | [Quickstart](docs/quickstart.md) |
| Releasing a package | [Check a release](docs/recipes/check-a-release.md) and [CI](docs/recipes/ci.md) |
| Using a package and missing a wheel | [Diagnose without build access](docs/recipes/consumer.md) |
| Looking up a result | [Finding codes](docs/reference/codes.md) and [outcomes](docs/reference/outcomes.md) |

Exit codes: 0 when every requested check passes, 1 for an established gap, 2 when the evidence is
inconclusive or the command is wrong, 130 when interrupted. A failed lookup is never reported as a
missing file, and missing evidence never passes.

## Supported systems

| | Supported by design | Actually tested so far |
| --- | --- | --- |
| Python | CPython 3.12 and later | 3.12 to 3.15, see [compatibility](docs/reference/compatibility.md) |
| Systems | Linux, macOS, Windows | macOS on Apple silicon only. CI is written but has not run |
| Registry | public PyPI | same |
| Locks | `uv.lock` revisions 0, 2, 3 and 5, `pylock.toml` 1.0 | same |

## Limits

- It compares records. It does not download, install or run any artifact, so `listed` and
  `compatible` do not mean that an install works.
- It cannot reconstruct the past. PyPI shows the present, so evidence of a partial upload exists
  only if someone captured it at the time.
- It does not know why an upload stopped. It names the next thing to look at.
- `pylock.toml` does not record enough scope to prove that a missing file is a mistake. Such
  omissions are reported as inconclusive. [Details](docs/reference/locks.md).
- Private indexes, other lock formats and interpreters other than CPython are not supported.

## Privacy

There is no telemetry and no cache. Only `capture` and `watch` use the network, only with
`--online`, and only to `https://pypi.org`. That request contains the project name and version.
Saved bundles name your project and files. `wheeltrace export --redact` replaces names, versions,
digests, sizes, tags and dates, and refuses to write if the result would change. [What stays
visible](docs/reference/redaction.md).

## Alternatives

Use another tool if it answers your question. To list every dependency in a lock that lacks a wheel
for your platforms, use [wheelgap](https://pypi.org/project/wheelgap/). To check metadata before an
upload, use [Twine](https://twine.readthedocs.io/). WheelTrace adds the promise, the deadline, the
timeline and the replayable record. [Comparison with commands and output](docs/comparison.md).

## Contribute

Start with [CONTRIBUTING.md](CONTRIBUTING.md). Four prepared tasks, two of them for beginners, are
in [docs/contributing/issues](docs/contributing/issues/README.md). Reports of real incidents help
most, and [this recipe](docs/recipes/report-an-issue.md) shows how to file one without private data.

## License

MIT is proposed. The copyright holder is not confirmed yet, which blocks a release. See
[LICENSE](LICENSE).
