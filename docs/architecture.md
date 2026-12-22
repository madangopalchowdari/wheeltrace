# Architecture

## Shape

```text
 cli.py                parse arguments, read and write files, choose the exit code
   |
 application/          one module per use case: check, watch, replay, export, demo, doctor
   |        \
 adapters/   formats/  outside world: directories, PyPI, locks  |  documents: read, validate, write
   |        /
 domain/               models, verdicts, comparison, compatibility, finding texts
   |
 reports/              text, JSON and Markdown views of a finished report
```

In words: the command line calls a use case. A use case asks adapters for evidence and formats for
documents, passes plain immutable values to the domain, and hands the result to a renderer.

`domain/` does not read files, contact a network or read a clock. It imports nothing from the other
layers. `tests/unit/test_architecture.py` checks these import rules.

## Flow of `wheeltrace check`

1. `formats/manifests.py` validates the manifest and builds target tag sets.
2. `formats/bundles.py` validates the saved inventory and snapshot.
3. A lock reader from `adapters/` interprets the lock without changing it.
4. `application/check.py` assembles one `EvidenceBundle`. It is the only input to a verdict.
5. `domain/verdicts.py` returns a `Report`.
6. `reports/` renders it. Text from files is escaped here, once, for the output format.

## The decision engine

A promised file and a target are both a *need*. For each stage, the engine works out which files
meet the need. An exact file is met by its own name. A target is met by any compatible wheel. After
that step, one set of rules covers files, targets and the compact teaching format.

The order of rules matters and follows the compact contract: contradictions first, then build gaps,
then the deadline, then the lock. [Compact format](reference/compact.md) has the table.

## Trust boundaries

| Input | Trusted for | Controls |
| --- | --- | --- |
| Manifest | the promise and the policy | schema, size limit, `tags_file` must stay below its folder |
| Build directory | file names and bytes | regular files only, no symlinks, recheck for changes while hashing |
| PyPI response | what PyPI listed | TLS, one fixed host, no redirects, size and time limits, field validation |
| Lock file | what the lock states | known revisions and fields only, everything else is declined |
| Saved evidence from others | nothing beyond its structure | strict schema, limits on size, depth and counts |
| Environment | nothing | proxies, `.netrc` and index settings are ignored. Only `NO_COLOR` is read |

Names from any of these can be hostile. They must match a narrow pattern when read, and they are
escaped when rendered. Diagnostics print a reason code and a field path, never the rejected value.

## Extending it

**A lock format.** Implement `LockReader` from `adapters/protocols.py`: `read` returns
`LockEvidence` and never raises for bad input, and `excluded` names files that the recorded Python
range rules out. Register it in `LOCK_READERS` in `application/check.py`. Add real sanitized
fixtures and add the reader to `tests/contract/test_locks.py`. Name every restriction that you do
not evaluate as a filter. That turns an omission into an inconclusive result, not a false gap.

**A registry.** Implement `RegistrySource`. A failure is an observation with a reason, not an
exception.

There is no plugin loader. A manifest or an installed package cannot add code to a run. [ADR
7](adr/0007-explicit-adapters.md) explains why.

## Decisions

The reasons for these choices are in [docs/adr](adr/README.md).
