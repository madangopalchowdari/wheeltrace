"""Build explicit tag sets for declared targets. The local machine's tags are never used."""

from __future__ import annotations

import re
from collections.abc import Iterator

from packaging.tags import compatible_tags, cpython_tags, mac_platforms

_MANYLINUX = re.compile(r"manylinux_2_(\d{1,2})_([a-z0-9_]+)")
_MUSLLINUX = re.compile(r"musllinux_1_(\d{1,2})_([a-z0-9_]+)")
_MACOS = re.compile(r"macosx_(\d{2})_(\d{1,2})_(arm64|x86_64)")
_WINDOWS = frozenset({"win32", "win_amd64", "win_arm64"})
_GLIBC_FLOOR = {
    "x86_64": 5,
    "i686": 5,
    "aarch64": 17,
    "armv7l": 17,
    "ppc64le": 17,
    "s390x": 17,
    "riscv64": 17,
}
_LEGACY = {17: "manylinux2014", 12: "manylinux2010", 5: "manylinux1"}


def supported_platforms(platform: str) -> tuple[str, ...]:
    """Every platform tag that a host of this kind accepts, or () if it is not known."""
    if platform in _WINDOWS:
        return (platform,)
    if match := _MACOS.fullmatch(platform):
        return tuple(mac_platforms((int(match[1]), int(match[2])), match[3]))
    if match := _MANYLINUX.fullmatch(platform):
        minor, arch = int(match[1]), match[2]
        if arch not in _GLIBC_FLOOR or minor < _GLIBC_FLOOR[arch]:
            return ()
        return tuple(_glibc(minor, arch))
    if match := _MUSLLINUX.fullmatch(platform):
        minor, arch = int(match[1]), match[2]
        if arch not in _GLIBC_FLOOR:
            return ()
        found = [f"musllinux_1_{number}_{arch}" for number in range(minor, -1, -1)]
        return (*found, f"linux_{arch}")
    return ()


def _glibc(minor: int, arch: str) -> Iterator[str]:
    for number in range(minor, _GLIBC_FLOOR[arch] - 1, -1):
        yield f"manylinux_2_{number}_{arch}"
        if number in _LEGACY and arch != "riscv64":
            yield f"{_LEGACY[number]}_{arch}"
    yield f"linux_{arch}"


def cpython_profile(python: str, platform: str, free_threaded: bool) -> tuple[str, ...]:
    """Tags accepted by CPython on this platform, most specific first, or ()."""
    platforms = supported_platforms(platform)
    if not platforms:
        return ()
    major, minor = (int(part) for part in python.split(".")[:2])
    interpreter = f"cp{major}{minor}"
    abi = interpreter + ("t" if free_threaded else "")
    tags = [
        *cpython_tags((major, minor), [abi], platforms),
        *compatible_tags((major, minor), interpreter, platforms),
    ]
    return tuple(dict.fromkeys(str(tag) for tag in tags))
