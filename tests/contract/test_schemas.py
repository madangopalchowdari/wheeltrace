"""The bundled JSON Schemas agree with the readers and with real output."""

import json
import tomllib
from importlib.resources import files
from pathlib import Path
from typing import Any

import make_schemas
import pytest
from hypothesis import given
from jsonschema import Draft202012Validator
from strategies import bundles
from support import MAC, bundle, failed, listed, locked, registry

from wheeltrace import EvidenceError, evaluate, load_bundle, render
from wheeltrace.application.export import export_redacted
from wheeltrace.domain.models import EvidenceBundle
from wheeltrace.formats.bundles import PartialEvidence, dump_bundle, dump_partial
from wheeltrace.formats.manifests import EXAMPLE

CASES = json.loads((Path(__file__).parents[1] / "acceptance" / "cases.json").read_text("utf-8"))


def schema(name: str) -> Draft202012Validator:
    text = (files("wheeltrace.resources") / "schemas" / f"{name}.schema.json").read_text("utf-8")
    document: dict[str, Any] = json.loads(text)
    Draft202012Validator.check_schema(document)
    return Draft202012Validator(document)


def test_schemas_are_up_to_date() -> None:
    folder = files("wheeltrace.resources") / "schemas"
    for name, text in make_schemas.documents().items():
        assert (folder / name).read_text("utf-8") == text, "run scripts/make_schemas.py"


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_the_compact_schema_and_reader_accept_the_same_inputs(case: dict[str, Any]) -> None:
    by_schema = schema("compact").is_valid(case["input"])
    try:
        load_bundle(json.dumps(case["input"]).encode())
        by_reader = True
    except EvidenceError:
        by_reader = False
    assert by_schema == by_reader


@given(bundles())
def test_output_conforms(original: EvidenceBundle) -> None:
    schema("evidence").validate(json.loads(dump_bundle(original)))
    schema("evidence").validate(json.loads(export_redacted(original).text))
    schema("report").validate(json.loads(render(evaluate(original), "json")))


def test_partial_documents_and_manifest_conform() -> None:
    full = bundle(registry=registry(failed(), listed(MAC, at=1)), lock=locked(MAC))
    for name, stage in (
        ("inventory", {"build": full.build}),
        ("registry", {"registry": full.registry}),
    ):
        text = dump_partial(PartialEvidence(f"wheeltrace.{name}", full.subject, **stage))  # type: ignore[arg-type]
        schema(name).validate(json.loads(text))
    schema("config").validate(tomllib.loads(EXAMPLE))
