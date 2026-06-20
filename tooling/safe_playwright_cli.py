#!/usr/bin/env python3
"""Run the cached Playwright CLI without network-backed npx installs.

The Codex Playwright helper uses `npx --package @playwright/cli`, which may try
to resolve npm metadata before running. In restricted-network environments that
can hang until DNS fails. This wrapper only uses an already cached CLI binary and
applies a short timeout so UI smoke checks fail fast.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys


DEFAULT_TIMEOUT_SECONDS = 12.0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("Usage: safe_playwright_cli.py [--timeout SECONDS] -- <playwright-cli args>", file=sys.stderr)
        return 2

    cli_bin = Path(args.bin).expanduser() if args.bin else find_cached_cli()
    if not cli_bin or not cli_bin.exists():
        print(
            "Playwright CLI is not cached locally. Refusing to call npx because network resolution can hang.",
            file=sys.stderr,
        )
        return 127

    try:
        completed = subprocess.run(
            [str(cli_bin), *command],
            check=False,
            timeout=args.timeout,
        )
    except subprocess.TimeoutExpired:
        print(
            f"Playwright CLI timed out after {args.timeout:g}s: {' '.join(command)}",
            file=sys.stderr,
        )
        return 124
    return completed.returncode


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run cached playwright-cli with a fail-fast timeout.")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--bin", help="Explicit path to cached playwright-cli binary.")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    return parser.parse_args(argv)


def find_cached_cli() -> Path | None:
    explicit = os.environ.get("PLAYWRIGHT_CLI_BIN")
    if explicit:
        return Path(explicit).expanduser()

    npx_root = Path.home() / ".npm" / "_npx"
    candidates = sorted(npx_root.glob("*/node_modules/.bin/playwright-cli"))
    for candidate in candidates:
        if candidate.exists() and os.access(candidate, os.X_OK):
            return candidate
    return None


if __name__ == "__main__":
    sys.exit(main())
