"""Execute one XZ command wrapped by GNU time.

This helper exists so the shell runner does not need embedded Python for the
actual timed subprocess invocation. It expects GNU time to be available at the
given path and exits with the same return code as the XZ process.

Inputs:
- `--time-bin`: path to GNU time
- `--time-output`: target file for the GNU time CSV output
- `--xz-bin`: path to the xz executable
- `--input-path`: scratch-local input file to compress
- `--xz-args-json`: JSON array with the concrete XZ CLI arguments
"""

from __future__ import annotations

import argparse
import json
import subprocess


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the CLI for the timed XZ subprocess wrapper."""

    parser = argparse.ArgumentParser(description="Run xz under GNU time.")
    parser.add_argument("--time-bin", required=True, help="Path to GNU time.")
    parser.add_argument("--time-output", required=True, help="Path to the GNU time output CSV file.")
    parser.add_argument("--xz-bin", required=True, help="Path to the xz executable.")
    parser.add_argument("--input-path", required=True, help="Scratch-local input file path.")
    parser.add_argument("--xz-args-json", required=True, help="JSON array with the concrete XZ CLI arguments.")
    return parser


def main() -> int:
    """Run the configured XZ command and return its exit code."""

    args = build_argument_parser().parse_args()
    xz_args = json.loads(args.xz_args_json)
    command = [
        args.time_bin,
        "--format=%e,%S,%U,%M,%t,%K",
        "--output",
        args.time_output,
        args.xz_bin,
        *xz_args,
        args.input_path,
    ]
    completed = subprocess.run(command, check=False)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
