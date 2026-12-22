"""Regenerate the synthetic example release. Run: uv run --locked python scripts/make_examples.py

The documentation runs its commands on these files, so every printed result is a real one.
"""

from dataclasses import replace
from pathlib import Path

from make_demo import FILES, NAMES, SUBJECT, bundle, seen

from wheeltrace.domain.models import BuildEvidence, Origin, RegistryEvidence, StageStatus
from wheeltrace.formats.bundles import PartialEvidence, dump_bundle, dump_partial
from wheeltrace.formats.migrations import INVENTORY, REGISTRY

FOLDER = Path(__file__).parents[1] / "examples" / "incident"
MANIFEST = f"""\
schema = 1
project = "demo"
version = "1.0"
deadline_s = 300
expected = [
{"".join(f'  "{name}",{chr(10)}' for name in NAMES)}]
"""
CONSUMER = """\
schema = 1
project = "demo"
version = "1.0"

[[targets]]
id = "linux-x86_64-py313"
python = "3.13"
platform = "manylinux_2_28_x86_64"

[[targets]]
id = "windows-x64-py313"
python = "3.13"
platform = "win_amd64"
"""
FILES_HOST = "https://files.pythonhosted.org/packages/00/00"


def lock(count: int, extra: str = "") -> str:
    wheels = "".join(f'    {{ url = "{FILES_HOST}/{name}" }},\n' for name in NAMES[:count])
    return f"""\
version = 1
revision = 3
requires-python = ">=3.13"
{extra}
[[package]]
name = "app"
version = "0"
source = {{ virtual = "." }}
dependencies = [
    {{ name = "demo" }},
]

[[package]]
name = "demo"
version = "1.0"
source = {{ registry = "https://pypi.org/simple" }}
wheels = [
{wheels}]
"""


def snapshot(*moments: tuple[int, int], started: str = "2026-01-31T09:30:00Z") -> str:
    evidence = RegistryEvidence(tuple(seen(*moment) for moment in moments), started_at=started)
    return dump_partial(
        PartialEvidence(REGISTRY, SUBJECT, registry=evidence, origin=Origin.SYNTHETIC)
    )


def documents() -> dict[str, str]:
    build = PartialEvidence(
        INVENTORY, SUBJECT, BuildEvidence(StageStatus.COMPLETE, FILES), origin=Origin.SYNTHETIC
    )
    partial = bundle(seen(0, 0), seen(150, 1), seen(300, 1))
    return {
        "wheeltrace.toml": MANIFEST,
        "consumer.toml": CONSUMER,
        "build.json": dump_partial(build) + "\n",
        "registry-partial.json": snapshot((0, 0), (150, 1), (300, 1)) + "\n",
        "registry-complete.json": snapshot((0, 1), (150, 4)) + "\n",
        "run.json": dump_bundle(replace(partial, tool_version="example")) + "\n",
        "uv.lock": lock(1),
        "filtered/uv.lock": lock(1, '\n[options]\nexclude-newer = "2026-01-31T09:31:00Z"\n'),
    }


def main() -> None:
    for name, text in documents().items():
        path = FOLDER / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
