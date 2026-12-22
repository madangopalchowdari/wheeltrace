"""A single-origin HTTPS GET with hard limits.

It talks to one host, never follows a redirect, and ignores proxy variables, netrc and
cookies because the connection pool is built directly for that host.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Protocol

import urllib3
from urllib3.connectionpool import HTTPConnectionPool
from urllib3.exceptions import (
    ConnectTimeoutError,
    HTTPError,
    NameResolutionError,
    NewConnectionError,
    ReadTimeoutError,
    SSLError,
)

from wheeltrace._version import __version__

MAX_BODY_BYTES = 32 * 1024 * 1024
CONNECT_TIMEOUT_S = 5.0
READ_TIMEOUT_S = 10.0
USER_AGENT = f"wheeltrace/{__version__}"


class TransportError(Exception):
    """A request produced no complete response. args[0] is a stable reason code."""

    @property
    def reason(self) -> str:
        return str(self.args[0])


@dataclass(frozen=True, slots=True)
class Response:
    status: int
    headers: dict[str, str]  # lower-case names
    body: bytes


class Transport(Protocol):
    def get(self, path: str, headers: dict[str, str], budget_s: float) -> Response: ...


class PoolTransport:
    """Runs each request in a worker thread, so budget_s also covers DNS and slow headers."""

    def __init__(self, pool: HTTPConnectionPool, max_body: int = MAX_BODY_BYTES) -> None:
        self._pool = pool
        self._max_body = max_body

    def get(self, path: str, headers: dict[str, str], budget_s: float) -> Response:
        if budget_s <= 0:
            raise TransportError("timeout")
        outcome: list[Response | TransportError] = []
        deadline = time.monotonic() + budget_s

        def work() -> None:
            try:
                outcome.append(self._request(path, headers, deadline))
            except TransportError as error:
                outcome.append(error)
            except Exception:
                outcome.append(TransportError("connection_failed"))

        worker = threading.Thread(target=work, name="wheeltrace-http", daemon=True)
        worker.start()
        worker.join(budget_s)
        if not outcome:
            raise TransportError("timeout")
        if isinstance(outcome[0], TransportError):
            raise outcome[0]
        return outcome[0]

    def _request(self, path: str, headers: dict[str, str], deadline: float) -> Response:
        remaining = max(deadline - time.monotonic(), 0.001)
        try:
            response = self._pool.request(
                "GET",
                path,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                    # No compression, so the size limit applies to what is parsed.
                    "Accept-Encoding": "identity",
                    **headers,
                },
                timeout=urllib3.Timeout(
                    connect=min(CONNECT_TIMEOUT_S, remaining), read=min(READ_TIMEOUT_S, remaining)
                ),
                retries=False,
                redirect=False,
                preload_content=False,
            )
            try:
                body = self._read(response, deadline)
            finally:
                response.close()
        # Order matters: urllib3 derives name and connection errors from its timeout error.
        except NameResolutionError:
            raise TransportError("dns_error") from None
        except NewConnectionError:
            raise TransportError("connection_failed") from None
        except (ConnectTimeoutError, ReadTimeoutError):
            raise TransportError("timeout") from None
        except SSLError:
            raise TransportError("tls_error") from None
        except HTTPError:
            raise TransportError("truncated_response") from None
        return Response(
            response.status, {key.lower(): value for key, value in response.headers.items()}, body
        )

    def _read(self, response: urllib3.BaseHTTPResponse, deadline: float) -> bytes:
        if response.headers.get("Content-Encoding", "identity").lower() != "identity":
            raise TransportError("unexpected_encoding")
        chunks: list[bytes] = []
        total = 0
        while chunk := response.read1(64 * 1024):
            total += len(chunk)
            if total > self._max_body:
                raise TransportError("response_too_large")
            if time.monotonic() > deadline:
                raise TransportError("timeout")
            chunks.append(chunk)
        declared = response.headers.get("Content-Length", "")
        if declared.isdigit() and int(declared) != total:
            raise TransportError("truncated_response")
        return b"".join(chunks)


def https_transport(host: str) -> PoolTransport:
    pool = urllib3.HTTPSConnectionPool(host, 443, maxsize=1, cert_reqs="CERT_REQUIRED")
    return PoolTransport(pool)
