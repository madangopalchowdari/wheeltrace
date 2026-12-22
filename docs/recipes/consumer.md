# Diagnose a release that you did not build

An install builds from source on one platform, or fails there. You have no access to the
maintainer's build. This recipe tells you whether the wheel is missing on PyPI or only in your lock.

## 1. Describe what you need

```console
$ cat consumer.toml
schema = 1
project = "demo"
version = "1.0"

[[targets]]
id = "linux-x86_64-py313"
python = "3.13"
platform = "manylinux_2_28_x86_64"

[[targets]]
id = "windows-x64-py313"
python = "3.13"
platform = "win_amd64"
```

Use targets if you care about an environment, or `expected` if you know the exact filename.

## 2. Look at PyPI once

```sh
wheeltrace capture --project demo --version-id 1.0 --online --output snapshot.json
```

## 3. Compare it with your lock

The example folder contains a saved snapshot, so this works offline:

```console
$ wheeltrace check --config consumer.toml --mode consumer --registry registry-complete.json --lock uv.lock
demo 1.0 (synthetic evidence)
Result: GAP (exit 1)

Checks
  publisher     unassessed   neutral
  availability  listed       pass
  content       unassessed   neutral
  compatibility compatible   pass
  consumer      lock_gap     gap

Registry state as of observation 1, 150 s after the start, at 2026-01-31T09:32:30Z.

Findings
  gap: LOCK_GAP
    The lock omits listed items that nothing in its recorded scope explains.
    - linux-x86_64-py313
    - windows-x64-py313

Next check
  Compare the lock's date with the upload times. If the lock predates the last upload, and no filter is intended, a targeted relock of this one package may help.

A listed file was available when observed. This does not show that it installs or works.
$ echo $?
1
```

The publisher line says `unassessed`. No build manifest was given, and that never means that a build
failed. The wheels are listed, and the lock omits them.

## 4. Choose the action

| Result | What it means | What to do |
| --- | --- | --- |
| `TARGET_UNCOVERED` or `TARGET_SOURCE_ONLY` | PyPI has no wheel for you. | Tell the maintainer, or plan for a source build. A new lock does not help. |
| `LOCK_GAP` | PyPI has the wheel and the lock omits it without a recorded reason. | See below. |
| `LOCK_EXCLUDED` | The lock's Python range rules it out. | Check `requires-python` in your project. |
| `LOCK_FILTER_UNDECIDED` | A setting could explain the omission. | Follow [lock filters](lock-filters.md). |
| `TARGET_UNDECIDED` | The answer depends on the micro release. | Write the full version in the manifest. |

A targeted relock can help with `LOCK_GAP`, but only if the upload has finished and no filter is
intended. Compare the upload times on the release page with the date of the lock first. Then use
your tool's command for a single package and review the difference before you commit it. WheelTrace
never changes a lock.
