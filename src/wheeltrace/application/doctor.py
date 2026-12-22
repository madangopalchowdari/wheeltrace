"""Local self-checks. They read, and never write, upload or connect."""

from __future__ import annotations

import json
import ssl
import sys
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files

from wheeltrace.adapters.uv_lock import SUPPORTED_REVISIONS
from wheeltrace.application.check import LOCK_READERS

SCHEMAS = ("config", "inventory", "registry", "evidence", "report", "compact")


@dataclass(frozen=True, slots=True)
class Check:
    name: str
    passed: bool
    detail: str


def runtime_checks() -> list[Check]:
    current = sys.version_info
    checks = [
        Check("python", current >= (3, 12), f"{current.major}.{current.minor}.{current.micro}")
    ]
    for name in ("packaging", "urllib3"):
        try:
            checks.append(Check(name, True, version(name)))
        except PackageNotFoundError:
            checks.append(Check(name, False, "not installed"))
    checks.append(Check("schemas", *_schemas()))
    certificates = len(ssl.create_default_context().get_ca_certs())
    # Some systems load certificates lazily from a directory, so zero is not a failure.
    detail = f"{certificates} loaded" if certificates else "none preloaded, checked on first use"
    checks.append(Check("tls_certificates", True, detail))
    revisions = ", ".join(str(number) for number in SUPPORTED_REVISIONS)
    checks.append(Check("registry_adapter", True, "pypi-json/1 (needs --online)"))
    for _, reader in LOCK_READERS:
        scope = f"version 1, revisions {revisions}" if "uv" in reader.adapter else "version 1.0"
        checks.append(Check("lock_adapter", True, f"{reader.adapter} ({scope})"))
    return checks


def _schemas() -> tuple[bool, str]:
    folder = files("wheeltrace.resources") / "schemas"
    try:
        for name in SCHEMAS:
            json.loads((folder / f"{name}.schema.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, "bundled schemas are missing or damaged, so reinstall wheeltrace"
    return True, f"{len(SCHEMAS)} bundled"
