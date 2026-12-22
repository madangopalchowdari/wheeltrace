# Troubleshooting

Start with `wheeltrace explain run.json`. It names the finding, its basis and one next check.
`wheeltrace explain --code CODE` explains a code without a bundle.

## The result is inconclusive

Exit 2 means that WheelTrace will not guess. The finding tells you which record is the problem.

| Finding | Usual cause | What helps |
| --- | --- | --- |
| `REGISTRY_MISSING`, `BUILD_MISSING` | An option was left out. | Capture the record and pass it. |
| `PENDING` | The last lookup was before the deadline. | Look again after it, or state `--release-started`. |
| `DEADLINE_UNOBSERVED` | The lookups at the deadline failed or were served from an old cache. | Capture again. |
| `REGISTRY_UNUSABLE` | No lookup worked. | Read the reason code below. |
| `BUILD_INCOMPLETE` | Files changed during the inventory. | Run it after the build has ended. |
| `LISTED_NOT_BUILT` | The inventory comes from another run or directory. | Use the inventory of the job that uploaded. |
| `LOCK_FILTER_UNDECIDED` | A lock setting could explain the omission. | [Lock filters](recipes/lock-filters.md). |
| `LOCK_UNSUPPORTED` | Unknown lock revision, field or source. | [Lock files](reference/locks.md). |
| `CONTENT_UNVERIFIED` | A digest is missing. | Take the inventory without `--no-hash`. |

## Lookups fail

| Reason | What to do |
| --- | --- |
| `throttled` | Wait. Increase `--interval` and do not start several watches. |
| `timeout` | Increase `--timeout`, and check the connection. |
| `dns_error`, `connection_failed` | The network blocks pypi.org. WheelTrace ignores proxy settings on purpose, so it does not work behind a mandatory proxy. Capture on another machine and copy the snapshot. |
| `tls_error` | The system's certificates or clock are wrong, or a device intercepts TLS. There is no option to skip verification. |
| `redirect_refused`, `unexpected_status` | PyPI changed or something answers in its place. Do not trust the network until this is clear. |
| `malformed_response`, `identity_conflict` | The response does not describe this release consistently. If it persists, open an issue with the code. |

## The snapshot looks unreliable

PyPI is served through caches. If a response has an older serial than an earlier one, or files are
gone without a newer serial, WheelTrace keeps it in the timeline but does not use it
(`OBSERVATION_DISCOUNTED`). Capture again some minutes later. PyPI allows caches to keep a release
response for up to 15 minutes, and its responses do not always say how old they are. WheelTrace
cannot detect an old first response.

## A file is listed, but the check says it is missing

Names are compared exactly. `Demo-1.0.tar.gz` and `demo-1.0.tar.gz` are two names. The finding
`NAME_VARIANT` points to such a pair. Copy the name from the build output into the manifest.

## The target is undecided or uncovered, but the install works

- `TARGET_UNDECIDED`: `Requires-Python` separates micro releases. Write `python = "3.13.2"`.
- `TARGET_UNCOVERED`: the platform in the manifest may be older than the real one. Record the real
  tags as described under [configuration](reference/configuration.md#targets).

## The interpreter is wrong

`wheeltrace doctor` prints the Python version it runs with. It does not have to match your targets,
because the tags of the running interpreter are never used.

## Is a relock the answer?

Only for `LOCK_GAP`, and only after two checks: every file is listed, and no filter is intended. A
relock during an unfinished upload saves the next incomplete list. Never delete a lock to fix this,
because that also changes the versions of everything else.

## A command was interrupted

Exit 130. `watch --save` keeps the observations made so far. No other command leaves a partial file,
because output is written under a temporary name first. If a process was killed, a file named
`.wheeltrace-*.tmp` can remain. It is safe to delete.
