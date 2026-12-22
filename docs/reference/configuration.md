# Configuration

`wheeltrace init --output wheeltrace.toml` writes an annotated example. `wheeltrace validate` checks
a file and names the first problem. Unknown fields are errors, so a typing mistake cannot silently
weaken a check. The JSON Schema is `src/wheeltrace/resources/schemas/config.schema.json`.

## Top level

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `schema` | integer | required | Format version. Always `1`. |
| `project` | string | required | Project name. Compared after normalization, so `My.Pkg` equals `my-pkg`. |
| `version` | string | required | Exact release. `1.0` and `1.0.0` are equal. |
| `expected` | list of strings | empty | Exact filenames you promise. |
| `deadline_s` | integer | `300` | Seconds after the start of the release. 0 to 2592000 (30 days). |
| `policy` | table | see below | How strict to be. |
| `targets` | list of tables | empty | Environments you promise to cover. |

At least one of `expected` and `targets` is required. Every expected file must be a valid wheel or
source distribution name for this project and version.

Write `expected` from your release plan. If you copy it from `dist/`, a build that never ran is
missing from both lists and nobody notices.

## `[policy]`

| Field | Values | Default | Meaning |
| --- | --- | --- | --- |
| `yanked` | `"fail"`, `"allow"` | `"fail"` | Whether a yanked file is a gap or only a note. |
| `lock` | `"scoped"`, `"all"` | `"scoped"` | `scoped` accepts exact files that the lock's own `requires-python` rules out. `all` accepts no omission. Neither accepts a missing target. |
| `verify_content` | boolean | `false` | Compare recorded SHA-256 digests and sizes. Nothing is downloaded. A missing digest is inconclusive. |

## `[[targets]]`

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string, required | A label for reports, such as `linux-x86_64-py313`. |
| `python` | string, required | `"3.13"`, or `"3.13.2"` when `Requires-Python` separates micro releases. |
| `platform` | string | A platform tag. See [platforms](platforms.md). |
| `free_threaded` | boolean | `true` for a free-threaded CPython build. Needs `platform`. |
| `tags` | list of strings | The complete list of accepted tags, instead of `platform`. |
| `tags_file` | string | A text file with one tag per line, below the manifest's folder, instead of `platform`. |

Record the tags of a real interpreter by running this on the target system:

```sh
python -c "from packaging.tags import sys_tags; print(*sys_tags(), sep='\n')" > target.tags
```

## Not configurable

There is no user-level configuration file. The only environment variable that is read is `NO_COLOR`.
The registry address cannot be changed.
