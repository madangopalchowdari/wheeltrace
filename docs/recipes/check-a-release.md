# Check a release

You publish a package and want to know that every promised file arrived.

## 1. Write the promise

```sh
wheeltrace init --output wheeltrace.toml
wheeltrace validate --config wheeltrace.toml
```

List the filenames by hand or from your build matrix. Do not generate the list from `dist/`.

## 2. Record what you built

Run this after the build and before the upload, on the directory that you upload:

```console
$ wheeltrace inventory --config wheeltrace.toml --dist dist --output inventory.json
wheeltrace: inventory complete: 4 file(s)
```

The command records names, sizes and SHA-256 digests. Files that do not look like distributions are
skipped. If a file changes while it is read, the inventory is `partial`, and a partial inventory
never proves that a file is missing.

## 3. Upload, then watch

```sh
wheeltrace watch --config wheeltrace.toml --build inventory.json --online \
  --release-started 2026-01-31T09:30:00Z --save run.json
```

`watch` looks every 15 seconds and stops as soon as everything is listed, or after one last lookup
at the deadline. `--release-started` makes the deadline count from the upload and not from the first
lookup.

| Result | Meaning | Next step |
| --- | --- | --- |
| exit 0 | All promised files were listed. | Keep `run.json` with the release records. |
| exit 1, `BUILD_GAP` | A file was never built. | Fix the build. The upload cannot help. |
| exit 1, `UNSEEN_AT_DEADLINE` | Built, but not listed in time. | Read the upload log for that file. |
| exit 2 | Not enough evidence. | Read the reason, then capture again. |

## 4. After a fix

Check again and keep both records. `wheeltrace diff before.json after.json` shows what changed.

PyPI does not accept a new file under a filename that was used before. If a wrong file was
published, yank the release and publish a new version.

## Optional: compare content

Set `verify_content = true` under `[policy]`. PyPI's recorded digests are compared with those in the
inventory, which detects a file that was rebuilt between the inventory and the upload.
