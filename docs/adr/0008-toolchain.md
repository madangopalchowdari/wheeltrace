# 8. Two run-time dependencies, standard packaging tools

**Decision.**

- Python 3.12 or later, because it is the oldest version in the planned support window.
- `packaging` for names, tags and specifiers. Own rules for those would be wrong sooner or later.
- `urllib3` for the one request. `urllib.request` follows redirects and reads proxies by default,
  and it has no separate limits for connecting and reading.
- `argparse`, `json`, `tomllib` and data classes from the standard library.
- `hatchling` to build and `uv` to manage the environment, with a `src` layout so that tests run on
  the installed package.
- Ruff, mypy in strict mode, pytest, Hypothesis and MkDocs for development.

**Rejected.** A validation library: strict validation with stable error codes and without echoing
input is under 200 lines here. A terminal library: plain text works in logs and screen readers.

**Cost.** Own validation code needs its own tests. The schemas are generated from the same patterns
and are tested against real output.
