# Python API

The public API is what `wheeltrace.__all__` lists. The functions have no side effects: they read no
files, contact no network, read no clock and never exit the process. The package has type
information (`py.typed`).

```python
from pathlib import Path

from wheeltrace import EvidenceError, evaluate, explain, load_bundle, render

try:
    bundle = load_bundle(Path("run.json").read_bytes())
except EvidenceError as error:
    raise SystemExit(f"cannot read the evidence: {error}")

report = evaluate(bundle)
print(render(report, "markdown"))
print(explain(report))
print(report.outcome, report.exit_code, report.missing)
```

| Name | Purpose |
| --- | --- |
| `load_bundle(data: bytes) -> EvidenceBundle` | Decode and validate a full bundle or a compact document. |
| `evaluate(bundle) -> Report` | Decide. The same bundle always gives an equal report. |
| `compare(before, after) -> Diff` | Compare two bundles of one release. |
| `render(result, format="text") -> str` | Render a report, a diff or a compact decision. |
| `explain(report, format="text") -> str` | Render findings with basis, limit, next check and timeline. |
| `Format` | `text`, `json`, `markdown`. Plain strings work too. |
| `EvidenceBundle`, `Report`, `Diff` | Immutable data classes. |
| `EvidenceError` | A `ValueError` with `code`, `path` and `hint`. Its text is safe to print. |
| `__version__` | The package version. |

Everything else can change without notice, including the modules behind these names.
