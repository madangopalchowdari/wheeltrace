# Redaction

`wheeltrace export BUNDLE --redact` writes a copy for sharing. `--preview` shows what would be
withheld and writes nothing.

| Original | In the copy |
| --- | --- |
| Project and version | `withheld`, `0` |
| Filenames | `file-0001`, in alphabetical order of the originals |
| Target ids and tags | `target-0001`, `tag-0001` |
| Digests | `digest-0001` |
| Sizes | their rank: 1, 2, 3 |
| `Requires-Python` | an artificial expression with the same answers for the declared targets |
| Dates and registry serials | removed. Offsets in milliseconds stay |
| Tool version | kept |

Equal values get equal tokens within one bundle, so a mismatch stays a mismatch. The mapping exists
only in memory. It is not written anywhere, and another export can number things differently.

## What stays visible

- how many files each record has, and which records share a file
- the relative alphabetical order of names and the relative order of sizes
- wheel or source distribution, yanked or not
- relative times, attempts, failure reason codes
- policy, deadline, target Python versions
- lock format, revision and the names of its filters

Someone who already suspects which release this is could confirm it from the counts and times. If
the existence of the release is itself secret, do not share the bundle.

## The export can refuse

Before writing, the exporter reads the copy back, evaluates it, and compares every state, finding
and event with the original. It also searches the copy for the original names. If either test fails,
it writes nothing and prints `verdict_would_change` or `identifier_remains`.

Three checks lose their meaning in a copy, and the copy says so: comparing a digest with a real
file, reading what a tag means, and spotting filenames that differ only in spelling.
