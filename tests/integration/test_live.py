"""Opt-in smoke test: WHEELTRACE_LIVE=1 uv run --locked pytest -m live"""

import pytest

from wheeltrace.adapters.clock import SystemClock
from wheeltrace.adapters.http import https_transport
from wheeltrace.adapters.pypi import HOST, PyPIRelease
from wheeltrace.domain.models import Subject


@pytest.mark.live
def test_the_public_endpoint_still_has_the_expected_shape() -> None:
    source = PyPIRelease(https_transport(HOST), SystemClock())
    first = source.observe(Subject("sampleproject", "4.0.0"), 20, 3)
    assert (first.outcome, first.reason) == ("listed", None)
    assert {item.kind.value for item in first.files} == {"wheel", "sdist"}
    assert first.freshness.last_serial
    assert source.observe(Subject("sampleproject", "4.0.0"), 20, 3).freshness.status in (
        "revalidated",
        "cached",
        "unstated",
    )
    absent = source.observe(Subject("sampleproject", "999.0"), 20, 3)
    assert not absent.usable or absent.outcome == "unobserved"
