"""Golden environment matrix. Expected values come from the packaging specifications."""

import pytest
from support import DEMO, record

from wheeltrace.domain.compatibility import PythonMatch, python_match, tag_matches
from wheeltrace.domain.models import Target
from wheeltrace.formats.names import classify
from wheeltrace.formats.targets import cpython_profile, supported_platforms

ENVIRONMENTS = {
    "linux-glibc228-x64-313": ("3.13", "manylinux_2_28_x86_64", False),
    "linux-glibc217-x64-312": ("3.12", "manylinux_2_17_x86_64", False),
    "linux-glibc228-arm-313": ("3.13", "manylinux_2_28_aarch64", False),
    "alpine-x64-313": ("3.13", "musllinux_1_2_x86_64", False),
    "macos14-arm-313": ("3.13", "macosx_14_0_arm64", False),
    "macos14-x64-313": ("3.13", "macosx_14_0_x86_64", False),
    "windows-x64-313": ("3.13", "win_amd64", False),
    "windows-x64-314t": ("3.14", "win_amd64", True),
    "windows-x64-315t": ("3.15", "win_amd64", True),
}
GLIBC_X64 = {"linux-glibc228-x64-313", "linux-glibc217-x64-312"}
GIL = {name for name, (_, _, threaded) in ENVIRONMENTS.items() if not threaded}
MATRIX = {
    "py3-none-any": set(ENVIRONMENTS),
    "py2.py3-none-any": set(ENVIRONMENTS),
    "cp313-cp313-manylinux_2_17_x86_64.manylinux2014_x86_64": {"linux-glibc228-x64-313"},
    "cp313-cp313-manylinux_2_28_x86_64": {"linux-glibc228-x64-313"},
    "cp313-cp313-manylinux_2_34_x86_64": set(),
    "cp39-abi3-manylinux2014_x86_64": GLIBC_X64,
    "cp39-abi3-manylinux1_x86_64": GLIBC_X64,
    "cp314-abi3-manylinux2014_x86_64": set(),
    "cp313-cp313-manylinux_2_17_aarch64": {"linux-glibc228-arm-313"},
    "cp313-cp313-musllinux_1_1_x86_64": {"alpine-x64-313"},
    "cp313-cp313-musllinux_1_2_aarch64": set(),
    "cp313-cp313-macosx_11_0_arm64": {"macos14-arm-313"},
    "cp313-cp313-macosx_10_13_universal2": {"macos14-arm-313", "macos14-x64-313"},
    "cp313-cp313-macosx_15_0_arm64": set(),
    "cp38-abi3-win_amd64": {"windows-x64-313"},
    "cp314-cp314t-win_amd64": {"windows-x64-314t"},
    "cp314-cp314-win_amd64": set(),
    "cp315-abi3t-win_amd64": {"windows-x64-315t"},
    "py3-none-win_amd64": {"windows-x64-313", "windows-x64-314t", "windows-x64-315t"},
}


@pytest.mark.parametrize("tag", MATRIX)
def test_golden_matrix(tag: str) -> None:
    wheel = record(f"demo-1.0-{tag}.whl")
    matched = {
        name
        for name, (python, platform, threaded) in ENVIRONMENTS.items()
        if tag_matches(Target(name, python, cpython_profile(python, platform, threaded)), [wheel])
    }
    assert matched == MATRIX[tag]


def test_a_source_distribution_never_matches_a_target() -> None:
    target = Target("t", "3.13", cpython_profile("3.13", "win_amd64", False))
    assert tag_matches(target, [classify("demo-1.0.tar.gz", DEMO)]) == []


@pytest.mark.parametrize(
    "platform",
    ["", "linux", "linux_x86_64", "manylinux_2_4_x86_64", "manylinux_2_28_mips", "win_ia64",
     "musllinux_1_2_mips", "macosx_14_0_ppc", "manylinux2014_x86_64", "any"],
)  # fmt: skip
def test_unknown_platforms_give_no_profile_instead_of_local_tags(platform: str) -> None:
    assert supported_platforms(platform) == ()
    assert cpython_profile("3.13", platform, False) == ()


def test_profiles_do_not_depend_on_the_local_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    import packaging.tags

    def forbidden(*_: object, **__: object) -> None:
        raise AssertionError("local tags were consulted")

    for name in ("platform_tags", "sys_tags", "_cpython_abis", "interpreter_name"):
        monkeypatch.setattr(packaging.tags, name, forbidden)
    assert "cp313-cp313-win_amd64" in cpython_profile("3.13", "win_amd64", False)
    assert "cp313-abi3-macosx_11_0_arm64" in cpython_profile("3.13", "macosx_14_0_arm64", False)


@pytest.mark.parametrize(
    ("specifier", "python", "expected"),
    [
        (None, "3.13", "yes"),
        (">=3.9", "3.13", "yes"),
        (">=3.14", "3.13", "no"),
        ("==3.12.*", "3.13", "no"),
        ("<3.13", "3.13", "no"),
        (">=3.13.2", "3.13", "undecided"),
        (">=3.13.2", "3.13.1", "no"),
        (">=3.13.2", "3.13.2", "yes"),
        (">=3.9,!=3.9.7", "3.9", "undecided"),
        (">=3.9,!=3.9.7", "3.13", "yes"),
        (">=3.13.0", "3.13", "yes"),
        ("==3.13", "3.13", "undecided"),
        (">3.13", "3.13", "undecided"),
        ("unparsed", "3.13", "undecided"),
        ("===weird", "3.13", "undecided"),
        (">=3.9", "not-a-version", "undecided"),
    ],
)
def test_python_match(specifier: str | None, python: str, expected: str) -> None:
    assert python_match(specifier, python) is PythonMatch(expected)
