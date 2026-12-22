# 3. Strict, versioned documents that stay readable

**Context.** Evidence may be read years later or by another version. A reader that skips fields it
does not know can miss one that changes the decision.

**Decision.** Every document names its schema and major version. Readers reject unknown versions,
unknown fields, duplicate keys and values out of range. Version 1 stays readable. Files in
`tests/golden` were written by the first release and are never regenerated. Migration happens in
memory and never changes the user's file.

**Rejected.** Ignoring unknown fields for forward compatibility: it is convenient and can produce a
false pass.

**Cost.** Any new field in evidence makes new files unreadable for old versions. Reports are
different: they are output, so fields can be added.
