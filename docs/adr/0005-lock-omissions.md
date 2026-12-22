# 5. A lock omission is a gap only if nothing recorded explains it

**Context.** Real locks omit files for good reasons. Experiments with uv showed that it drops wheels
because of the Python range, `environments`, an upload cutoff, and markers on the package or only on
its parent. For `pylock.toml`, neither `uv export`, `uv pip compile` nor `pip lock` records how
files were chosen.

**Decision.**

- The default policy is `scoped`. The Python range is evaluated, because it decides reliably for
  each wheel.
- Every other restriction is a named filter. An omission together with a filter is inconclusive.
- Only revisions of `uv.lock` that were seen in real output are read: none, 2, 3 and 5.
- In `pylock.toml`, an omission is always inconclusive. Presence is still useful.
- A declared target is never excused. The user said that it matters.

**Rejected.** Evaluating markers and environments: it repeats a part of the resolver, and an error
there would create false gaps or false passes. Accepting unknown revisions with a warning: warnings
are not read.

**Cost.** Many real projects with markers get "inconclusive" and must decide themselves. Each new uv
revision needs a small release.
