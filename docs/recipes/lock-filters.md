# Lock filters

A lock can omit a file on purpose. WheelTrace then answers "inconclusive" and names the setting:

```console
$ wheeltrace check --config wheeltrace.toml --build build.json --registry registry-complete.json --lock filtered/uv.lock
demo 1.0 (synthetic evidence)
Result: INCONCLUSIVE (exit 2)

Checks
  publisher     listed       pass
  availability  listed       pass
  content       unassessed   neutral
  compatibility unassessed   neutral
  consumer      unknown      inconclusive

Registry state as of observation 1, 150 s after the start, at 2026-01-31T09:32:30Z.

Findings
  inconclusive: LOCK_FILTER_UNDECIDED [upload_cutoff]
    The lock omits items and has a filter that could explain it.
    - demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl
    - demo-1.0-cp313-cp313-win_amd64.whl
    - demo-1.0.tar.gz

Next check
  Read the named setting in the lock and decide whether it should exclude these files.

A listed file was available when observed. This does not show that it installs or works.
$ echo $?
2
```

This lock was made with `exclude-newer`, which hides files uploaded after a date. Whether that
explains each omission depends on upload times and on your intention, so a person has to decide.

| Reason | Where to look | Question to answer |
| --- | --- | --- |
| `upload_cutoff` | `exclude-newer` under `[options]` in the lock | Was the file uploaded after the cutoff? |
| `environments` | `supported-markers` in the lock, `tool.uv.environments` in the project | Is the platform meant to be supported? |
| `dependency_markers` | markers on the dependency *or on its parents* | Is the package needed on that platform? |
| `fork_markers`, `conflicts` | several entries for one package | Which entry applies to you? |
| `unrecorded_scope` | `pylock.toml` only | Which tool and options made this file? |

If the setting is intended, there is nothing to fix. If it is not, change the setting, not the lock.
A relock with the same setting gives the same omission.

The Python range is the one filter that is evaluated. Files outside it are listed as excluded and do
not count as a gap. Set `lock = "all"` under `[policy]` if you want them to count.
