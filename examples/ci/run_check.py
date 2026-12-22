"""Run a WheelTrace check in CI, publish only sanitized output, and keep its exit code.

Everything after `--` is passed to wheeltrace:

    python run_check.py --share wheeltrace-share -- check --config wheeltrace.toml ...

Files that name the project stay in a temporary folder. The --share folder receives a redacted
bundle and a Markdown report, and nothing else. The report also goes to the job summary when
GITHUB_STEP_SUMMARY is set. Standard library only. Works the same on a laptop.
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

MEANING = {0: "pass", 1: "gap", 2: "inconclusive", 130: "interrupted"}


def wheeltrace(*arguments: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "wheeltrace", *map(str, arguments)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def sanitized(bundle: Path, share: Path) -> str:
    """Export the bundle and return its report, or say why nothing can be shared."""
    if not bundle.exists():
        return "No evidence was saved, so there is nothing to share.\n"
    copy = share / "evidence.redacted.json"
    export = wheeltrace("export", bundle, "--redact", "--output", copy, "--quiet")
    if export.returncode != 0:
        return "The evidence could not be redacted safely, so nothing was shared.\n"
    return wheeltrace("replay", copy, "--format", "markdown").stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a WheelTrace check in CI.")
    parser.add_argument("--share", type=Path, required=True, help="new folder for sanitized files")
    parser.add_argument(
        "--advisory", action="store_true", help="report the result but always succeed"
    )
    parser.add_argument("command", nargs="+", help="after --: check or watch, with its options")
    args = parser.parse_args()
    if args.command[0] not in ("check", "watch"):
        parser.error("the command must be check or watch")
    if {"--save", "--output"} & {word.partition("=")[0] for word in args.command}:
        parser.error("this script chooses --save and --output itself")

    code, report = 2, "The check did not run.\n"
    try:
        args.share.mkdir(parents=True)  # refuses to mix with files from an earlier run
        with tempfile.TemporaryDirectory() as private:
            bundle = Path(private) / "evidence.json"
            check = wheeltrace(*args.command, "--save", bundle)
            code = check.returncode
            # Diagnostics are safe to log. The report on stdout names the project, so it is not.
            sys.stderr.write(check.stderr)
            report = sanitized(bundle, args.share)
    except OSError as error:
        code = code or 2
        print(f"run_check: {type(error).__name__}", file=sys.stderr)

    mode = "advisory, the job continues" if args.advisory else "required"
    report += f"\nWheelTrace exit code: {code} ({MEANING.get(code, 'unexpected')}, {mode})\n"
    print(report)
    try:
        if args.share.is_dir():
            (args.share / "report.md").write_text(report, encoding="utf-8")
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with Path(summary).open("a", encoding="utf-8") as stream:
                stream.write(report)
    except OSError as error:  # a reporting problem must not change the verdict
        print(f"run_check: report not written ({type(error).__name__})", file=sys.stderr)
    return 0 if args.advisory else code


if __name__ == "__main__":
    sys.exit(main())
