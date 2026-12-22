"""Documentation stays true: examples run, links resolve, and reference pages match the code."""

import json
import re
import tomllib
from collections.abc import Callable
from pathlib import Path

import docs_examples
import make_examples
import make_reference
import pytest
from conftest import Result

from wheeltrace.domain.models import State
from wheeltrace.domain.verdicts import outcome_of
from wheeltrace.formats.manifests import EXAMPLE

ROOT = Path(__file__).parents[2]
PAGES = sorted([*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")])
LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)\)")
SOURCES = {path: path.read_text("utf-8") for path in (ROOT / "src").rglob("*.py")}


def slug(heading: str) -> str:
    text = re.sub(r"[`*]", "", heading).strip().lower()
    return re.sub(r"\s+", "-", re.sub(r"[^\w\s-]", "", text))


@pytest.mark.parametrize("page", docs_examples.pages(), ids=lambda page: page.name)
def test_console_examples_print_what_the_page_shows(page: Path, run: Callable[..., Result]) -> None:
    def execute(arguments: list[str]) -> tuple[int, str]:
        result = run(*arguments)
        return result.code, result.err + result.out

    assert docs_examples.refresh(page, execute) == page.read_text("utf-8")


@pytest.mark.parametrize("name", make_reference.PAGES)
def test_generated_reference_is_current(name: str) -> None:
    assert (ROOT / "docs/reference" / name).read_text("utf-8") == make_reference.PAGES[name]()


def test_example_files_are_current() -> None:
    for name, text in make_examples.documents().items():
        assert (make_examples.FOLDER / name).read_text("utf-8") == text


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.relative_to(ROOT).as_posix())
def test_internal_links_resolve(page: Path) -> None:
    text = re.sub(r"^```.*?^```", "", page.read_text("utf-8"), flags=re.M | re.S)
    for target in LINK.findall(text):
        if target.startswith(("https://", "mailto:")):
            continue
        path, _, anchor = target.partition("#")
        linked = (page.parent / path).resolve() if path else page
        assert linked.exists(), target
        if anchor:
            headings = re.findall(r"^#+ (.+)$", linked.read_text("utf-8"), re.M)
            assert anchor in {slug(heading) for heading in headings}, target


def test_every_page_is_in_the_menu() -> None:
    menu = (ROOT / "mkdocs.yml").read_text("utf-8")
    for page in (ROOT / "docs").rglob("*.md"):
        assert page.relative_to(ROOT / "docs").as_posix() in menu


def test_every_error_code_is_documented() -> None:
    documented = set()
    for name in ("error-codes.md", "locks.md"):
        documented |= set(
            re.findall(r"`([a-z_]+)`", (ROOT / "docs/reference" / name).read_text("utf-8"))
        )
    raised = re.compile(
        r"(?:EvidenceError|Problem|ExportRefused|TransportError|Declined|_Rejected|_failed)"
        r'\(\s*"([a-z_]+)"'
    )
    reasons = re.compile(r'\breason(?: = |=)"([a-z_]+)"')
    used = {code for text in SOURCES.values() for code in raised.findall(text)}
    used |= {code for text in SOURCES.values() for code in reasons.findall(text)}
    used -= {"no_usable_evidence_"}  # completed at run time
    assert len(used) > 60
    assert used <= documented


def test_the_concepts_table_matches_the_engine() -> None:
    text = (ROOT / "docs/concepts.md").read_text("utf-8")
    rows = re.findall(r"^\| (?:publisher|avail\w+|content|compat\w+|consumer) \|.*$", text, re.M)
    assert len(rows) == 5
    seen = set()
    for row in rows:
        for cell, outcome in zip(row.split("|")[3:6], ("pass", "gap", "inconclusive"), strict=True):
            for state in re.findall(r"`(\w+)`", cell):
                seen.add(state)
                assert outcome_of(State(state)).value == outcome, row
    assert seen == {state.value for state in State} - {"unassessed", "deferred"}


def test_json_and_toml_blocks_parse() -> None:
    for page in PAGES:
        for kind, block in re.findall(
            r"^```(json|toml)\n(.*?)^```", page.read_text("utf-8"), re.M | re.S
        ):
            json.loads(block) if kind == "json" else tomllib.loads(block)


def test_the_configuration_page_names_every_field() -> None:
    page = (ROOT / "docs/reference/configuration.md").read_text("utf-8")
    schema = json.loads(
        (ROOT / "src/wheeltrace/resources/schemas/config.schema.json").read_text("utf-8")
    )
    target = schema["properties"]["targets"]["items"]["properties"]
    policy = schema["properties"]["policy"]["properties"]
    for field in [*schema["properties"], *policy, *target]:
        assert f"`{field}`" in page or f"[{field}]" in page
    assert tomllib.loads(EXAMPLE)["schema"] == 1
