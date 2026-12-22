"""Shared fixtures. The network is closed for every test unless it is marked live."""

import os
import socket
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from support import DEMO, FakeClock, FakeTransport, bundle

from wheeltrace import cli
from wheeltrace.adapters.http import Response, TransportError
from wheeltrace.domain.models import EvidenceBundle
from wheeltrace.formats.bundles import PartialEvidence, dump_bundle, dump_partial


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if os.environ.get("WHEELTRACE_LIVE") != "1":
        for item in items:
            if item.get_closest_marker("live"):
                item.add_marker(pytest.mark.skip(reason="set WHEELTRACE_LIVE=1 to contact PyPI"))


@pytest.fixture(autouse=True)
def only_loopback(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if request.node.get_closest_marker("live"):
        return
    real = socket.socket.connect

    def connect(self: socket.socket, address: Any) -> None:
        if self.family in (socket.AF_INET, socket.AF_INET6) and address[0] != "127.0.0.1":
            raise AssertionError(f"a test tried to connect to {address[0]}")
        real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@dataclass
class Result:
    code: int
    out: str
    err: str


@pytest.fixture
def run(capsysbinary: pytest.CaptureFixture[bytes]) -> Callable[..., Result]:
    """Run the command line in this process."""

    def invoke(*args: str | Path) -> Result:
        try:
            code = cli.main([str(arg) for arg in args])
        except SystemExit as stop:
            code = int(stop.code or 0)
        out, err = capsysbinary.readouterr()
        return Result(code, out.decode(), err.decode())

    return invoke


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    """A manifest with matching saved stages, below a path with a space and an accent."""
    folder = tmp_path / "my release é"
    folder.mkdir()
    healthy = bundle()
    names = ", ".join(f'"{name}"' for name in healthy.requirements.files)
    (folder / "wheeltrace.toml").write_text(
        f'schema = 1\nproject = "demo"\nversion = "1.0"\nexpected = [{names}]\n', "utf-8"
    )
    save_stage(folder / "build.json", "inventory", build=healthy.build)
    save_stage(folder / "registry.json", "registry", registry=healthy.registry)
    save_bundle(folder / "run.json", healthy)
    return folder


def save_stage(path: Path, kind: str, **stage: Any) -> None:
    text = dump_partial(PartialEvidence(f"wheeltrace.{kind}", DEMO, **stage))
    path.write_text(text + "\n", "utf-8", newline="\n")


def save_bundle(path: Path, value: EvidenceBundle) -> None:
    path.write_text(dump_bundle(value) + "\n", "utf-8", newline="\n")


@pytest.fixture
def pypi(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeTransport]:
    """Replace the network and the clock behind the command line."""

    def install(answer: Callable[[float], Response | TransportError]) -> FakeTransport:
        clock = FakeClock()
        transport = FakeTransport(clock, answer)
        monkeypatch.setattr(cli, "SystemClock", lambda: clock)
        monkeypatch.setattr(cli, "https_transport", lambda _: transport)
        return transport

    return install
