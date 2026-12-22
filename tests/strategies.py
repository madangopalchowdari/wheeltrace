"""Random but valid evidence bundles."""

from hypothesis import strategies as st
from support import (
    LINUX,
    MAC,
    PURE,
    SDIST,
    WINDOWS,
    built,
    bundle,
    failed,
    listed,
    locked,
    record,
    registry,
    unobserved,
)

from wheeltrace.domain.models import (
    EvidenceBundle,
    LockPolicy,
    Mode,
    Policy,
    Requirements,
    Target,
    YankPolicy,
)
from wheeltrace.formats.targets import cpython_profile

NAMES = [MAC, LINUX, WINDOWS, SDIST, PURE]
TARGETS = [
    Target("linux", "3.13", cpython_profile("3.13", "manylinux_2_28_x86_64", False)),
    Target("windows", "3.14", cpython_profile("3.14", "win_amd64", False)),
    Target("incomplete", "3.13", ()),
]
DIGESTS = st.sampled_from([None, "a" * 64, "b" * 64])
RECORDS = st.builds(
    lambda name, digest, size, yanked, python: record(
        name, sha256=digest, size=size, yanked=yanked, requires_python=python
    ),
    st.sampled_from(NAMES),
    DIGESTS,
    st.sampled_from([None, 1, 2]),
    st.booleans(),
    st.sampled_from([None, "<3.13", ">=3.13.2"]),
)
RECORD_LISTS = st.lists(RECORDS, unique_by=lambda item: item.filename)
OBSERVATIONS = st.one_of(
    st.builds(
        lambda items, at, age: listed(*items, at=at, age=age),
        RECORD_LISTS,
        st.sampled_from([0, 299, 300, 301]),
        st.sampled_from([None, 0, 5]),
    ),
    st.builds(lambda at: failed(at=at), st.sampled_from([0, 300])),
    st.builds(lambda at: unobserved(at=at), st.sampled_from([0, 300])),
)


@st.composite
def bundles(draw: st.DrawFn) -> EvidenceBundle:
    observations = sorted(
        draw(st.lists(OBSERVATIONS, min_size=1, max_size=4)), key=lambda item: item.offset_ms
    )
    consumer = draw(st.booleans())
    needed = draw(st.lists(st.sampled_from([*NAMES, *TARGETS]), unique=True, min_size=1))
    omitted = draw(st.lists(st.sampled_from(NAMES), unique=True))
    lock_files = [r for r in draw(RECORD_LISTS) if r.filename not in omitted]
    return bundle(
        policy=Policy(
            mode=Mode.CONSUMER if consumer else Mode.PUBLISHER,
            yanked=draw(st.sampled_from(YankPolicy)),
            lock=draw(st.sampled_from(LockPolicy)),
            verify_content=draw(st.booleans()),
        ),
        requirements=Requirements(
            files=tuple(item for item in needed if isinstance(item, str)),
            targets=tuple(item for item in needed if isinstance(item, Target)),
        ),
        build=None if consumer else built(*draw(RECORD_LISTS)),
        registry=registry(*observations),
        lock=draw(
            st.none()
            | st.just(
                locked(
                    *lock_files,
                    filters=draw(st.sampled_from([(), ("environments",)])),
                    excluded=omitted,
                )
            )
        ),
    )
