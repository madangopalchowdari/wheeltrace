# 1. Save evidence and policy, compute the verdict

**Context.** People argue about release incidents after the state of PyPI has changed. A saved
"failed" cannot be checked. A saved record of what was seen can.

**Decision.** A bundle contains the promise, the policy and the observations. The verdict is
computed by a function without side effects and is never read back from a file. Reports are output
only.

The engine turns each promised file and each target into a *need*, and asks for each stage which
files meet it. The same rules then serve exact files, targets and the compact format.

**Rejected.** Storing the verdict next to the evidence: the two could disagree. Separate engines for
files and targets: two sets of rules drift apart.

**Cost.** A corrected rule can change the verdict of an old bundle. The changelog must say so.
