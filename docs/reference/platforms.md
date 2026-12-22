# Platforms and tags

A target needs a complete list of tags that the environment accepts. WheelTrace builds it for
CPython from `python` and `platform`. It never uses the tags of the machine it runs on.

| `platform` | Example | Notes |
| --- | --- | --- |
| glibc Linux | `manylinux_2_28_x86_64` | Accepts older glibc tags and the names `manylinux2014`, `manylinux2010` and `manylinux1` where they apply |
| musl Linux | `musllinux_1_2_aarch64` | Accepts lower musl minor versions. Never matches manylinux wheels |
| macOS | `macosx_14_0_arm64`, `macosx_11_0_x86_64` | Accepts earlier versions and `universal2` |
| Windows | `win_amd64`, `win_arm64`, `win32` | |

Linux architectures: `x86_64`, `i686`, `aarch64`, `armv7l`, `ppc64le`, `s390x`, `riscv64`.

State the version of the system you deploy to, not the newest one you can think of. A glibc 2.28
host cannot use a `manylinux_2_34` wheel.

Pure Python wheels, stable ABI wheels (`abi3`) and compressed tags such as
`cp39.cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64` are handled by the `packaging` library.

| Situation | State |
| --- | --- |
| A wheel matches by tag and `Requires-Python` | `compatible` |
| None matches, a source distribution is listed | `source_only` |
| None matches, no source distribution | `uncovered` |
| Platform not in the table and no explicit tags | `unknown`, `TARGET_PROFILE_INCOMPLETE` |
| `Requires-Python` separates micro releases and the target gives only the minor version | `unknown`, `TARGET_UNDECIDED` |

PyPy, GraalPy, iOS, Android, Pyodide and other platforms need `tags` or `tags_file`.

A match is a prediction. An install can still fail because of dependencies, missing system
libraries, CPU features or installer settings.
