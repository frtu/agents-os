"""Locate the vault root when wiki/ and raw/ live under <workspace>/vault/ (shared by both scripts)."""

import os
import sys

VAULT_DIR = "vault"


def strip_vault(path):
    """'vault/wiki/x.md' → 'wiki/x.md'; other paths unchanged."""
    return path[len(VAULT_DIR) + 1:] if path.startswith(VAULT_DIR + "/") else path


def enter_vault(repo, log, enabled=True):
    """Return (repo, log, entered), switching into <workspace>/vault when the log is only found there.

    A log at <repo>/<log> wins, unless `log` itself names vault/. No file is ever moved.
    """
    inner = os.path.join(repo, VAULT_DIR)
    inner_log = strip_vault(log)
    root_has_log = inner_log == log and os.path.isfile(os.path.join(repo, log))
    if not enabled or root_has_log or not os.path.isfile(os.path.join(inner, inner_log)):
        return repo, log, False
    print(f"vault layout: using {inner} as repo; output paths are relative to it", file=sys.stderr)
    return inner, inner_log, True
