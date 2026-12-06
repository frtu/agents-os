#!/usr/bin/env python3
"""llm-helper — inspect and use the local OpenAI-compatible LLM gateway.

stdlib only. Never prints config values: `config` shows WHICH variables
resolved and from where; the API key appears as a fingerprint only.

spec: skills/llm-helper/SKILL.md
"""

import argparse
import fnmatch
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

CONFIG_KEYS = (
    "SKILL_LLM_BASE_URL",
    "SKILL_LLM_API_KEY",
    "SKILL_LLM_MODEL",
)
KNOWN_ENV_FILES = [
    Path.cwd() / ".env",
    Path.cwd() / ".env.local",
    Path.home() / ".env",
    Path.home() / ".env.local",
]
FALLBACK_ENV_VARS = {
    "SKILL_LLM_BASE_URL": "OPENAI_BASE_URL",
    "SKILL_LLM_API_KEY": "OPENAI_API_KEY",
    "SKILL_LLM_MODEL": None,
}


def expand(value, environ):
    """Expand ${VAR} from already-set shell variables (shell values win)."""
    out, i = value, 0
    while True:
        start = out.find("${", i)
        if start == -1:
            return out
        end = out.find("}", start + 2)
        if end == -1:
            return out
        var = out[start + 2 : end]
        repl = environ.get(var, out[start : end + 1])
        out = out[:start] + repl + out[end + 1 :]
        i = start + len(repl)


def parse_env_file(path):
    """Minimal dotenv parser: KEY=VALUE lines, skip comments/blanks."""
    config = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return config
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        config[key.strip()] = value.strip().strip('"').strip("'")
    return config


def load_env_files(environ):
    """Merge .env files (cwd outward, then well-known paths). First hit wins."""
    merged = {}
    sources = {}
    candidates = []
    cwd = Path.cwd().resolve()
    for parent in [cwd, *cwd.parents]:
        candidates.append(parent / ".env")
    candidates.extend(KNOWN_ENV_FILES)
    seen = set()
    for candidate in candidates:
        if candidate in seen or not candidate.is_file():
            continue
        seen.add(candidate)
        filecfg = parse_env_file(candidate)
        for key in CONFIG_KEYS:
            if key in merged or not filecfg.get(key):
                continue
            value = expand(filecfg[key], environ)
            if value:
                merged[key] = value
                sources[key] = f"dotenv:{candidate}"
    return merged, sources


def resolve_config(environ=None):
    """Resolve base_url/api_key/model.

    Precedence: shell SKILL_LLM_* > dotenv SKILL_LLM_* > shell OPENAI_* fallback.
    """
    environ = os.environ if environ is None else environ
    config, source = {}, {}

    # 1. shell env
    for key in CONFIG_KEYS:
        if environ.get(key):
            config[key], source[key] = environ[key], f"env:{key}"

    # 2. .env files
    dotenv, dotenv_sources = load_env_files(environ)
    for key in CONFIG_KEYS:
        if key not in config and dotenv.get(key):
            config[key] = dotenv[key]
            source[key] = dotenv_sources[key]

    # 3. OPENAI_* fallback (last: a shell OPENAI_API_KEY may point at api.openai.com,
    #    not the gateway — only use it when no SKILL_LLM_* value was found anywhere)
    for key in CONFIG_KEYS:
        if key not in config:
            fallback = FALLBACK_ENV_VARS[key]
            if fallback and environ.get(fallback):
                config[key], source[key] = environ[fallback], f"env:{fallback}"

    base_url = (config.get("SKILL_LLM_BASE_URL") or "").rstrip("/")
    if base_url and not base_url.endswith("/v1"):
        base_url += "/v1"  # tolerate base URLs without the version path
    return {
        "base_url": base_url,
        "api_key": config.get("SKILL_LLM_API_KEY", ""),
        "model": config.get("SKILL_LLM_MODEL", ""),
        "source": source,
        "key_fingerprint": fingerprint(config.get("SKILL_LLM_API_KEY", "")),
    }


def fingerprint(value):
    if not value:
        return "(not set)"
    return "sha256:" + hashlib.sha256(value.encode()).hexdigest()[:16]


def trace_source(command, config):
    """One-line stderr trace: which env var / dotenv file each key came from."""
    parts = [f"{key} <- {config['source'].get(key, '(unset)')}" for key in CONFIG_KEYS]
    print(f"[{command}] " + " | ".join(parts), file=sys.stderr)


def api_request(base_url, api_key, path, payload=None, timeout=120):
    url = f"{base_url}{path}"
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")[:200]
        remedy = {401: "check SKILL_LLM_API_KEY", 404: f"check {url}"} .get(
            exc.code, "check base URL / model id"
        )
        sys.exit(f"error: HTTP {exc.code} from {url} ({body}) — {remedy}")
    except urllib.error.URLError as exc:
        sys.exit(f"error: cannot reach {url} ({exc.reason}) — check network/VPN")


def cmd_config(args):
    # spec: SKILL.md "config" — identity, never values: print WHICH variable
    # resolved, whether it is set, and where it came from. No values.
    config = resolve_config()
    resolved = {
        "SKILL_LLM_BASE_URL": config["base_url"],
        "SKILL_LLM_API_KEY": config["api_key"],
        "SKILL_LLM_MODEL": config["model"],
    }
    if args.json:
        print(json.dumps(
            {key: {"set": bool(value),
                   "source": config["source"].get(key, "(unset)")}
             for key, value in resolved.items()},
            indent=2, default=str))
        return
    for key, value in resolved.items():
        print(f"{key:20s} <- {config['source'].get(key, '(unset)')}"
              f"{'  [set]' if value else '  [unset]'}")


