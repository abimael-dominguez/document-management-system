#!/usr/bin/env python3
"""Validate a Bindex source JSON file before building Property Graph CSVs.

Usage:
    python3 tooling/validate_source_json.py data/input/source_dummy_sample_v2.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.application.services.source_validator import DEFAULT_CATALOGS_DIR, validate_source_file


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate a Bindex source JSON file.")
    parser.add_argument("source", type=Path, help="Path to the source JSON file.")
    parser.add_argument("--catalogs-dir", type=Path, default=DEFAULT_CATALOGS_DIR)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    result = validate_source_file(args.source, catalogs_dir=args.catalogs_dir)
    if result.ok:
        print(f"OK: {args.source}")
        return 0

    print(f"INVALID: {args.source}", file=sys.stderr)
    for error in result.errors:
        print(f"- {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
