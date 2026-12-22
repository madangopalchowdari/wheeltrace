# 2. Three outcomes with separate exit codes

**Context.** A check that returns only success or failure must hide uncertainty on one side. A
network error then looks like a missing file or, worse, like a complete release.

**Decision.** Every check is `pass`, `gap`, `inconclusive` or `neutral`. Exit codes: 0, 1, 2. An
inconclusive check outweighs a gap in the exit code, and the report keeps the gap. Usage errors also
give 2, because in both cases there is no result to rely on. An interruption gives 130.

**Rejected.** Letting a gap outweigh uncertainty: a script could then read 1 as a complete
assessment. A separate code for usage errors: the compact contract assigns 2, and stderr plus the
JSON document tell the cases apart.

**Cost.** Users must learn that 2 is not a pass. The advisory mode of the CI example makes the
choice to continue explicit.
