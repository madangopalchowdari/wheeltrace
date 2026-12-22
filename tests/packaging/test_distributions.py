"""Build both distributions and use the wheel in a clean environment, outside the checkout."""

import json
import os
import shutil
import subprocess
import sys
import tarfile
import venv
import zipfile
from email.parser import BytesParser
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
UV = shutil.which("uv")
pytestmark = [
    pytest.mark.packaging,
    pytest.mark.skipif(UV is None, reason="uv is needed to build"),
]


def call(*command: object, cwd: Path, code: int = 0, **env: str) -> str:
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV"))}
    done = subprocess.run(
        [str(part) for part in command],
        cwd=cwd,
        env=clean | env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=300,
    )
    assert done.returncode == code, done.stdout + done.stderr
    return done.stdout


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    out = tmp_path_factory.mktemp("dist")
    call(UV, "build", "--quiet", "--out-dir", out, ROOT, cwd=out)
    (wheel,), (sdist,) = out.glob("*.whl"), out.glob("*.tar.gz")
    return wheel, sdist


def test_the_wheel_holds_the_package_and_nothing_else(built: tuple[Path, Path]) -> None:
    with zipfile.ZipFile(built[0]) as wheel:
        names = wheel.namelist()
        metadata = BytesParser().parsebytes(
            wheel.read(next(name for name in names if name.endswith(".dist-info/METADATA")))
        )
    assert {name.split("/")[0].split("-")[0] for name in names} == {"wheeltrace"}
    source = {
        path.relative_to(ROOT / "src").as_posix()
        for path in (ROOT / "src" / "wheeltrace").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert source <= set(names)
    assert "wheeltrace/py.typed" in names
    assert metadata["Requires-Python"] == ">=3.12"
    assert sorted(metadata.get_all("Requires-Dist") or []) == ["packaging>=26.1", "urllib3<3,>=2.5"]
    assert metadata["Description-Content-Type"] == "text/markdown"
    assert not {"Author-email", "Maintainer-email"} & set(metadata.keys())


def test_the_sdist_can_run_the_tests_and_has_no_private_files(built: tuple[Path, Path]) -> None:
    with tarfile.open(built[1]) as sdist:
        members = sdist.getmembers()
    names = {member.name.split("/", 1)[1] for member in members if "/" in member.name}
    for needed in ("tests/acceptance/cases.json", "fixtures/late.json", "LICENSE", "README.md"):
        assert needed in names
    assert not [n for n in names if n.startswith((".venv", ".git/", "dist")) or ".env" in n]
    assert not {member.uname for member in members} - {""}
    assert all(member.isfile() or member.isdir() for member in members)


@pytest.fixture(scope="module")
def installed(built: tuple[Path, Path], tmp_path_factory: pytest.TempPathFactory) -> Path:
    home = tmp_path_factory.mktemp("clean")
    venv.create(home / "env", with_pip=False)
    python = home / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    call(UV, "pip", "install", "--quiet", "--python", python, built[0], cwd=home)
    return python


def test_the_installed_wheel_works_offline(installed: Path, tmp_path: Path) -> None:
    script = installed.with_name("wheeltrace.exe" if os.name == "nt" else "wheeltrace")
    # An unroutable proxy and an empty home make accidental network or home use visible.
    env = {"HTTPS_PROXY": "http://127.0.0.1:9", "HOME": str(tmp_path / "none")}
    assert "UNSEEN_AT_DEADLINE" in call(script, "demo", cwd=tmp_path, **env)
    shutil.copy(ROOT / "fixtures" / "late.json", tmp_path)
    compact = call(script, "replay", "late.json", "--format", "json", cwd=tmp_path, code=1, **env)
    assert json.loads(compact)["publisher"] == "unseen"
    doctor = json.loads(call(script, "doctor", "--format", "json", cwd=tmp_path, **env))
    assert doctor["passed"]
    location = call(
        installed, "-c", "import wheeltrace; print(wheeltrace.__file__)", cwd=tmp_path, **env
    )
    assert not location.startswith(str(ROOT))


def test_the_public_api_is_typed_for_users(installed: Path, tmp_path: Path) -> None:
    (tmp_path / "use.py").write_text(
        "from pathlib import Path\n"
        "from wheeltrace import Diff, Report, compare, evaluate, explain, load_bundle, render\n"
        'bundle = load_bundle(Path("late.json").read_bytes())\n'
        "report: Report = evaluate(bundle)\n"
        "diff: Diff = compare(bundle, bundle)\n"
        'text: str = render(report, "markdown") + explain(report) + render(diff)\n'
        "code: int = report.exit_code\n",
        encoding="utf-8",
    )
    shutil.copy(ROOT / "fixtures" / "late.json", tmp_path)
    call(installed, "use.py", cwd=tmp_path)
    call(sys.executable, "-m", "mypy", "--strict", "--python-executable", installed, "use.py",
         cwd=tmp_path)  # fmt: skip


def test_metadata_renders_on_an_index(built: tuple[Path, Path], tmp_path: Path) -> None:
    pytest.importorskip("twine")
    call(sys.executable, "-m", "twine", "--no-color", "check", "--strict", *built, cwd=tmp_path)
