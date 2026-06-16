"""Build the compact measurement.json artifact for one XZ run.

This helper combines:
- the per-run metadata from `run-spec.json`
- the workload metadata from `workload-spec.json`
- the GNU time CSV output
- the measured input/output sizes from the shell runner

into the single compact `measurement.json` artifact stored next to the energy
results.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the CLI for building one measurement.json file."""

    parser = argparse.ArgumentParser(description="Write measurement.json for one XZ run.")
    parser.add_argument("--run-id", required=True, help="Run identifier.")
    parser.add_argument("--config-id", required=True, help="Configuration identifier.")
    parser.add_argument("--workload-id", required=True, help="Workload identifier.")
    parser.add_argument("--run-spec", type=Path, required=True, help="Path to run-spec.json.")
    parser.add_argument("--workload-spec", type=Path, required=True, help="Path to workload-spec.json.")
    parser.add_argument("--time-csv", type=Path, required=True, help="Path to the GNU time output CSV.")
    parser.add_argument("--output-work-path", type=Path, required=True, help="Path to the scratch-local .xz output.")
    parser.add_argument(
        "--prepared-input-path",
        type=Path,
        required=True,
        help="Path to the scratch-local .tar input file that was passed to xz.",
    )
    parser.add_argument("--input-size-bytes", type=int, required=True, help="Measured input size in bytes.")
    parser.add_argument("--output-size-bytes", type=int, required=True, help="Measured output size in bytes.")
    parser.add_argument("--measurement-path", type=Path, required=True, help="Target measurement.json path.")
    return parser


def main() -> int:
    """Read run artifacts and write the final measurement.json file."""

    args = build_argument_parser().parse_args()

    run_spec = json.loads(args.run_spec.read_text(encoding="utf-8"))
    workload_spec = json.loads(args.workload_spec.read_text(encoding="utf-8"))
    time_csv = args.time_csv.read_text(encoding="utf-8").strip()
    parts = [part.strip() for part in time_csv.split(",")]
    if len(parts) != 6:
        raise ValueError(f"Expected 6 GNU time fields, got {parts!r}")

    measurement = {
        "run_id": args.run_id,
        "config_id": args.config_id,
        "workload_id": args.workload_id,
        "input_size_bytes": args.input_size_bytes,
        "output_size_bytes": args.output_size_bytes,
        "time": {
            "wall_clock_seconds": float(parts[0]),
            "kernel_seconds": float(parts[1]),
            "user_seconds": float(parts[2]),
            "max_resident_set_size_kib": int(float(parts[3])),
            "avg_resident_set_size_kib": int(float(parts[4])),
            "avg_memory_use_kib": int(float(parts[5])),
            "raw_csv": time_csv,
        },
        "output_file_name": args.output_work_path.name,
        "prepared_input_file_name": args.prepared_input_path.name,
        "source_name": workload_spec["source_name"],
        "relative_workload_path": workload_spec["relative_workload_path"],
        "xz_args": run_spec["xz_args"],
        "feature_values": run_spec["feature_values"],
    }

    args.measurement_path.write_text(
        json.dumps(measurement, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
