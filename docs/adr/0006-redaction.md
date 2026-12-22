# 6. Redacted copies must reproduce the verdict

**Context.** The people who can help usually must not see the project's names. Blacking out fields
often destroys the relation that explains the problem.

**Decision.** Export replaces each identifying value with a token. Equal values get equal tokens.
Order is kept, so that lists have the same order. The mapping stays in memory. Before writing, the
exporter reads its own output, evaluates it, compares states, findings and timeline, and searches
for original names. If anything differs, it writes nothing. Readers accept only tokens in a document
that says it is redacted.

There is no unredacted export command. The saved bundle is a file, and its owner can copy it. The
documentation warns about that.

**Rejected.** Salted hashes instead of numbers: filenames can be guessed, so a hash can be tested.
Removing times entirely: the relative time is often the finding.

**Cost.** Counts and relative times stay visible and can confirm a suspicion. The exporter says so
each time.
