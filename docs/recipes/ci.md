# Run a check in CI

`examples/ci/run_check.py` wraps one check. It runs WheelTrace, keeps its exit code, writes a
redacted report to the job summary, and fills one folder with files that are safe to upload.
`examples/ci/github-actions.yml` is a complete GitHub Actions workflow that uses it.

## Try it on your computer

The script does the same without GitHub. From the root of a checkout:

```sh
uv run --locked python examples/ci/run_check.py --share share -- \
  check --config examples/incident/wheeltrace.toml \
  --build examples/incident/build.json \
  --registry examples/incident/registry-partial.json
echo $?
```

It prints the redacted report and exits with 1. The folder `share` then holds
`evidence.redacted.json` and `report.md`. The original evidence was in a temporary folder and is
gone. Remove `share` before the next run, because the script refuses to mix two runs.

## Required and advisory checks

| | Required, the default | Advisory, `--advisory` |
| --- | --- | --- |
| pass | 0 | 0 |
| gap | 1 | 0, and the summary says `WheelTrace exit code: 1` |
| inconclusive | 2 | 0, and the summary says `WheelTrace exit code: 2` |

Start with advisory mode while you tune the deadline. In required mode an unknown result fails the
job. Do not turn code 2 into a pass, because then a network failure would look like a complete
release.

## Safe use

- Record the inventory in the job that builds, before the upload, and pass it on as an artifact.
- Upload only the `--share` folder. Do not upload `run.json`, locks or environment dumps from a
  private project.
- The check needs no secret and no write permission. Do not run it in the publishing job.
- Pin actions to full commit ids, as the example does, and review them before you update.
- Pass inputs through `env`, not inside `run` text.

## Other CI systems

The script needs Python and an installed WheelTrace. Without it, use the exit code of `wheeltrace
check` directly, and run the export in a step that also runs after a failure.
