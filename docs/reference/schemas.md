# Schemas

Each document names its schema and version. The schemas are JSON Schema 2020-12 files inside the
package, under `wheeltrace/resources/schemas/`.

| `schema` | Written by | Schema file |
| --- | --- | --- |
| `wheeltrace.inventory` | `inventory` | `inventory.schema.json` |
| `wheeltrace.registry` | `capture` | `registry.schema.json` |
| `wheeltrace.evidence` | `check --save`, `watch --save`, `export` | `evidence.schema.json` |
| `wheeltrace.report` | `--format json` of `check`, `watch`, `replay` | `report.schema.json` |
| none, `"v": 1` | you, by hand | `compact.schema.json` |
| none, `schema = 1` | `init` or you | `config.schema.json` |

Small results have a schema name but no schema file: `wheeltrace.explanation`, `wheeltrace.diff`,
`wheeltrace.validation`, `wheeltrace.doctor`, `wheeltrace.demo` and `wheeltrace.error`.

```sh
python - <<'EOF'
from importlib.resources import files
print((files("wheeltrace.resources") / "schemas" / "evidence.schema.json").read_text())
EOF
```

A schema checks structure. The reader also enforces rules that JSON Schema cannot express, such as
unique filenames, increasing observation times, and one release per document. A document that passes
the schema can still be rejected.

## Limits

| Limit | Value |
| --- | --- |
| Evidence document | 64 MiB |
| Files in one list | 100000 |
| Observations | 10000 |
| Manifest | 4 MiB |
| Registry response | 32 MiB |
| Lock | 64 MiB |

## Encoding

Output is UTF-8 with LF line endings, one JSON document on one line, in a fixed key order. The same
evidence always produces the same bytes. Duplicate keys, `NaN` and `Infinity` are rejected.
