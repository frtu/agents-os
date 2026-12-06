"""Standalone CLI entry point: `uv run scheduler-worker` or `python -m workers` (spec 007 FR-7)."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
import sys
from collections.abc import Sequence
from pathlib import Path

from workers.config import WorkersConfigError, load_agent_folder, load_workers_config
from workers.runner import run_agent_worker


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scheduler-worker",
        description="Run a Temporal activity or full skill worker for any agent folder.",
    )
    parser.add_argument(
        "--dir",
        dest="folder",
        default=".",
        help="Target agent folder (reads optional .env, AGENTS.md, skills/). Default: current directory.",
    )
    parser.add_argument(
        "--mode",
        choices=("activity", "full"),
        default="activity",
        help="Worker mode: 'activity' (activity-only, default for remote agent folders) or 'full' (workflows + activities).",
    )
    parser.add_argument(
        "--config",
        dest="config_path",
        default=None,
        help="Optional path to local workers.json (used in 'full' mode or with --list-activities).",
    )
    parser.add_argument(
        "--list-activities",
        action="store_true",
        help="Print discovered agents/activities catalog as JSON and exit.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    target = Path(args.folder).expanduser().resolve()

    try:
        if args.list_activities:
            if args.mode == "full" or args.config_path is not None:
                cfg = load_workers_config(local_dir=target, config_path=args.config_path)
                payload = {
                    "simple_mode": cfg.is_simple_mode,
                    "catalog": cfg.catalog(),
                }
            else:
                folder = load_agent_folder(target, is_local=False)
                payload = {
                    "simple_mode": False,
                    "catalog": [folder.to_activity_descriptor().to_catalog_dict()],
                }
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
    except WorkersConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    async def _run() -> None:
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except NotImplementedError:
                pass
        await run_agent_worker(
            target,
            mode=args.mode,
            config_path=args.config_path,
            stop_event=stop_event,
        )

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        return 0
    except WorkersConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
