"""Turn lock files written by real tools into sanitized fixtures.

Usage: python scripts/make_lock_fixtures.py SOURCE_DIR
Each source holds the unmodified output of one tool run for a public package. The package is
renamed to demo-pkg, and URLs and digests are replaced. Structure, keys and tags are kept.
"""

import hashlib
import re
import sys
from pathlib import Path

TARGET = Path(__file__).parents[1] / "tests" / "fixtures" / "locks"
SOURCES = {
    "old-0.5.31/uv.lock": "uv-0.5.31-rev0.uv.lock",
    "old-0.6.17/uv.lock": "uv-0.6.17-rev2.uv.lock",
    "old-0.8.0/uv.lock": "uv-0.8.0-rev2.uv.lock",
    "old-0.12.0/uv.lock": "uv-0.12.0-rev3.uv.lock",
    "uv.lock": "uv-0.13.13-rev5.uv.lock",
    "excl/uv.lock": "cutoff.uv.lock",
    "exclpkg/uv.lock": "cutoff-package.uv.lock",
    "span/uv.lock": "cutoff-span.uv.lock",
    "envs/uv.lock": "environments.uv.lock",
    "dm/uv.lock": "marker-direct.uv.lock",
    "dm3/uv.lock": "marker-ancestor.uv.lock",
    "dm2/uv.lock": "marker-elsewhere.uv.lock",
    "up/uv.lock": "python-312-only.uv.lock",
    "conf/uv.lock": "conflicts.uv.lock",
    "pylock.toml": "uv-export.pylock.toml",
    "dm/pylock.toml": "uv-export-marker.pylock.toml",
    "envs/pylock.toml": "uv-export-environments.pylock.toml",
    "up/pylock.toml": "uv-export-python-312-only.pylock.toml",
    "pc/pylock.toml": "uv-pip-compile.pylock.toml",
    "pc/pylock.pip.toml": "pip-lock.pylock.toml",
}


def fake_digest(match: re.Match[str]) -> str:
    return match[1] + hashlib.sha256(("fixture:" + match[2]).encode()).hexdigest()


def sanitize(text: str) -> str:
    text = re.sub(r"^#.*\n", "", text, flags=re.M)
    text = text.replace("MarkupSafe", "Demo_Pkg").replace("markupsafe-3", "demo_pkg-3")
    text = text.replace("markupsafe", "demo-pkg")
    text = re.sub(r"packages/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{60}/", "packages/00/00/00/", text)
    return re.sub(r"(sha256:|sha256 = \")([0-9a-f]{64})", fake_digest, text)


if __name__ == "__main__":
    TARGET.mkdir(parents=True, exist_ok=True)
    for source, name in SOURCES.items():
        text = (Path(sys.argv[1]) / source).read_text(encoding="utf-8")
        (TARGET / name).write_text(sanitize(text), encoding="utf-8", newline="\n")
