# A missing Linux wheel

Linux wheels depend on the C library, so "there is a Linux wheel" is often not enough.

Declare the system you deploy to. Alpine uses musl:

```toml
schema = 1
project = "demo"
version = "1.0"

[[targets]]
id = "debian-12"
python = "3.13"
platform = "manylinux_2_36_x86_64"

[[targets]]
id = "alpine-3.20"
python = "3.13"
platform = "musllinux_1_2_x86_64"
```

Then run a [consumer check](consumer.md). For a release with only the file
`demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl`, the first target is `compatible` and the second is
reported by `TARGET_UNCOVERED`.

| Observation | Explanation |
| --- | --- |
| Alpine is uncovered, Debian is not | There is no musllinux wheel. A manylinux wheel cannot be used with musl. |
| An old distribution is uncovered | The wheel needs a newer glibc than the target has. Compare the numbers in the tags. |
| ARM is uncovered | There is no `aarch64` wheel. |
| Every CPython version is uncovered except one | The wheels are not `abi3`, and each version needs its own. |

To find the libc version of a system, run `ldd --version` there.
