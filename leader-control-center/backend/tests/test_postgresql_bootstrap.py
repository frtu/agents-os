"""postgresql_bootstrap.sh (project root) — switch to the PostgreSQL store (spec 004):
.env from the example, DATABASE_URL uncommented, role/db bootstrap, migrations.

Offline: the script runs in a temp copy of the backend/ + scripts/ layout, with
a stub migration/000_bootstrap.sh and shim `docker` / `uv` on PATH that record
their calls, so the real .env and database are never touched."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
URL = "postgresql://lcc:lcc@localhost:5432/lcc"


@pytest.fixture
def tree(tmp_path: Path) -> dict:
    root = tmp_path / "lcc"
    backend, scripts, bin_dir = root / "backend", root / "scripts", tmp_path / "bin"
    for d in (backend / "migration", scripts, bin_dir):
        d.mkdir(parents=True)
    shutil.copy(BACKEND.parent / "postgresql_bootstrap.sh", root)
    shutil.copy(BACKEND / ".env.example", backend)
    shutil.copy(BACKEND.parent / "scripts" / "start-lib.sh", scripts)

    calls = tmp_path / "calls.log"
    stub = backend / "migration" / "000_bootstrap.sh"
    stub.write_text(f'#!/bin/sh\necho "bootstrap" >> "{calls}"\nexit "${{BOOTSTRAP_RC:-0}}"\n')
    (bin_dir / "docker").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "uv").write_text(
        f'#!/bin/sh\necho "uv $* DATABASE_URL=$DATABASE_URL" >> "{calls}"\nexit "${{MIGRATE_RC:-0}}"\n'
    )
    for f in (stub, bin_dir / "docker", bin_dir / "uv", root / "postgresql_bootstrap.sh"):
        f.chmod(0o755)

    env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
    return {"root": root, "env": env, "calls": calls, "dotenv": backend / ".env"}


def run(tree: dict, *args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(tree["root"] / "postgresql_bootstrap.sh"), *args],
        capture_output=True, text=True, timeout=60, env={**tree["env"], **env},
    )


def calls(tree: dict) -> list[str]:
    return tree["calls"].read_text().splitlines() if tree["calls"].exists() else []


def active_urls(path: Path) -> list[str]:
    return [line for line in path.read_text().splitlines() if line.startswith("DATABASE_URL=")]


def test_example_keeps_postgres_off_by_default() -> None:
    # The example stays SQLite; the script is the switch.
    text = (BACKEND / ".env.example").read_text()
    assert f"# DATABASE_URL={URL}" in text
    assert not any(line.startswith("DATABASE_URL=") for line in text.splitlines())


def test_creates_env_uncomments_and_migrates(tree: dict) -> None:
    res = run(tree)
    assert res.returncode == 0, res.stderr
    assert active_urls(tree["dotenv"]) == [f"DATABASE_URL={URL}"]
    log = calls(tree)
    assert log[0] == "bootstrap"  # role + db before migrations
    assert log[1] == f"uv run python -m migration.run DATABASE_URL={URL}"


def test_existing_env_is_kept_and_only_the_line_uncommented(tree: dict) -> None:
    tree["dotenv"].write_text(f"PORT=9999\n# note\n#  DATABASE_URL={URL}\nHOST=127.0.0.1\n")
    assert run(tree).returncode == 0
    assert tree["dotenv"].read_text() == f"PORT=9999\n# note\nDATABASE_URL={URL}\nHOST=127.0.0.1\n"


def test_missing_line_is_added_from_example(tree: dict) -> None:
    tree["dotenv"].write_text("PORT=9999\n")
    assert run(tree).returncode == 0
    assert active_urls(tree["dotenv"]) == [f"DATABASE_URL={URL}"]
    assert tree["dotenv"].read_text().startswith("PORT=9999\n")


def test_rerun_is_idempotent(tree: dict) -> None:
    assert run(tree).returncode == 0
    first = tree["dotenv"].read_text()
    assert run(tree).returncode == 0
    assert tree["dotenv"].read_text() == first
    assert active_urls(tree["dotenv"]) == [f"DATABASE_URL={URL}"]


def test_custom_url_in_env_is_used(tree: dict) -> None:
    custom = "postgresql://lcc:lcc@db.internal:5433/lcc"
    tree["dotenv"].write_text(f"DATABASE_URL={custom}\n")
    assert run(tree).returncode == 0
    assert any(c.endswith(f"DATABASE_URL={custom}") for c in calls(tree))


@pytest.mark.parametrize(("var", "step"), [("BOOTSTRAP_RC", "bootstrap"), ("MIGRATE_RC", "migrate")])
def test_failing_step_fails_the_script(tree: dict, var: str, step: str) -> None:
    res = run(tree, **{var: "1"})
    assert res.returncode != 0
    if step == "bootstrap":  # migrations never run after a failed bootstrap
        assert not any(c.startswith("uv ") for c in calls(tree))


def test_help_and_unknown_option(tree: dict) -> None:
    assert run(tree, "--help").returncode == 0
    assert "DATABASE_URL" in run(tree, "--help").stdout
    assert run(tree, "--bogus").returncode == 2
    assert calls(tree) == []
