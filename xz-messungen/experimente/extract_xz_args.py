"""Extract the concrete XZ CLI arguments for one run.

This helper reads the per-run `run-spec.json` and prints the `xz_args` array
as JSON so the shell runner can pass it across process boundaries without
re-implementing the parsing logic in Bash.

Inputs:
- `--run-spec`: path to the per-run `run-spec.json`

Output:
- prints a JSON array with the concrete XZ CLI arguments to stdout
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the CLI for extracting one XZ argument list."""

    parser = argparse.ArgumentParser(description="Extract xz_args from run-spec.json.")
    parser.add_argument("--run-spec", type=Path, required=True, help="Path to run-spec.json.")
    return parser


def main() -> int:
    """Load the run spec and print the XZ CLI argument array as JSON."""

    args = build_argument_parser().parse_args()
    payload = json.loads(args.run_spec.read_text(encoding="utf-8"))
    print(json.dumps(payload["xz_args"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
