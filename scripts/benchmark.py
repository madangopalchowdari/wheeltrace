"""Measure comparison speed and memory: uv run python scripts/benchmark.py

Each size runs in fresh processes, once for time and once for peak traced memory, because
tracing slows the code down. Evidence is synthetic.
"""

import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from dataclasses import replace

from wheeltrace import evaluate, load_bundle, render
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

SUBJECT = Subject("demo", "1.0")
RUNS = 7
SIZES = (1_000, 10_000)


def document(size: int) -> bytes:
    names = tuple(f"demo-1.0-{n}-cp313-cp313-manylinux_2_17_x86_64.whl" for n in range(size))
    files = tuple(
        replace(classify(name, SUBJECT), sha256=f"{n:064x}", size=n) for n, name in enumerate(names)
    )
    complete = StageStatus.COMPLETE
    bundle = EvidenceBundle(
        subject=SUBJECT,
        origin=Origin.SYNTHETIC,
        policy=Policy(verify_content=True),
        requirements=Requirements(names),
        build=BuildEvidence(complete, files),
        registry=RegistryEvidence(
            (
                Observation(ObservationOutcome.LISTED, 0, files=files[: size // 2]),
                Observation(ObservationOutcome.LISTED, 300_000, files=files),
            ),
        ),
        lock=LockEvidence(complete, "uv-lock/1", files=files),
        tool_version="benchmark",
    )
    return dump_bundle(bundle).encode()


def work(data: bytes) -> None:
    report = evaluate(load_bundle(data))
    assert report.exit_code == 0
    render(report, "json")


def child(size: int, kind: str) -> float:
    data = document(size)
    work(document(10))  # imports are not part of the comparison
    if kind == "memory":
        tracemalloc.start()
        work(data)
        return tracemalloc.get_traced_memory()[1] / 2**20
    start = time.perf_counter()
    work(data)
    return time.perf_counter() - start


def main() -> None:
    if len(sys.argv) == 3:
        print(child(int(sys.argv[1]), sys.argv[2]))
        return
    print(f"{platform.system()} {platform.release()} {platform.machine()}, "
          f"Python {platform.python_version()}, {RUNS} runs, median (max)")  # fmt: skip
    for size in SIZES:
        results = {
            kind: [
                float(subprocess.check_output([sys.executable, __file__, str(size), kind]))
                for _ in range(RUNS)
            ]
            for kind in ("time", "memory")
        }
        seconds, memory = results["time"], results["memory"]
        print(f"{size:>6} files: {statistics.median(seconds):.3f} s ({max(seconds):.3f} s), "
              f"peak {statistics.median(memory):.1f} MiB ({max(memory):.1f} MiB)")  # fmt: skip


if __name__ == "__main__":
    main()
