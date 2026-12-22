# 7. Adapters are registered in code, with no plugin loader

**Context.** More registries and lock formats will be requested. Loading code by name from a
configuration or from installed packages would let a project file or a dependency run code in a tool
that reads untrusted input.

**Decision.** Adapters implement small protocols and are listed in one tuple in
`application/check.py`. Each must pass the shared contract tests with real sanitized fixtures. A new
format needs two independent real use cases and a statement about compatibility.

**Rejected.** Entry points: flexible, but a wrong adapter can produce a false pass under this
project's name.

**Cost.** Users cannot add a private adapter without a fork.
