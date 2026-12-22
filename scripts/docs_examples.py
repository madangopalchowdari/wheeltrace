"""Run the console examples in the documentation and compare what they print.

Check:  uv run --locked pytest -q tests/docs
Update: uv run --locked python scripts/docs_examples.py --update

Each page runs from top to bottom in a copy of examples/incident that also holds a dist/
folder with placeholder files. Only `wheeltrace`, `echo $?` and `cat` are understood. A line
that is exactly "..." stands for any number of lines. Examples that need the network use a
plain `sh` block and are not run.
"""

import contextlib
import os
import re
import shlex
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

ROOT = Path(__file__).parents[1]
EXAMPLES = ROOT / "examples" / "incident"
BLOCK = re.compile(r"(?<=^```console\n)(.*?)(?=^```$)", re.M | re.S)
Execute = Callable[[list[str]], tuple[int, str]]


def pages() -> list[Path]:
    found = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", *(ROOT / "docs").rglob("*.md")]
    return sorted(page for page in found if "```console" in page.read_text("utf-8"))


@contextlib.contextmanager
def workspace() -> Iterator[None]:
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder) / "incident"
        shutil.copytree(EXAMPLES, work)
        (work / "dist").mkdir()
        for name in re.findall(r'^  "(.+)",$', (work / "wheeltrace.toml").read_text("utf-8"), re.M):
            (work / "dist" / name).write_bytes(b"placeholder")
        before = Path.cwd()
        os.chdir(work)
        try:
            yield
        finally:
            os.chdir(before)


def rerun(block: str, execute: Execute) -> str:
    """Return the block with every command's current output."""
    result, code = [], 0
    for part in re.split(r"^(?=\$ )", block, flags=re.M):
        if not part:
            continue
        command, _, shown = part.partition("\n")
        words = shlex.split(command.removeprefix("$ "))
        if words == ["echo", "$?"]:
            output = f"{code}\n"
        elif words[0] == "cat":
            output = Path(words[1]).read_text("utf-8")
        elif words[0] == "wheeltrace":
            code, output = execute(words[1:])
        else:
            raise ValueError(f"unsupported example command: {command}")
        result.append(f"{command}\n" + (shown if matches(shown, output) else output))
    return "".join(result)


def matches(shown: str, output: str) -> bool:
    pattern = "".join(
        r"(?:.*\n)*?" if line == "..." else re.escape(line) + r"\n" for line in shown.splitlines()
    )
    return re.fullmatch(pattern, output) is not None


def refresh(page: Path, execute: Execute) -> str:
    with workspace():
        return BLOCK.sub(lambda found: rerun(found[1], execute), page.read_text("utf-8"))


def in_subprocess(arguments: list[str]) -> tuple[int, str]:
    import subprocess

    done = subprocess.run(
        [sys.executable, "-m", "wheeltrace", *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return done.returncode, done.stdout.decode()


if __name__ == "__main__":
    for path in pages():
        text = refresh(path, in_subprocess)
        if text != path.read_text("utf-8"):
            print(f"differs: {path.relative_to(ROOT)}")
            if "--update" in sys.argv:
                path.write_text(text, "utf-8", newline="\n")
