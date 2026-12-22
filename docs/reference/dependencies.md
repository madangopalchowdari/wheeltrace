# Dependencies

Checked on 2026-12-22 against the metadata of the locked versions.

## At run time

| Package | Range | Locked | License | Why |
| --- | --- | --- | --- | --- |
| [packaging](https://packaging.pypa.io/) | `>=26.1` | 26.4 | Apache-2.0 OR BSD-2-Clause | The reference implementation of wheel names, tags, versions and specifiers. 26.1 is the first version that knows the `abi3t` tag. With an older one, such a wheel would be reported as unusable. |
| [urllib3](https://urllib3.readthedocs.io/) | `>=2.5,<3` | 2.8.1 | MIT | Separate connect and read limits, streaming with a size limit, and control over redirects and proxies. The standard library offers no simple way to get all of these. |

Neither has further required dependencies. TLS certificates come from the operating system through
Python's `ssl` module.

Both licenses allow use from an MIT-licensed project. WheelTrace does not copy their code.

## For development

| Group | Packages | License |
| --- | --- | --- |
| test | pytest, pytest-cov, jsonschema | MIT |
| test | hypothesis | MPL-2.0, not distributed with WheelTrace |
| lint | ruff, mypy | MIT |
| docs | mkdocs | BSD-2-Clause |
| release | build | MIT |
| release | twine | Apache-2.0 |

`uv.lock` fixes every version. A new run-time dependency needs a decision record.
