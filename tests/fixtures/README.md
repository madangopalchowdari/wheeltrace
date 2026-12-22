# Fixture provenance

`locks/` holds sanitized output of real tools, made by `scripts/make_lock_fixtures.py` on
2026-12-22. Each file came from resolving one public package (and `idna` or a parent) with the
tool and version in its name, on macOS with Python 3.12. The package was renamed to `demo-pkg`,
and URLs and digests were replaced. Keys, tags, revisions and filtering are what the tool wrote.
Files without a tool version in the name came from uv 0.13.13 or, for pip, from pip 26.3.

| File | Setting that shaped it |
| --- | --- |
| `cutoff*.uv.lock` | `exclude-newer`, `exclude-newer-package`, a relative span |
| `environments.uv.lock` | `tool.uv.environments` limited to macOS |
| `marker-direct.uv.lock` | the package itself has a `sys_platform` marker |
| `marker-ancestor.uv.lock` | only its parent has a marker, and wheels are still dropped |
| `marker-elsewhere.uv.lock` | reachable both with and without a marker, so nothing is dropped |
| `python-312-only.uv.lock` | `requires-python = ">=3.12,<3.13"` |
| `conflicts.uv.lock` | two extras pin different versions |
| `uv-export*.pylock.toml` | `uv export --format pylock.toml` of the locks above |
| `uv-pip-compile.pylock.toml` | platform-specific, yet it records no such limit |
| `pip-lock.pylock.toml` | `pip lock`, which keeps one wheel by design |

Expected results live in the tests, never beside the fixtures. No customer lock belongs here.