def cmd_models(args):
    config = resolve_config()
    data = api_request(config["base_url"], config["api_key"], "/models")
    models = sorted(m["id"] for m in data.get("data", []))
    if args.prefix:
        models = [m for m in models if fnmatch.fnmatch(m, f"{args.prefix}*")]
    if args.json:
        print(json.dumps(models, indent=2))
    else:
        print("\n".join(models))
        print(f"---\ntotal: {len(models)}")


def cmd_search(args):
    config = resolve_config()
    data = api_request(config["base_url"], config["api_key"], "/models")
    needle = args.query.lower()
    models = sorted(m["id"] for m in data.get("data", []) if needle in m["id"].lower())
    print("\n".join(models))
    print(f"---\nmatches for '{args.query}': {len(models)}")


def cmd_stats(args):
    config = resolve_config()
    data = api_request(config["base_url"], config["api_key"], "/models")
    groups = {}
    for m in data.get("data", []):
        provider = m["id"].split("/", 1)[0] if "/" in m["id"] else "(no prefix)"
        groups[provider] = groups.get(provider, 0) + 1
    for provider, count in sorted(groups.items(), key=lambda kv: -kv[1]):
        print(f"{count:5d}  {provider}")
    print(f"---\ntotal: {sum(groups.values())}")


def cmd_chat(args):
    config = resolve_config()
    prompt = Path(args.prompt[1:]).read_text() if args.prompt.startswith("@") else args.prompt
    messages = []
    if args.system:
        messages.append({"role": "system", "content": args.system})
    messages.append({"role": "user", "content": prompt})
    payload = {"model": args.model or config["model"], "messages": messages}
    if args.max_tokens:
        payload["max_tokens"] = args.max_tokens
    if args.temperature is not None:
        payload["temperature"] = args.temperature
    data = api_request(
        config["base_url"], config["api_key"], "/chat/completions", payload
    )
    if args.json:
        print(json.dumps(data, indent=2))
        return
    print(data["choices"][0]["message"]["content"])


def cmd_budget(args):
    config = resolve_config()
    # LiteLLM serves /key/info at the proxy root; some deployments put it under /v1.
    root = config["base_url"].rsplit("/v1", 1)[0]
    data, last_error = None, None
    for base in (root, config["base_url"]):
        try:
            data = api_request(base, config["api_key"], "/key/info")
            break
        except SystemExit as exc:  # 404 from the wrong base — try the next one
            last_error = exc
    if data is None:
        raise last_error
    info = data.get("info", data)
    spend = info.get("spend")
    budget = info.get("max_budget")
    remaining = budget - spend if (budget is not None and spend is not None) else None
    if args.json:
        print(json.dumps(data, indent=2))
        return
    print("LiteLLM Key Budget")
    print("------------------------------")
    print(f"  Spent:      ${spend:.2f}" if spend is not None else "  Spent:      ?")
    print(f"  Budget:     {'unlimited' if budget is None else f'${budget:.2f}'}")
    if remaining is not None:
        print(f"  Remaining:  ${remaining:.2f}")
    if info.get("block_reset_at"):
        print(f"  Resets:     {info['block_reset_at']}")
    if args.remaining:
        if remaining is None:
            sys.exit("error: budget is unlimited or unknown — cannot compare")
        if remaining <= 0:
            sys.exit("error: budget exhausted (remaining <= 0)")
        print(f"ok: ${remaining:.2f} remaining")


def cmd_model_info(args):
    config = resolve_config()
    data = api_request(config["base_url"], config["api_key"], "/models")
    for m in data.get("data", []):
        if m["id"] == args.model_id:
            if args.json:
                print(json.dumps(m, indent=2))
            else:
                for k, v in sorted(m.items()):
                    print(f"{k}: {v}")
            return
    sys.exit(f"error: model '{args.model_id}' not found — run 'models' to list ids")


def main():
    parser = argparse.ArgumentParser(prog="llm_helper", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("config", help="show resolved config")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("models", help="list all model ids")
    p.add_argument("--json", action="store_true")
    p.add_argument("--prefix", help="fnmatch prefix filter, e.g. vertex_ai/")
    p.set_defaults(func=cmd_models)

    p = sub.add_parser("search", help="search model ids by substring")
    p.add_argument("query")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("stats", help="count models per provider prefix")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("chat", help="one-shot chat completion")
    p.add_argument("prompt", help="prompt text, or @file to read from file")
    p.add_argument("--model", help="model id (default: configured SKILL_LLM_MODEL)")
    p.add_argument("--system", help="optional system prompt")
    p.add_argument("--max-tokens", type=int)
    p.add_argument("--temperature", type=float)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_chat)

    p = sub.add_parser("budget", help="key spend vs budget (LiteLLM /key/info)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--remaining", action="store_true",
                   help="check remaining budget: exit 0 with 'ok: $X' if > 0, non-zero otherwise")
    p.set_defaults(func=cmd_budget)

    p = sub.add_parser("model-info", help="metadata for one model")
    p.add_argument("model_id")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_model_info)

    args = parser.parse_args()
    if args.command != "config":  # `config` already prints sources
        trace_source(args.command, resolve_config())
    args.func(args)


if __name__ == "__main__":
    main()
