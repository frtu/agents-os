---
name: change-management-7-diff
description: >
  Create a diff patch file from current changes. Uses --staged if staged changes
  exist, otherwise exports unstaged changes. Use when the user says "create patch",
  "export diff", "save changes to patch", or wants to preserve local changes.
allowed-tools: Bash Read
version: 0.2.0
---

# Change Management: Diff (export patch)

Export current git changes to a local `.patch` file for later application.

## When to Use

Call this skill when:
- User wants to save local changes before switching branches
- User wants to share a diff without committing
- User wants a backup of in-progress work
- User says "create patch", "export diff", "save patch"

## Input Parameters

| Parameter     | Description                                                                                                        | Required | Default                                        |
| ------------- | ------------------------------------------------------------------------------------------------------------------ | -------- | ---------------------------------------------- |
| `output_path` | Directory path where the `.patch` file will be written                                                             | No       | `$CHANGE_MANAGEMENT_REPO_PATH`, else `.` (cwd) |
| `extension`   | Extra extension added after `.patch`, any value (`txt` → `.patch.txt`). Only when the user explicitly asks for one | No       | none                                           |

**Patch directory resolution** (precedence, highest first):

1. **`output_path` parameter** (ephemeral) — use it if the caller passed one.
2. **`$CHANGE_MANAGEMENT_REPO_PATH`** (durable env var) — else use it if set and non-empty.
3. **Current folder** (`.`) — fallback only when neither above is configured.

## Workflow

### 1. Run the export script

The script does the whole workflow — resolves the output directory, picks
staged vs unstaged mode, writes `{timestamp}.patch`, validates it is
non-empty, and prints the resolved path on its last line:

```bash
<skills-dir>/change-management-7-diff/scripts/export_patch.sh [--repo DIR] [--ext EXT] [--dry-run]
```

Only add a positional `OUTPUT_DIR` when the user explicitly names a folder;
omitting it lets `$CHANGE_MANAGEMENT_REPO_PATH` apply.

| Argument | Meaning |
| --- | --- |
| `OUTPUT_DIR` | Overrides the output directory for this run. **Omit unless the user explicitly asks for a folder** — an explicit argument always overrides `$CHANGE_MANAGEMENT_REPO_PATH` |
| `--repo DIR` | Repository the diff is taken from (default: current directory) |
| `--ext EXT` | Adds an extension after `.patch`, with or without its dot. Default: none |
| `--dry-run` | Prints the mode and path, writes nothing |

Exit codes: `0` patch written · `1` no changes to export · `2` bad usage, or git or the disk refused.

### 2. Report Results

Quote the script's last line verbatim:

```
Patch exported: {the path the script printed}
Mode: {staged | unstaged}
Size: {size the script printed}

To apply later:
  /change-management-8-apply {patch-file}

To apply manually:
  git apply {patch-file}
```

## Rules

- **Never hand-write the export command.** Do not run `git diff > some/path`
  yourself: typing the path is how the resolved directory gets replaced by the
  repo folder and the patch lands in the wrong place. The script is the only
  writer; run it again with an explicit `OUTPUT_DIR` argument if the user asks
  for a different location.
- **Never pass a positional `OUTPUT_DIR` when the target is `$CHANGE_MANAGEMENT_REPO_PATH`.**
  An explicit argument always overrides the env var
  (`OUTPUT_DIR="${OUTPUT_DIR:-${CHANGE_MANAGEMENT_REPO_PATH:-.}}"`). To target
  the configured folder, omit the argument entirely.
- **No extra extension by default.** Pass `--ext` only when the user names an
  extension in the request; never infer one from the output folder or its files.
- **Quote the path back from the script output**, not from what you expected
  it to be. If it does not start with the requested directory, say so.

## Edge Cases

**No changes:** The script exits 1 with "No changes to export" and writes nothing.

**Output path doesn't exist:** The script creates it (`mkdir -p`).

**Mixed staged/unstaged:** Only exports one type (staged takes precedence). If user has both and wants all changes, they should stage everything first or run the skill twice with different modes.

## Integration

This skill pairs with `/change-management-8-apply`:

```
/change-management-7-diff
    ↓ (creates a .patch file)
... time passes, branch switches, etc ...
    ↓
/change-management-8-apply {patch-file}
    ↓ (restores changes)
```
