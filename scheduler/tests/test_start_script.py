"""start.sh: executable, start command from pyproject [project.scripts], optional DOCKER_PATH stack."""

import os
import shutil
import socket
import subprocess
import time
import tomllib
import urllib.request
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


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(url: str) -> tuple[int, str]:
    with urllib.request.urlopen(url, timeout=2) as resp:
        return resp.status, resp.read().decode()


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
@pytest.mark.skipif((ROOT / ".run" / "app.pid").exists(), reason="app already running via start.sh")
def test_background_start_serves_swagger_then_stop():
    script = next(iter(tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]))
    port = free_port()
    env = {"APP_HOST": "127.0.0.1", "APP_PORT": str(port)}
    proc = run("start", "--skip-sync", env=env)
    assert proc.returncode == 0, proc.stderr
    assert f"uv run {script}" in proc.stdout + proc.stderr
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 30
        while True:
            try:
                assert get(f"{base}/health")[0] == 200
                break
            except OSError:
                assert time.monotonic() < deadline, (ROOT / ".run" / "app.log").read_text()
                time.sleep(0.3)
        status, body = get(f"{base}/api")
        assert status == 200 and "swagger-ui" in body
    finally:
        assert run("stop", env=env).returncode == 0
    with pytest.raises(OSError):  # stop really stopped the server, not just uv
        get(f"{base}/health")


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


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_restart_leaves_dependencies_running(fake_docker):
    env, stack, calls = fake_docker
    assert run("start", "--fg", "--skip-sync", env=env).returncode == 0
    assert run("stop", env=env).returncode == 0
    assert run("restart", env=env).returncode == 0  # not running: app-only stop/start, no docker
    assert run("stop", env=env).returncode == 0
    assert run("restart", "--all", env=env).returncode == 0  # also bounces the stack
    assert run("stop", "--no-docker", env=env).returncode == 0
    lines = calls.read_text().splitlines()
    assert lines == [f"{stack.resolve()} compose up -d",    # start --fg
                     f"{stack.resolve()} compose stop",     # stop
                     # restart (app-only): no docker calls
                     f"{stack.resolve()} compose stop",     # stop
                     f"{stack.resolve()} compose stop",     # restart --all: bounce even when app is down
                     f"{stack.resolve()} compose up -d"]


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_start_creates_env_from_example(tmp_path):
    target = tmp_path / "proj"
    target.mkdir()
    (target / "pyproject.toml").write_text('[project.scripts]\nstub = "stub:main"\n')
    (target / ".env.example").write_text("APP_HOST=127.0.0.1\n")
    shutil.copy(ROOT / "start.sh", target / "start.sh")
    env = {k: v for k, v in os.environ.items() if k not in ("APP_CMD", "DOCKER_PATH")}
    env["APP_CMD"] = "true"
    proc = subprocess.run([str(target / "start.sh"), "stop"], cwd=target, capture_output=True,
                          text=True, timeout=120, env=env)
    assert proc.returncode == 0, proc.stderr
    assert (target / ".env").is_file()
    assert (target / ".env").read_text() == "APP_HOST=127.0.0.1\n"


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_start_prints_interfaces(fake_docker):
    env, _, _ = fake_docker
    proc = run("start", "--fg", "--skip-sync", env=env)
    out = proc.stdout + proc.stderr
    for url in ("Swagger UI", "/openapi.json", "/redoc", "/health"):
        assert url in out, out
