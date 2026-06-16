"""Resolve the absolute prepared `.tar` workload path for one XZ run.

This helper reads a per-run `run-spec.json` and expands the relative workload
path against the shared `workloads/` directory on the VM. The current runner
contract assumes that workloads are already prepared `.tar` files.

Inputs:
- `--run-spec`: path to the per-run `run-spec.json`
- `--workloads-dir`: root directory that contains the workload corpus files

Output:
- prints the absolute workload path to stdout
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the CLI for resolving one workload path."""

    parser = argparse.ArgumentParser(description="Resolve the workload source path for one XZ run.")
    parser.add_argument("--run-spec", type=Path, required=True, help="Path to run-spec.json.")
    parser.add_argument(
        "--workloads-dir",
        type=Path,
        required=True,
        help="Root directory that contains the workload corpus files.",
    )
    return parser


def main() -> int:
    """Read run metadata and print the absolute workload source path."""

    args = build_argument_parser().parse_args()
    payload = json.loads(args.run_spec.read_text(encoding="utf-8"))
    workload_path = args.workloads_dir / payload["relative_workload_path"]
    print(workload_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
