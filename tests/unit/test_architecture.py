"""Layers import only inward, as docs/architecture.md says."""

import ast
from pathlib import Path

import pytest

import wheeltrace

PACKAGE = Path(wheeltrace.__file__).parent
ALLOWED = {
    "domain": {"domain"},
    "formats": {"domain", "formats"},
    "adapters": {"domain", "formats", "adapters"},
    "reports": {"domain", "formats", "reports"},
    "application": {"domain", "formats", "adapters", "application", "reports"},
}
IMPURE = {"os", "pathlib", "socket", "time", "random", "subprocess", "urllib3", "logging"}


def imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


@pytest.mark.parametrize("layer", ALLOWED)
def test_layers(layer: str) -> None:
    for path in (PACKAGE / layer).glob("*.py"):
        for name in imports(path):
            top, _, rest = name.partition(".")
            if top == "wheeltrace":
                assert rest.split(".")[0] in ALLOWED[layer] | {"_version"}, (
                    f"{path.name} imports {name}"
                )
            elif layer == "domain":
                assert top not in IMPURE, f"{path.name} imports {name}"
