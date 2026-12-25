"""start.sh: executable, start command from pyproject [project.scripts], optional DOCKER_PATH stack."""

import os
import shutil
{{#API}}
import socket
{{/API}}
import subprocess
{{#API}}
import time
{{/API}}
import tomllib
{{#API}}
import urllib.request
{{/API}}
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


{{^API}}
@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_foreground_start_uses_pyproject_script():
    script = next(iter(tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]))
    proc = run("start", "--fg", "--skip-sync")
    assert proc.returncode == 0, proc.stderr
    assert f"uv run {script}" in proc.stdout + proc.stderr  # progress logs go to stderr
{{/API}}
{{#API}}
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
    assert f"uv run {script}" in proc.stdout + proc.stderr  # progress logs go to stderr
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
{{/API}}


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
    bg = {**env, "APP_CMD": "sleep 30"}  # background start needs a process that stays up
    assert run("restart", env=bg).returncode == 0  # not running: app-only stop/start, no docker
    assert run("stop", env=bg).returncode == 0
    assert run("restart", "--all", env=bg).returncode == 0  # also bounces the stack
    assert run("stop", "--no-docker", env=bg).returncode == 0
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
    shutil.copy(START, target / "start.sh")
    env = {k: v for k, v in os.environ.items() if k not in ("APP_CMD", "DOCKER_PATH")}
    env["APP_CMD"] = "true"
    proc = subprocess.run([str(target / "start.sh"), "stop"], cwd=target, capture_output=True,
                          text=True, timeout=120, env=env)
    assert proc.returncode == 0, proc.stderr
    assert (target / ".env").is_file()
    assert (target / ".env").read_text() == "APP_HOST=127.0.0.1\n"


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_start_prints_interfaces(fake_docker):
    env, stack, _ = fake_docker
    proc = run("start", "--fg", "--skip-sync", env=env)
    out = proc.stdout + proc.stderr
{{#API}}
    for url in ("Swagger UI", "/openapi.json", "/redoc", "/health"):
        assert url in out, out
{{/API}}
{{^API}}
    assert "no HTTP interfaces" in out, out
{{/API}}
    assert "Docker UI" not in out  # DOCKER_UI_PORT unset
    proc = run("start", "--fg", "--skip-sync", env={**env, "DOCKER_UI_PORT": "8080"})
    assert "Docker UI: http://localhost:8080" in proc.stdout + proc.stderr


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
@pytest.mark.skipif((ROOT / ".run" / "app.pid").exists(), reason="app already running via start.sh")
def test_background_start_that_exits_immediately_fails():
    proc = run("start", "--skip-sync", "--no-docker", env={"APP_CMD": "false"})
    assert proc.returncode == 1
    assert "exited immediately" in proc.stderr
    assert not (ROOT / ".run" / "app.pid").exists()


def test_gitignore_ignores_run_dir():
    # A trailing `# comment` on a pattern line becomes part of the pattern.
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert ".run/" in lines
    assert not any("#" in line and not line.lstrip().startswith("#") for line in lines)
