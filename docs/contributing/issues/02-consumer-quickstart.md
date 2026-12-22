# 2. Add a consumer example to the quickstart (beginner)

**Problem.** The quickstart shows publisher mode only. Users of a package may think that they need a
build manifest, or that a missing one means a failed build.

**Expected result.** A short section at the end of `docs/quickstart.md` runs one consumer check with
the example files and points to the line `publisher unassessed`. One sentence says that this is not
a statement about the build.

**Files to inspect.** `docs/quickstart.md`, `docs/recipes/consumer.md`,
`examples/incident/consumer.toml`, `scripts/docs_examples.py`

**Not part of this.** New example files, network access, changes in `src/`.

**Verify.** The documentation test runs the command and compares the output.

```sh
uv run --locked python scripts/docs_examples.py --update
uv run --locked pytest -q tests/docs
```

**Reviewer checklist.**

- [ ] The command is in a `console` block, so that the test runs it.
- [ ] The text does not say or suggest that a build failed.
- [ ] The section can be read in under a minute.
- [ ] It links to the recipe instead of repeating it.
