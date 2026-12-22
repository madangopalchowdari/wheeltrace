# Lock files

WheelTrace reads locks and never writes them. The file name selects the reader: `uv.lock`,
`pylock.toml` or `pylock.NAME.toml`.

## `uv.lock`

| Lock version | Revision | Written by | Result |
| --- | --- | --- | --- |
| 1 | none | uv 0.5.31 | read |
| 1 | 2 | uv 0.6.17 and 0.8.0 | read |
| 1 | 3 | uv 0.8.24 and 0.12.0 | read |
| 1 | 5 | uv 0.13.13 | read |
| 1 | 1, 4 | not seen in any tested uv release | declined |
| 1 | higher | | declined |
| other | any | | declined |

These are the versions that were tested, not a claim about every version between them. A reader for
an untested revision could misread a new filter and call an intended omission a gap.

### What can explain a missing file

| Recorded in the lock | Effect in uv | WheelTrace |
| --- | --- | --- |
| `requires-python` | drops wheels outside the range, at both ends | evaluated. The file is `excluded` |
| `exclude-newer` and its per-package form | hides files uploaded later | `upload_cutoff`, inconclusive |
| `environments` | drops wheels for other platforms | `environments`, inconclusive |
| a marker on the package or on every path to it | drops wheels for other platforms | `dependency_markers`, inconclusive |
| resolution forks for this package | may split records | `fork_markers`, inconclusive |
| `conflicts` | may select per extra | `conflicts`, inconclusive |
| an option that is not known | unknown | `unrecognized_option`, inconclusive |

uv drops wheels even if only a *parent* of the package has a marker. That was found by experiment
with uv 0.13.13, and `marker-ancestor.uv.lock` in the fixtures preserves it.

Not recorded in the lock at all: when it was resolved, and settings such as `no-binary-package`.
This is why `LOCK_GAP` says that nothing in the *recorded* scope explains the omission.

## `pylock.toml`

Lock version 1.0 is read. Presence of a file is reliable, so `covered` works. A missing file is
always inconclusive, with the reason `unrecorded_scope`, because the format does not say how files
were chosen:

- `uv export` keeps all files of the lock, and `uv pip compile` keeps those for one platform. Both
  write `created-by = "uv"` and no setting that tells them apart.
- `pip lock` keeps one wheel by design.

## Declined

| Reason code | Meaning |
| --- | --- |
| `malformed_lock` | not valid TOML, or a field has the wrong type |
| `lock_too_large` | over 64 MiB |
| `unsupported_lock_revision` | see the table above |
| `unknown_lock_field` | a field that this reader does not know |
| `package_not_locked` | the project is not in the lock |
| `other_version_locked` | only another version is locked |
| `version_not_recorded` | the entry has no version, for example a dynamic one |
| `multiple_records` | more than one entry matches |
| `unsupported_source` | not from public PyPI: another index, a mirror, Git, a URL or a path |
| `identity_conflict`, `duplicate_file` | filenames disagree with the entry or repeat |
| `bad_file_url`, `unsafe_filename`, `malformed_filename` | a URL or name that cannot be used safely |

A declined lock gives `LOCK_UNSUPPORTED` and exit 2. The other checks still run.
