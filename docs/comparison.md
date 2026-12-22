# Comparison with other tools

Checked on 2026-12-22. Versions change, so repeat the commands before you rely on this page.

| Question | Twine 7.0.0 | twine-verify-upload 0.0.3 | wheelgap 0.19.0 | WheelTrace |
| --- | --- | --- | --- | --- |
| Is the metadata of my files valid? | yes, `twine check` | no | no | no |
| Are my local files on PyPI with the same hash? | no, `--skip-existing` helps only while uploading | yes | no | yes |
| Was a *promised* file never built? | no | no | no | yes |
| Was it listed by a deadline? Timeline? | no | no | no | yes |
| Which packages in my whole lock have no wheel for my platforms? | no | no | **yes, for many lock formats** | no, one release at a time |
| Does PyPI have a wheel that my lock omits? | no | no | not in the test below | yes |
| Can someone replay the evidence offline later? | no | no | no saved evidence format found | yes |
| Suggests upgrades, fixes, alternative wheels | no | no | **yes** | no, on purpose |

"No" means that the documentation or source of that version showed no such function. It is not a
criticism. The tools have different goals.

twine-verify-upload was last released in August 2020. Its row comes from its documentation. It was
not run, because it needs old pinned dependencies.

## One experiment with wheelgap

**Case.** A real `uv.lock` for `markupsafe==3.0.2`, made with uv 0.13.13, was cut down by hand to
its one macOS arm64 wheel for CPython 3.13. That imitates a lock made during an unfinished upload.
PyPI lists 61 files for this release.

```sh
wheelgap uv.lock -p 3.13 -t linux-x86_64,win-amd64 --fix
```

wheelgap reported correctly that both targets would build from source. Its suggestion was to upgrade
to `markupsafe` 3.0.3. Neither this output nor `--explain` mentioned that wheels for 3.0.2 exist on
PyPI.

```sh
wheeltrace capture --project markupsafe --version-id 3.0.2 --online --output snapshot.json
wheeltrace check --config targets.toml --mode consumer --registry snapshot.json --lock uv.lock
```

WheelTrace reported `compatible` and `LOCK_GAP`: suitable wheels are listed for this exact version,
and the lock omits them. The possible next action is a targeted relock with no version change.

**What this shows and what it does not.** It is one constructed case. wheelgap needed one command
and no manifest, and it checks every package. WheelTrace needed a manifest and the name of the
suspicious package. A good workflow is to find the package with wheelgap and to explain it with
WheelTrace.

The open question is whether this difference matters often enough. The [validation
protocol](validation-protocol.md) is designed to find out, and it has not been run. If wheelgap or
an installer starts to report omitted wheels, contributing there is better than keeping a second
tool for that part.

## Incidents behind the design

These public reports describe the two problems. They were read again on 2026-12-22. WheelTrace has
not reproduced them, because PyPI's present data does not show the past.

| Report | State | Pattern |
| --- | --- | --- |
| [claude-agent-sdk-python #687](https://github.com/anthropics/claude-agent-sdk-python/issues/687) | closed | One platform's wheel was published and others were missing |
| [RapidFuzz #478](https://github.com/rapidfuzz/RapidFuzz/issues/478) | closed | Wheels for one Python version were missing |
| [uv #19508](https://github.com/astral-sh/uv/issues/19508) | open | A lock was made while an upload was running |
| [PyPI discussion, post 33](https://discuss.python.org/t/restricting-open-ended-releases-on-pypi/43566/33) | open | A participant writing for Poetry says that its users report wheels missing from lock files. Wheels added to a release later are the cause |
