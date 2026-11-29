"""start.sh: executable, start command from pyproject [project.scripts], optional DOCKER_PATH stack."""

import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
START = ROOT / "start.sh"


def run(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    full_env = {**os.environ, "DOCKER_PATH": "", **(env or {})}  # ignore .env's DOCKER_PATH by default
    return subprocess.run([str(START), *args], cwd=ROOT, capture_output=True, text=True,
                          timeout=120, env=full_env)


@pytest.fixture
def fake_docker(tmp_path):
    """A `docker` shim on PATH that records `<cwd> <args>` per call, plus a compose folder."""
    bin_dir, stack = tmp_path / "bin", tmp_path / "stack"
    bin_dir.mkdir()
    stack.mkdir()
    calls = tmp_path / "calls.log"
    shim = bin_dir / "docker"
    shim.write_text(f'#!/bin/sh\necho "$PWD $*" >> "{calls}"\n')
    shim.chmod(0o755)
    env = {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "DOCKER_PATH": str(stack),
           "APP_CMD": "true"}
    return env, stack, calls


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


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_docker_path_starts_and_stops_compose_stack(fake_docker):
    env, stack, calls = fake_docker
    assert run("start", "--fg", "--skip-sync", env=env).returncode == 0
    assert run("stop", env=env).returncode == 0
    lines = calls.read_text().splitlines()
    assert lines == [f"{stack.resolve()} compose up -d", f"{stack.resolve()} compose stop"]


def test_no_docker_flag_and_empty_docker_path_skip_compose(fake_docker):
    env, _, calls = fake_docker
    assert run("stop", "--no-docker", env=env).returncode == 0
    assert run("stop", env={**env, "DOCKER_PATH": ""}).returncode == 0
    assert not calls.exists()


def test_missing_docker_path_fails(fake_docker):
    env, stack, _ = fake_docker
    proc = run("stop", env={**env, "DOCKER_PATH": str(stack / "missing")})
    assert proc.returncode == 2
    assert "not a directory" in proc.stderr
