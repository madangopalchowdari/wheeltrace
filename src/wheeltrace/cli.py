"""Command line: parse arguments, call a use case, print a result, choose an exit code.

Exit codes: 0 every requested check passed, 1 an established gap, 2 inconclusive evidence
or a usage error, 130 interrupted. Results go to stdout and diagnostics to stderr.
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import NoReturn

from wheeltrace import reports
from wheeltrace._version import __version__
from wheeltrace.adapters.clock import SystemClock, format_utc
from wheeltrace.adapters.dist import DistDirectory
from wheeltrace.adapters.files import FileProblem, ensure_absent, read_bounded, write_atomic
from wheeltrace.adapters.http import https_transport
from wheeltrace.adapters.locks import MAX_LOCK_BYTES
from wheeltrace.adapters.pypi import HOST, PyPIRelease
from wheeltrace.application.check import assemble, lock_reader, unreadable_lock, with_lock
from wheeltrace.application.demo import run_demo
from wheeltrace.application.doctor import Check, runtime_checks
from wheeltrace.application.export import ExportRefused, export_redacted
from wheeltrace.application.replay import InvalidCompact, load, load_comparable
from wheeltrace.application.watch import MIN_INTERVAL_S, Schedule, capture_once, watch
from wheeltrace.domain.compare import compare
from wheeltrace.domain.findings import CATALOGUE
from wheeltrace.domain.models import UNKNOWN_DECISION, EvidenceBundle, Mode, Report, StageStatus
from wheeltrace.domain.verdicts import evaluate
from wheeltrace.formats.bundles import (
    MAX_DEADLINE_S,
    PartialEvidence,
    check_utc,
    dump_bundle,
    dump_partial,
    is_document,
    parse_document,
)
from wheeltrace.formats.manifests import EXAMPLE, MAX_MANIFEST_BYTES, Manifest, parse_manifest
from wheeltrace.formats.migrations import INVENTORY, REGISTRY
from wheeltrace.formats.names import NameProblem, parse_subject
from wheeltrace.formats.strict import (
    MAX_DOCUMENT_BYTES,
    EvidenceError,
    decode_json,
    encode_json,
)
from wheeltrace.reports.escape import plain
from wheeltrace.reports.json import render_error

EXIT_INTERRUPTED = 130
_COLORS = {"PASS": "32", "GAP": "31", "INCONCLUSIVE": "33"}


class Problem(Exception):
    """Ends a command with exit code 2 and one safe line on stderr."""

    def __init__(self, code: str, where: str = "", hint: str = "") -> None:
        self.code, self.where, self.hint = code, where, hint
        super().__init__(code)

    def __str__(self) -> str:
        place = f" ({self.where})" if self.where else ""
        return f"{self.code}{place}" + (f": {self.hint}" if self.hint else "")


# --- Input and output ----------------------------------------------------------------------


def _say(args: argparse.Namespace, message: str) -> None:
    if not args.quiet:
        print(f"wheeltrace: {plain(message)}", file=sys.stderr)


def _emit(args: argparse.Namespace, text: str) -> None:
    """Write a result to --output, or to stdout as UTF-8 with LF line endings."""
    if args.output is not None:
        try:
            write_atomic(args.output, text + "\n", args.force)
        except FileProblem as problem:
            raise Problem(problem.code, "--output", _output_hint(problem.code)) from None
        return
    if not args.no_color and not os.environ.get("NO_COLOR") and sys.stdout.isatty():
        for word, color in _COLORS.items():
            text = text.replace(f"Result: {word} ", f"Result: \x1b[{color}m{word}\x1b[0m ", 1)
    try:
        sys.stdout.buffer.write(text.encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        # The reader left early. Keep the verdict, and stop Python complaining at exit.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def _output_hint(code: str) -> str:
    return "choose a new path or add --force" if code == "output_exists" else ""


def _claim(path: Path | None, option: str, force: bool) -> None:
    if path is not None:
        try:
            ensure_absent(path, force)
        except FileProblem as problem:
            raise Problem(problem.code, option, _output_hint(problem.code)) from None


def _same_file(left: Path, right: Path) -> bool:
    try:
        return left.samefile(right)  # also true for links and other spellings
    except (OSError, ValueError):
        return os.path.realpath(left) == os.path.realpath(right)


def _protect(args: argparse.Namespace) -> None:
    """Refuse an output that would replace an input or another output, even with --force."""
    outputs = [(f"--{name}", getattr(args, name)) for name in ("save", "output")]
    outputs = [(option, path) for option, path in outputs if path is not None]
    for option, path in outputs:
        for name in ("config", "build", "registry", "lock", "bundle", "before", "after"):
            source = getattr(args, name, None)
            if source is not None and _same_file(source, path):
                raise Problem("output_is_input", option, "choose a path that is not an input")
    if len(outputs) == 2 and _same_file(outputs[0][1], outputs[1][1]):
        raise Problem("same_output", "--output", "the evidence and the report need two files")


def _read(path: Path, option: str, limit: int = MAX_DOCUMENT_BYTES) -> bytes:
    try:
        return read_bounded(path, limit)
    except FileProblem as problem:
        raise Problem(problem.code, option) from None


def _manifest(path: Path) -> Manifest:
    data = _read(path, "--config", MAX_MANIFEST_BYTES)
    folder = path.parent.resolve()

    def read_relative(relative: str) -> bytes:
        target = (folder / relative).resolve()
        if not target.is_relative_to(folder):  # a symlink can still point elsewhere
            raise Problem("unsafe_path", "tags_file", "use a path below the manifest's folder")
        return _read(target, "tags_file", MAX_MANIFEST_BYTES)

    return parse_manifest(data, read_relative)


def _stage(path: Path | None, option: str, schema: str) -> PartialEvidence | None:
    if path is None:
        return None
    try:
        document = decode_json(_read(path, option))
        if not is_document(document):
            raise EvidenceError("unsupported_schema", "$.schema")
        parsed = parse_document(document)
    except EvidenceError as error:
        raise Problem(error.code, f"{option} {error.path}", error.hint) from None
    if not isinstance(parsed, PartialEvidence) or parsed.schema != schema:
        raise Problem("wrong_document", option, f"expected a {schema} file")
    return parsed


def _require_online(args: argparse.Namespace) -> None:
    if not args.online:
        raise Problem("online_required", args.command, f"add --online to contact {HOST}")


# --- Commands ------------------------------------------------------------------------------


def _demo(args: argparse.Namespace) -> int:
    scenarios = run_demo()
    passed = all(scenario.passed for scenario in scenarios)
    if args.format == "json":
        text = encode_json(
            {
                "schema": "wheeltrace.demo",
                "schema_version": 1,
                "passed": passed,
                "scenarios": [
                    {
                        "name": item.name,
                        "passed": item.passed,
                        "report": decode_json(reports.render(item.report, "json").encode()),
                    }
                    for item in scenarios
                ],
            }
        )
    else:
        heading = "# " if args.format == "markdown" else ""
        blocks = [
            f"{heading}Demo {number}: {item.name}\n\n{item.story}\n\n"
            + reports.render(item.report, args.format)
            for number, item in enumerate(scenarios, 1)
        ]
        verdict = "matched" if passed else "did NOT match"
        blocks.append(
            f"The {len(scenarios)} bundled synthetic examples {verdict} their expected results."
        )
        text = "\n\n".join(blocks)
    _emit(args, text)
    return 0 if passed else 2


def _init(args: argparse.Namespace) -> int:
    _claim(args.output, "--output", force=False)
    _emit(args, EXAMPLE.rstrip("\n"))
    _say(args, "wrote an example manifest. Edit it, then run wheeltrace validate.")
    return 0


def _validate(args: argparse.Namespace) -> int:
    manifest = _manifest(args.config)
    incomplete = [target.id for target in manifest.requirements.targets if not target.tags]
    summary = {
        "schema": "wheeltrace.validation",
        "schema_version": 1,
        "valid": True,
        "project": manifest.subject.project,
        "version": manifest.subject.version,
        "expected_files": len(manifest.requirements.files),
        "targets": len(manifest.requirements.targets),
        "incomplete_targets": incomplete,
    }
    if args.format == "json":
        _emit(args, encode_json(summary))
    else:
        text = (
            f"Valid manifest for {manifest.subject.project} {manifest.subject.version}: "
            f"{summary['expected_files']} file(s), {summary['targets']} target(s)."
        )
        if incomplete:
            text += (
                "\nThese targets have no usable tag set and will be reported as unknown: "
                + ", ".join(incomplete)
            )
        _emit(args, text)
    return 0


def _doctor(args: argparse.Namespace) -> int:
    checks = runtime_checks()
    if args.config is not None:
        try:
            _manifest(args.config)
            checks.append(Check("manifest", True, "valid"))
        except (EvidenceError, Problem) as problem:
            checks.append(Check("manifest", False, str(problem)))
    passed = all(check.passed for check in checks)
    if args.format == "json":
        text = encode_json(
            {
                "schema": "wheeltrace.doctor",
                "schema_version": 1,
                "passed": passed,
                "checks": [
                    {"name": c.name, "passed": c.passed, "detail": c.detail} for c in checks
                ],
            }
        )
    else:
        bullet = "- " if args.format == "markdown" else ""
        text = "\n".join(
            f"{bullet}{'ok  ' if c.passed else 'FAIL'} {c.name}: {plain(c.detail)}" for c in checks
        )
    _emit(args, text)
    return 0 if passed else 2


def _inventory(args: argparse.Namespace) -> int:
    manifest = _manifest(args.config)
    _claim(args.output, "--output", args.force)
    build = DistDirectory(args.dist, SystemClock(), args.hash).collect(manifest.subject)
    evidence = PartialEvidence(INVENTORY, manifest.subject, build, tool_version=__version__)
    _emit(args, dump_partial(evidence))
    skipped = f", {build.skipped} unrelated file(s) skipped" if build.skipped else ""
    reason = f" ({build.reason})" if build.reason else ""
    _say(args, f"inventory {build.status.value}{reason}: {len(build.files)} file(s){skipped}")
    return 0 if build.status is StageStatus.COMPLETE else 2


def _capture(args: argparse.Namespace) -> int:
    _require_online(args)
    try:
        subject = parse_subject(args.project, args.version_id)
    except NameProblem as problem:
        option = "--project" if problem.reason == "bad_project" else "--version-id"
        raise Problem(problem.reason, option) from None
    _claim(args.output, "--output", args.force)
    clock = SystemClock()
    registry = capture_once(PyPIRelease(https_transport(HOST), clock), clock, subject, args.timeout)
    evidence = PartialEvidence(REGISTRY, subject, registry=registry, tool_version=__version__)
    _emit(args, dump_partial(evidence))
    observation = registry.observations[0]
    reason = f" ({observation.reason})" if observation.reason else ""
    _say(args, f"release {observation.outcome.value}{reason}: {len(observation.files)} file(s)")
    return 0 if observation.usable else 2


def _started(args: argparse.Namespace) -> datetime | None:
    if args.release_started is None:
        return None
    return datetime.fromisoformat(check_utc(args.release_started, "--release-started"))


def _check(args: argparse.Namespace) -> int:
    mode = Mode(args.mode)
    if mode is Mode.CONSUMER and args.build is not None:
        raise Problem("unexpected_build", "--build", "consumer mode does not assess a build")
    manifest = _manifest(args.config)
    _claim(args.save, "--save", args.force)
    _claim(args.output, "--output", args.force)
    bundle = assemble(
        manifest,
        mode,
        _stage(args.build, "--build", INVENTORY),
        _stage(args.registry, "--registry", REGISTRY),
        _started(args),
    )
    if args.lock is not None:
        bundle = _add_lock(bundle, args.lock)
    return _finish(args, bundle)


def _add_lock(bundle: EvidenceBundle, path: Path) -> EvidenceBundle:
    reader = lock_reader(path.name)
    if reader is None:
        raise Problem("unknown_lock_name", "--lock", "use uv.lock, pylock.toml or pylock.NAME.toml")
    try:
        data = read_bounded(path, MAX_LOCK_BYTES)
    except FileProblem as problem:
        if problem.code == "file_not_found":
            raise Problem(problem.code, "--lock") from None
        return unreadable_lock(bundle, problem.code)
    return with_lock(bundle, reader, data, format_utc(SystemClock().utc()))


def _finish(args: argparse.Namespace, bundle: EvidenceBundle) -> int:
    """Save first, so that evidence survives even if printing the report fails."""
    if args.save is not None:
        try:
            write_atomic(args.save, dump_bundle(bundle) + "\n", args.force)
        except FileProblem as problem:
            raise Problem(problem.code, "--save", _output_hint(problem.code)) from None
    report = evaluate(bundle)
    _emit(args, reports.render(report, args.format))
    return report.exit_code


def _watch(args: argparse.Namespace) -> int:
    _require_online(args)
    mode = Mode.PUBLISHER if args.build is not None else Mode.CONSUMER
    if args.mode is not None and args.mode != mode.value:
        if args.build is not None:
            raise Problem("unexpected_build", "--build", "consumer mode does not assess a build")
        raise Problem("build_required", "--build", "publisher mode needs an inventory")
    manifest = _manifest(args.config)
    if args.deadline is not None:
        manifest = replace(manifest, deadline_s=args.deadline)
    _claim(args.save, "--save", args.force)
    _claim(args.output, "--output", args.force)
    bundle = assemble(manifest, mode, _stage(args.build, "--build", INVENTORY))
    clock = SystemClock()
    started = _started(args)
    base_offset_ms = 0
    if started is not None:
        base_offset_ms = int((clock.utc() - started).total_seconds() * 1000)
        if base_offset_ms < 0:
            raise Problem("release_started_later", "--release-started", "it is in the future")

    def progress(report: Report) -> None:
        elapsed = report.as_of.elapsed_ms // 1000 if report.as_of else 0
        _say(
            args,
            f"{report.outcome.value} at {elapsed} s, {len(report.missing)} item(s) not listed",
        )

    signal.signal(signal.SIGTERM, _interrupt)
    bundle = watch(
        bundle,
        PyPIRelease(https_transport(HOST), clock),
        clock,
        Schedule(manifest.deadline_s, args.interval, args.timeout),
        base_offset_ms,
        progress,
    )
    exit_code = _finish(args, bundle)
    interrupted = bundle.registry is None or bundle.registry.interrupted
    if interrupted:
        _say(args, "interrupted. The saved evidence is partial.")
    return EXIT_INTERRUPTED if interrupted else exit_code


def _interrupt(*_: object) -> NoReturn:
    raise KeyboardInterrupt


def _replay(args: argparse.Namespace) -> int:
    data = _read(args.bundle, "bundle")
    try:
        loaded = load(data)
    except InvalidCompact as problem:
        print(f"wheeltrace: invalid evidence: {problem}", file=sys.stderr)
        _emit(args, reports.render(UNKNOWN_DECISION, args.format))
        return UNKNOWN_DECISION.exit_code
    report = evaluate(loaded.bundle)
    if loaded.compact:
        decision = report.compact or UNKNOWN_DECISION
        _emit(args, reports.render(decision, args.format))
        return decision.exit_code
    _emit(args, reports.render(report, args.format))
    return report.exit_code


def _explain(args: argparse.Namespace) -> int:
    if args.code is not None:
        if args.code not in CATALOGUE:
            raise Problem("unknown_code", "--code", "codes are listed in docs/reference/codes.md")
        _emit(args, reports.explain_code(args.code, args.format))
        return 0
    if args.bundle is None:
        raise Problem("missing_argument", "bundle", "give a bundle or --code")
    report = evaluate(load(_read(args.bundle, "bundle")).bundle)
    _emit(args, reports.explain(report, args.format))
    return 0


def _diff(args: argparse.Namespace) -> int:
    sides = []
    for path, name in ((args.before, "before"), (args.after, "after")):
        try:
            sides.append(load_comparable(_read(path, name)))
        except EvidenceError as error:
            raise Problem(error.code, f"{name} {error.path}", error.hint) from None
    result = compare(*sides)
    _emit(args, reports.render(result, args.format))
    return result.exit_code


def _export(args: argparse.Namespace) -> int:
    if not args.redact:
        raise Problem("redact_required", "--redact", "only redacted exports are supported")
    if not args.preview:
        _claim(args.output, "--output", args.force)
    try:
        export = export_redacted(load(_read(args.bundle, "bundle")).bundle)
    except ExportRefused as refusal:
        raise Problem(str(refusal), "export", "nothing was written") from None
    if args.preview:
        args.output = None
        _emit(args, "\n".join(export.preview))
        return 0
    _emit(args, export.text)
    for line in export.preview:
        _say(args, line)
    return 0


# --- Parser --------------------------------------------------------------------------------


def _bounded(low: int, high: int) -> Callable[[str], int]:
    def convert(value: str) -> int:
        if not re.fullmatch("[0-9]{1,12}", value) or not low <= int(value) <= high:
            raise argparse.ArgumentTypeError(f"use a whole number from {low} to {high}")
        return int(value)

    return convert


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wheeltrace",
        allow_abbrev=False,
        description="Show which release files were promised, built, listed on PyPI and locked.",
        epilog="Exit codes: 0 pass, 1 established gap, 2 inconclusive or usage error, "
        "130 interrupted.",
    )
    parser.add_argument("--version", action="version", version=f"wheeltrace {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    def command(
        name: str,
        run: Callable[[argparse.Namespace], int],
        summary: str,
        rendered: bool = True,
        output_required: bool = False,
    ) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=summary, description=summary, allow_abbrev=False)
        sub.set_defaults(run=run, format="json", save=None)
        if rendered:
            sub.add_argument(
                "--format",
                choices=[item.value for item in reports.Format],
                default="text",
                help="form of the result (default: text)",
            )
        sub.add_argument(
            "--output",
            type=Path,
            metavar="PATH",
            required=output_required,
            help="write the result to a new file" + ("" if output_required else ", not stdout"),
        )
        if name != "init":
            sub.add_argument("--force", action="store_true", help="replace existing output files")
        else:
            sub.set_defaults(force=False)
        sub.add_argument("--no-color", action="store_true", help="never color the result")
        sub.add_argument("--quiet", action="store_true", help="print only errors to stderr")
        return sub

    def config(sub: argparse.ArgumentParser, required: bool = True) -> None:
        sub.add_argument(
            "--config", type=Path, required=required, metavar="TOML", help="the manifest"
        )

    def online(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--online", action="store_true", help=f"allow requests to {HOST}")
        sub.add_argument(
            "--timeout",
            type=_bounded(1, 120),
            default=20,
            metavar="S",
            help="seconds allowed for one lookup with its retries (default 20)",
        )

    def started(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--release-started",
            metavar="UTC",
            help="when the upload began, such as 2026-01-31T09:30:00Z. The deadline counts "
            "from here instead of from the first observation",
        )

    def save(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--save", type=Path, metavar="PATH", help="save the full evidence bundle for replay"
        )

    command("demo", _demo, "Replay two bundled synthetic incidents offline.")
    command("init", _init, "Write an annotated example manifest.", False, output_required=True)
    config(command("validate", _validate, "Check a manifest and point to any problem."))
    config(command("doctor", _doctor, "Check this installation without connecting."), False)

    sub = command("inventory", _inventory, "Record the built files in one directory.", False)
    config(sub)
    sub.add_argument(
        "--dist", type=Path, required=True, metavar="DIR", help="the directory you upload"
    )
    sub.add_argument(
        "--hash",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="record SHA-256 digests (default: on)",
    )

    sub = command("capture", _capture, "Save one observation of a release on PyPI.", False)
    sub.add_argument("--project", required=True, help="project name on PyPI")
    sub.add_argument("--version-id", required=True, metavar="VERSION", help="exact release")
    online(sub)

    sub = command("check", _check, "Compare saved evidence with the manifest.")
    config(sub)
    sub.add_argument(
        "--mode",
        choices=[mode.value for mode in Mode],
        default="publisher",
        help="consumer needs no build inventory (default: publisher)",
    )
    sub.add_argument("--build", type=Path, metavar="JSON", help="from wheeltrace inventory")
    sub.add_argument("--registry", type=Path, metavar="JSON", help="from wheeltrace capture")
    sub.add_argument("--lock", type=Path, metavar="LOCK", help="uv.lock or pylock.toml, read only")
    started(sub)
    save(sub)

    sub = command("watch", _watch, "Observe a release until it is listed or the deadline passes.")
    config(sub)
    sub.add_argument(
        "--build",
        type=Path,
        metavar="JSON",
        help="from wheeltrace inventory. Without it, only listing is assessed",
    )
    sub.add_argument(
        "--mode",
        choices=[mode.value for mode in Mode],
        help="default: publisher with --build, consumer without",
    )
    sub.add_argument(
        "--deadline",
        type=_bounded(0, MAX_DEADLINE_S),
        metavar="S",
        help="override the manifest's deadline_s",
    )
    sub.add_argument(
        "--interval",
        type=_bounded(MIN_INTERVAL_S, 3600),
        default=15,
        metavar="S",
        help=f"seconds between lookups, at least {MIN_INTERVAL_S} (default 15)",
    )
    online(sub)
    started(sub)
    save(sub)

    sub = command("replay", _replay, "Recompute the verdict of a saved bundle, offline.")
    sub.add_argument("bundle", type=Path, help="a bundle from --save or export")

    sub = command("explain", _explain, "Show the next safe manual check and its basis.")
    sub.add_argument("bundle", type=Path, nargs="?", help="a bundle from --save or export")
    sub.add_argument("--code", help="explain one finding code instead of a bundle")

    sub = command("diff", _diff, "Compare two bundles, inventories or snapshots of one release.")
    sub.add_argument("before", type=Path, help="the earlier document")
    sub.add_argument("after", type=Path, help="the later document")

    sub = command("export", _export, "Write a sanitized copy of a bundle for sharing.", False)
    sub.add_argument("bundle", type=Path, help="a bundle from --save")
    sub.add_argument("--redact", action="store_true", help="required: replace identifying values")
    sub.add_argument(
        "--preview", action="store_true", help="show what would be withheld and write nothing"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        _protect(args)
        return int(args.run(args))
    except EvidenceError as error:
        problem = Problem(error.code, error.path, error.hint)
    except Problem as raised:
        problem = raised
    except KeyboardInterrupt:
        print("wheeltrace: interrupted", file=sys.stderr)
        return EXIT_INTERRUPTED
    print(f"wheeltrace: error: {plain(str(problem))}", file=sys.stderr)
    if args.format == "json" and args.command in ("check", "watch", "replay", "explain", "diff"):
        args.output = None
        _emit(args, render_error(problem.code, problem.where))
    return 2


def entry() -> None:
    raise SystemExit(main())
