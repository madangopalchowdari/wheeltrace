# Release checklist

**Current answer: do not release.** The items marked *owner* and *open* are not done.

## Owner decisions

- [x] *owner* Confirm the copyright holder in `LICENSE` and agree to MIT.
- [ ] *owner* Confirm the name. On 2026-12-22 `https://pypi.org/pypi/wheeltrace/json` returned 404,
  so the name appears to be free. That is not a reservation, and PyPI can refuse a similar name.
- [x] *owner* Create the public repository: <https://github.com/madangopalchowdari/wheeltrace>.
- [ ] *owner* Configure private vulnerability reporting and update `SECURITY.md`.
- [x] *owner* Name the release approver in `GOVERNANCE.md`. Confirmed on 2026-12-23. This names a
  person. It does not approve a release.
- [ ] *owner* Name a contact in `CODE_OF_CONDUCT.md`.
- [ ] *owner* Replace `OWNER` and the commit id in `examples/ci/github-actions.yml`.

## Quality

- [x] Acceptance cases, unit, property, contract, integration, command line and end-to-end tests
- [x] Coverage of at least 90% overall and 100% of the decision module, with branches
- [x] Clean installation of the wheel and the source distribution on macOS
- [x] Performance within the proposed budget on one machine
- [x] CI has passed on Linux, macOS and Windows
- [x] The [regression suites](https://github.com/madangopalchowdari/wheeltrace-regression) match
- [ ] *open* Privacy review by someone who did not write the code
- [ ] *open* A new user follows the quickstart in five minutes, and a contributor adds a fixture in
  fifteen
- [ ] *open* [Validation protocol](../validation-protocol.md), or a decision to release without it

## For each release

1. Update `src/wheeltrace/_version.py`, `release.toml` and `CHANGELOG.md`. State whether saved
   evidence can get another verdict.
2. Run the commands in `CONTRIBUTING.md`, then the live test.
3. Update [release evidence](evidence.md) with the real numbers.
4. Confirm that `tests/golden` is unchanged. For a new schema version, add new golden files.
5. Review the pinned actions and the dependency changes in `uv.lock`.
6. Commit, and wait for CI on that commit.

## Publishing

`docs/release/release-workflow.yml` is an inactive template. To activate it after the owner
decisions:

1. On PyPI, add a pending *Trusted Publisher* with the repository, the file name `release.yml` and
   the environment `pypi`. No token is created.
2. On GitHub, create the environment `pypi`, require a reviewer and limit it to the main branch.
3. Copy the template to `.github/workflows/release.yml`.
4. Start it by hand with the version number. It builds once, tests exactly these files on three
   systems, waits for approval, compares checksums, publishes, and then checks its own release with
   WheelTrace.

## If a release is defective

1. Yank it on PyPI and give a reason. Do not delete it.
2. Publish a corrected version with a new number. A used filename cannot be uploaded again.
3. Follow [incident response](../operations.md#incident-response-for-wheeltrace-itself).
