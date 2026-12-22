# Operations

## Network behaviour

| | |
| --- | --- |
| Address | `https://pypi.org/pypi/{project}/{version}/json`. No other host and no artifact is requested. |
| Sent | Project, version, and a User-Agent with the WheelTrace version. No account, no token. |
| When | Only `capture` and `watch`, and only with `--online`. |
| Redirects | Refused. |
| Environment | Proxy variables, `.netrc` and pip or uv settings are ignored. |
| Certificates | From the operating system. Verification cannot be disabled. |
| Lookup limit | `--timeout`, 20 seconds by default, including retries, body and waiting. |
| Response limit | 32 MiB. |
| Retries | At most 3 attempts with growing, randomized pauses. Within `watch`, only the last lookup retries. |
| `Retry-After` | Respected if it fits the time limit. |
| Repeated lookups | Use the `ETag`, so an unchanged release costs PyPI little. |

## Storage

There is no cache, log file, home directory data or telemetry. WheelTrace writes only the paths that
you name with `--output` and `--save`. Files are created with access for the owner only on Linux and
macOS. On Windows they inherit the permissions of the folder. Existing files are kept unless you add
`--force`.

**Retention** is your decision. A bundle is small, usually a few kilobytes per file and observation.
Keep the bundle of a release as long as you support the release. Delete it like any other file.

**Cleanup:** delete the files that you named, and any `.wheeltrace-*.tmp` left by a killed process.

## Failure and recovery

| Event | Effect | Recovery |
| --- | --- | --- |
| A lookup fails | Recorded with a reason. Earlier observations stand. | Nothing, or capture again. |
| Ctrl+C | Exit 130. `watch --save` writes what it has. | Replay it or start again. |
| Process killed | No partial output under your file name. | Start again. |
| Offline | Everything except `capture` and `watch` works. | Capture elsewhere and copy the file. |
| Disk full | `write_failed`, no partial output. | Free space and repeat. |

WheelTrace never fills a gap in the evidence with older evidence. If a capture failed, use a new
one. To judge an old snapshot, name it explicitly with `--registry`.

## Versions

WheelTrace follows PEP 440 and, from 1.0 on, semantic versioning for the command line, the Python
API and the meaning of codes. Schemas have their own version numbers. See
[compatibility](reference/compatibility.md).

- **Changing a schema.** A change that an old reader would misjudge needs a new major schema
  version. The reader for the old version stays, and the `tests/golden` files stay unchanged.
- **Migration.** Reading an old document converts it in memory. The original file is never
  rewritten.
- **Deprecation.** An option or function is marked in the changelog and in its help for at least one
  minor release before it is removed.
- **Python.** Versions that no longer receive security fixes are dropped in a minor release.

## Maintenance tasks

| When | Task |
| --- | --- |
| Each new uv release that changes the lock revision | Add a fixture and tests before extending the reader. |
| Each new Python version | Add it to CI and test the tag profiles. |
| Monthly | Update `uv.lock`, review pinned actions, and run the live test. |
| Before a release | [Release checklist](release/checklist.md). |

The live test is not part of the normal suite. It makes a few requests to PyPI:

```sh
WHEELTRACE_LIVE=1 uv run --locked pytest -q -m live
```

## Incident response for WheelTrace itself

1. **A wrong pass** is the most serious defect. Reproduce it with a minimal bundle and add a failing
   test.
2. Decide whether published versions give wrong results. If they do, yank them on PyPI with a
   reason. Yanking keeps exact pins working and stops new installs.
3. Fix it and publish a **new version**. Never delete a release or reuse a version number. PyPI does
   not accept a used filename again.
4. State in the changelog which versions and which evidence are affected. Saved bundles do not need
   repair. Replaying them with the fixed version gives the right verdict.

**Rollback** for users: install the previous version, for example `wheeltrace==0.1.0`. Evidence with
the same schema version remains readable in both directions.
