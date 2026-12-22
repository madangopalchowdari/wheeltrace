"""Regenerate the synthetic demo bundles. Run: uv run --locked python scripts/make_demo.py"""

import json
from pathlib import Path

from wheeltrace.domain.models import (
    BuildEvidence,
    EvidenceBundle,
    LockEvidence,
    Observation,
    ObservationOutcome,
    Origin,
    Policy,
    RegistryEvidence,
    Requirements,
    StageStatus,
    Subject,
)
from wheeltrace.formats.bundles import dump_bundle
from wheeltrace.formats.names import classify

FOLDER = Path(__file__).parents[1] / "src" / "wheeltrace" / "resources" / "demo"
SUBJECT = Subject("demo", "1.0")
NAMES = (
    "demo-1.0-cp313-cp313-macosx_11_0_arm64.whl",
    "demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl",
    "demo-1.0-cp313-cp313-win_amd64.whl",
    "demo-1.0.tar.gz",
)
FILES = tuple(classify(name, SUBJECT) for name in NAMES)


def seen(offset_s: int, count: int) -> Observation:
    return Observation(
        ObservationOutcome.LISTED,
        offset_ms=offset_s * 1000,
        observed_at=f"2026-01-31T09:{30 + offset_s // 60:02d}:{offset_s % 60:02d}Z",
        files=FILES[:count],
    )


def bundle(*observations: Observation, lock: LockEvidence | None = None) -> EvidenceBundle:
    return EvidenceBundle(
        subject=SUBJECT,
        origin=Origin.SYNTHETIC,
        policy=Policy(),
        requirements=Requirements(files=NAMES),
        build=BuildEvidence(StageStatus.COMPLETE, FILES),
        registry=RegistryEvidence(observations, started_at="2026-01-31T09:30:00Z"),
        lock=lock,
    )


SCENARIOS = {
    "partial-upload.json": bundle(seen(0, 0), seen(150, 1), seen(300, 1)),
    "stale-lock.json": bundle(
        seen(0, 1),
        seen(150, 4),
        lock=LockEvidence(
            StageStatus.COMPLETE, "uv-lock/1", "1.5", requires_python=">=3.13", files=FILES[:1]
        ),
    ),
}
INDEX = [
    {
        "name": "partial upload",
        "file": "partial-upload.json",
        "story": "Four files were built. Only one was listed when the deadline passed.",
        "exit_code": 1,
        "findings": ["UNSEEN_AT_DEADLINE"],
    },
    {
        "name": "stale lock",
        "file": "stale-lock.json",
        "story": "The upload finished, but a lock was resolved while only one file was listed.",
        "exit_code": 1,
        "findings": ["LOCK_GAP"],
    },
]

if __name__ == "__main__":
    for name, value in SCENARIOS.items():
        (FOLDER / name).write_text(dump_bundle(value) + "\n", encoding="utf-8", newline="\n")
    text = json.dumps(INDEX, indent=2) + "\n"
    (FOLDER / "index.json").write_text(text, encoding="utf-8", newline="\n")
