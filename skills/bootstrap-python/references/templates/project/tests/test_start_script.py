"""start.sh: executable, and the start command comes from pyproject [project.scripts]."""

import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
START = ROOT / "start.sh"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([str(START), *args], cwd=ROOT, capture_output=True, text=True, timeout=120)


def test_start_script_is_executable():
    assert START.is_file()
    assert os.access(START, os.X_OK)


def test_help_and_unknown_argument():
    assert run("--help").returncode == 0
    assert run("bogus").returncode == 2


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_foreground_start_uses_pyproject_script():
    script = next(iter(tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]))
    proc = run("start", "--fg", "--skip-sync")
    assert proc.returncode == 0, proc.stderr
    assert f"uv run {script}" in proc.stdout
