# Proposal: more lock formats

**Need.** Users of Poetry, PDM and hashed requirements files have the same problem as users of uv.

**Sketch.** One `LockReader` per format, with fixtures from real tool versions and the shared
contract tests.

**First question for each format.** Does it record which restrictions shaped the file list? If not,
the reader can confirm that a file is present, and every omission is inconclusive, as with
`pylock.toml`. That can still be useful.

| Format | To find out |
| --- | --- |
| `poetry.lock` | Lists files by name and hash. When are they filtered? How are other sources marked? |
| `pdm.lock` | Which strategies change the file list, and are they recorded? |
| `requirements.txt` with hashes | Has hashes but no filenames, so it needs digests from the registry |

**Compatibility.** A new adapter name in the evidence, no schema change. A new filter name needs an
entry in the documentation.

**Accept if** two independent projects provide sanitized locks and need the answer. **Real uses so
far:** none confirmed.
