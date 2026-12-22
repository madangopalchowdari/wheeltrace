"""The transport against a loopback server. Nothing leaves this machine."""

import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress

import pytest
import urllib3

from wheeltrace.adapters.http import PoolTransport, TransportError, https_transport


@contextmanager
def server(respond: Callable[[socket.socket], None]) -> Iterator[tuple[int, list[bytes]]]:
    """Accept one connection, record the request and let respond write raw bytes."""
    listener = socket.create_server(("127.0.0.1", 0))
    received: list[bytes] = []

    def serve() -> None:
        try:
            connection, _ = listener.accept()
        except OSError:
            return
        with connection:
            received.append(connection.recv(65536))
            with suppress(OSError):
                respond(connection)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield listener.getsockname()[1], received
    finally:
        listener.close()
        thread.join(2)


def raw(text: str) -> Callable[[socket.socket], None]:
    return lambda connection: connection.sendall(text.replace("\n", "\r\n").encode())


def transport(port: int, max_body: int = 1000) -> PoolTransport:
    return PoolTransport(urllib3.HTTPConnectionPool("127.0.0.1", port), max_body)


def reason(respond: Callable[[socket.socket], None], budget: float = 5, **kw: int) -> str:
    with server(respond) as (port, _), pytest.raises(TransportError) as caught:
        transport(port, **kw).get("/x", {}, budget)
    return caught.value.reason


def test_a_response_and_the_exact_request_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://user:fake-token@127.0.0.1:1")
    monkeypatch.setenv("HTTPS_PROXY", "http://user:fake-token@127.0.0.1:1")
    with server(raw('HTTP/1.1 200 OK\nETag: "v"\nContent-Length: 2\n\nhi')) as (port, received):
        response = transport(port).get("/pypi/x", {"If-None-Match": '"v"'}, 5)
    assert (response.status, response.headers["etag"], response.body) == (200, '"v"', b"hi")
    request = received[0].decode().lower()
    assert request.startswith("get /pypi/x http/1.1")
    names = {line.split(":")[0] for line in request.strip().split("\r\n")[1:]}
    assert names == {"host", "user-agent", "accept", "accept-encoding", "if-none-match"}
    assert "user-agent: wheeltrace/" in request


def test_redirects_are_returned_and_not_followed() -> None:
    answer = "HTTP/1.1 302 Found\nLocation: http://127.0.0.1:1/\nContent-Length: 0\n\n"
    with server(raw(answer)) as (port, _):
        assert transport(port).get("/x", {}, 5).status == 302


def test_size_limit_applies_without_a_declared_length() -> None:
    assert reason(raw("HTTP/1.1 200 OK\n\n" + "x" * 1001)) == "response_too_large"


def test_truncated_body() -> None:
    assert reason(raw("HTTP/1.1 200 OK\nContent-Length: 50\n\nhi")) == "truncated_response"


def test_garbage_and_early_close() -> None:
    assert reason(raw("nonsense\n\n")) == "truncated_response"
    assert reason(lambda _: None) == "truncated_response"


def test_compressed_bodies_are_refused() -> None:
    answer = "HTTP/1.1 200 OK\nContent-Encoding: gzip\nContent-Length: 2\n\nhi"
    assert reason(raw(answer)) == "unexpected_encoding"


def test_the_budget_covers_a_silent_server() -> None:
    started = time.monotonic()
    assert reason(lambda _: time.sleep(1), budget=0.2) == "timeout"
    assert time.monotonic() - started < 2.9


def test_the_budget_covers_a_slow_drip() -> None:
    def drip(connection: socket.socket) -> None:
        connection.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
        for _ in range(20):
            connection.sendall(b"x")
            time.sleep(0.05)

    assert reason(drip, budget=0.3) == "timeout"


def test_no_budget_means_no_request() -> None:
    with pytest.raises(TransportError, match="timeout"):
        transport(1).get("/x", {}, 0)


def test_connection_refused_and_name_errors() -> None:
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    with pytest.raises(TransportError, match="connection_failed"):
        transport(port).get("/x", {}, 5)
    pool = urllib3.HTTPConnectionPool("wheeltrace-test.invalid", 80)
    with pytest.raises(TransportError, match="dns_error"):
        PoolTransport(pool).get("/x", {}, 10)


def test_an_untrusted_certificate_is_a_tls_error() -> None:
    with server(lambda connection: connection.sendall(b"not tls at all")) as (port, _):
        pool = urllib3.HTTPSConnectionPool("127.0.0.1", port, cert_reqs="CERT_REQUIRED")
        with pytest.raises(TransportError, match="tls_error"):
            PoolTransport(pool).get("/x", {}, 5)


def test_production_transport_verifies_certificates() -> None:
    pool = https_transport("pypi.org")._pool
    assert isinstance(pool, urllib3.HTTPSConnectionPool)
    assert (pool.host, pool.port, pool.cert_reqs, pool.proxy) == (
        "pypi.org", 443, "CERT_REQUIRED", None,
    )  # fmt: skip
