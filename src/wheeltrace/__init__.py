"""WheelTrace: replayable evidence about release files.

The public API is what __all__ lists. These functions are pure: they do not read files,
contact a network, read a clock or exit the process.
"""

from wheeltrace._version import __version__
from wheeltrace.application.replay import load_bundle
from wheeltrace.domain.compare import compare
from wheeltrace.domain.models import Diff, EvidenceBundle, Report
from wheeltrace.domain.verdicts import evaluate
from wheeltrace.formats.strict import EvidenceError
from wheeltrace.reports import Format, explain, render

__all__ = [
    "Diff",
    "EvidenceBundle",
    "EvidenceError",
    "Format",
    "Report",
    "__version__",
    "compare",
    "evaluate",
    "explain",
    "load_bundle",
    "render",
]
