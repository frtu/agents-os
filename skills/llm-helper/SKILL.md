---
name: llm-helper
description: >
  Inspect and use the local OpenAI-compatible LLM gateway. Use when
  the user asks to "list available LLM models", "what models can I use",
  "check my LLM config", "test an LLM model", "which model for coding",
  "LLM spend / budget", or wants to send a quick one-off chat completion to
  any gateway model. Discovers config from .env files (SKILL_LLM_* /
  OPENAI_* keys) and queries the gateway's /models and /chat/completions.
compatibility: Requires curl and python3 (stdlib only)
metadata:
  version: "0.1.0"
---

# LLM Helper

Toolkit for the local OpenAI-compatible LLM gateway:
list/search models, smoke-test a model with a chat completion, check key
spend/budget, and resolve the configured base URL / API key / default model.

## Prerequisites

```bash
bash scripts/doctor.sh
```

## Configuration resolution

All scripts resolve config in this order (first hit wins):

1. Shell env vars `SKILL_LLM_BASE_URL` / `SKILL_LLM_API_KEY` / `SKILL_LLM_MODEL`
   (falling back to `OPENAI_BASE_URL` / `OPENAI_API_KEY`)
2. `.env` file, looked up outward from the current directory, then these
   well-known files: `./.env`, `./.env.local`, `~/.env`, `~/.env.local`. 
   The first file found is loaded.
3. `${VAR}` references inside the .env value expand from already-set shell
   variables (matches how `start.sh` eval's .env)

Override anything explicitly:

```bash
export SKILL_LLM_BASE_URL=https://.../v1 SKILL_LLM_API_KEY=sk-...
```

## Commands

All commands are `python3 scripts/llm_helper.py <command> [args]`:

```bash
# Show resolved config — WHICH variable resolved, from where, and whether it
# is set ([set]/[unset]). Values are never printed (key = sha256 fingerprint).
python3 scripts/llm_helper.py config [--json]

# List all models (one per line, sorted). --json for raw JSON; --prefix to filter
python3 scripts/llm_helper.py models [--json] [--prefix vertex_ai/]

# Search models by substring (case-insensitive)
python3 scripts/llm_helper.py search glm

# Count models grouped by provider prefix
python3 scripts/llm_helper.py stats

# One-shot chat completion against any model (defaults to configured model).
# PROMPT is a literal string, or @file to read the prompt from a file.
python3 scripts/llm_helper.py chat "Say hi in 3 words" [--model ID] [--system TEXT] [--json]

# Key info: spend, budget, remaining, reset (LiteLLM /key/info; best-effort)
python3 scripts/llm_helper.py budget [--json]

# Check remaining budget: prints "ok: $X remaining", exit 0 if > 0, non-zero if exhausted
python3 scripts/llm_helper.py budget --remaining

# Model metadata (max tokens, pricing) when the gateway serves it
python3 scripts/llm_helper.py model-info <model-id> [--json]
```

## Examples

```bash
python3 scripts/llm_helper.py models --prefix fireworks_ai/
python3 scripts/llm_helper.py chat "2+2?" --model fireworks_ai/glm-5p3-flash
python3 scripts/llm_helper.py chat @prompt.txt --system "Answer as JSON"
```

## Notes

- No config values are ever printed: `config` shows which variable resolved,
  its source (`env:VAR` or `dotenv:path`), and `[set]`/`[unset]` — so output is
  safe to paste into tickets or share. The API key additionally shows only as a
  sha256 fingerprint.
- `budget` needs the LiteLLM admin-style `/key/info` endpoint; other commands
  work on any OpenAI-compatible gateway.
- Errors (401/404/network) print a one-line remedy to stderr and exit non-zero.
