# Compact format

The compact format is a small, permanent format for teaching and regression tests. It is always
synthetic. It never carries real evidence.

```json
{"v":1,"origin":"synthetic","expected":["A","B","C","D","E"],"built":["A","B","C","D","E"],"registry":["A"],"lock":["A"],"lock_policy":"all","elapsed_s":300,"deadline_s":300}
```

`wheeltrace replay fixtures/late.json --format json` prints exactly this line and exits with 1:

```json
{"publisher":"unseen","missing":["B","C","D","E"],"consumer":"deferred"}
```

## Fields

| Field | Rule |
| --- | --- |
| `v` | the integer 1 |
| `origin` | `"synthetic"` |
| `expected` | at least one id |
| `built`, `registry` | ids, may be empty |
| `lock`, `lock_policy` | both or neither. The policy is `"all"` |
| `elapsed_s`, `deadline_s` | whole numbers, zero or more |

An id matches `^[A-Z][A-Z0-9_]{0,63}$`. Duplicates and extra fields are errors.

## Decision table

The first matching row applies.

| Condition | Publisher | Missing | Consumer | Exit |
| --- | --- | --- | --- | --- |
| Invalid document, a promised id listed but not built, or a locked id not listed | `unknown` | none | `unknown` | 2 |
| A promised id was not built | `build_gap` | expected minus built | `deferred` | 1 |
| A promised id is not listed before the deadline | `pending` | expected minus registry | `deferred` | 2 |
| The same at or after the deadline | `unseen` | expected minus registry | `deferred` | 1 |
| All listed, no lock given | `listed` | none | `unassessed` | 0 |
| All listed, the lock lacks a promised id | `listed` | none | `lock_gap` | 1 |
| All listed, all locked | `listed` | none | `covered` | 0 |

Full bundles run through the same engine. When a full report has an equivalent compact decision, the
JSON report carries it in `compact`. Otherwise `compact` is `null`.
