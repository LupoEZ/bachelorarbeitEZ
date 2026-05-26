"""Vorstudie orchestrator: messplan CSV -> per-run PostgreSQL config + run_ids.txt + Slurm array submit.

This script is intended to run on the VM (where `sbatch` is available).
It reads a messplan CSV (one row = one run), creates a stable `run_id` per row,
materializes the per-run `util-generated/postgresql.conf`, writes `run_ids.txt`
(one run_id per line, stable order), and can submit a single Slurm job array.

Important: For the Vorstudie we do NOT generate per-run OLTPBench XML.
The runner script is expected to derive the benchmark/template path from `run_id`.

Python compatibility: 3.10+
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class RunSpec:
    """A single run definition derived from one CSV row."""

    run_id: str
    config_id: str
    workload_id: str
    benchmark: str
    xml_template: str
    pg_conf_lines: List[str]


_BOOL_KEYS_TO_PG_PARAMS: Dict[str, str] = {
    "fsync": "fsync",
    "synchronousCommit": "synchronous_commit",
    "fullPageWrites": "full_page_writes",
    "trackActivities": "track_activities",
    "trackCounts": "track_counts",
}

_MEM_KEYS_TO_PG_PARAMS: Dict[str, str] = {
    "sharedBuffers": "shared_buffers",
    "tempBuffers": "temp_buffers",
    "workMem": "work_mem",
}


def _utc_now_iso() -> str:
    return _dt.datetime.now(tz=_dt.timezone.utc).replace(microsecond=0).isoformat()


def _boolish_to_on_off(value: str) -> str:
    raw = value.strip().lower()
    if raw in {"1", "true", "t", "yes", "y", "on"}:
        return "on"
    if raw in {"0", "false", "f", "no", "n", "off"}:
        return "off"
    raise ValueError(f"Expected boolish value (0/1, true/false, on/off), got: {value!r}")


def _mb_value_to_pg_string(value: str) -> str:
    raw = value.strip()
    number = float(raw)
    if number.is_integer():
        return f"{int(number)}MB"
    return f"{number}MB"


def _build_pg_conf_lines(row: Dict[str, str]) -> List[str]:
    lines: List[str] = []

    for csv_key, pg_param in _BOOL_KEYS_TO_PG_PARAMS.items():
        if csv_key not in row:
            raise KeyError(f"Missing column in messplan CSV: {csv_key}")
        lines.append(f"{pg_param}={_boolish_to_on_off(row[csv_key])}")

    for csv_key, pg_param in _MEM_KEYS_TO_PG_PARAMS.items():
        if csv_key not in row:
            raise KeyError(f"Missing column in messplan CSV: {csv_key}")
        lines.append(f"{pg_param}={_mb_value_to_pg_string(row[csv_key])}")

    return lines


def _parse_run_spec(row: Dict[str, str]) -> RunSpec:
    for required in ("config_id", "workload_id", "benchmark", "xml_template"):
        if required not in row:
            raise KeyError(f"Missing column in messplan CSV: {required}")

    config_id = row["config_id"].strip()
    workload_id = row["workload_id"].strip()
    benchmark = row["benchmark"].strip()
    xml_template = row["xml_template"].strip()

    if not config_id:
        raise ValueError("Empty config_id")
    if not workload_id:
        raise ValueError("Empty workload_id")

    run_id = f"{config_id}__{workload_id}"

    pg_conf_lines = _build_pg_conf_lines(row)

    return RunSpec(
        run_id=run_id,
        config_id=config_id,
        workload_id=workload_id,
        benchmark=benchmark,
        xml_template=xml_template,
        pg_conf_lines=pg_conf_lines,
    )


def _read_messplan(csv_path: Path) -> List[RunSpec]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header")

        run_specs: List[RunSpec] = []
        for idx, row in enumerate(reader, start=2):
            try:
                run_specs.append(_parse_run_spec(row))
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(f"Failed to parse CSV row at line {idx}") from exc

    run_ids = [rs.run_id for rs in run_specs]
    duplicates = {rid for rid in run_ids if run_ids.count(rid) > 1}
    if duplicates:
        dup_str = ", ".join(sorted(duplicates))
        raise ValueError(f"Duplicate run_id(s) detected: {dup_str}")

    return run_specs


def _ensure_run_layout(root: Path, run_id: str) -> Tuple[Path, Path, Path]:
    run_dir = root / "results" / run_id
    util_generated_dir = run_dir / "util-generated"
    results_dir = run_dir / "results"
    logs_dir = run_dir / "logs"

    util_generated_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    return run_dir, util_generated_dir, logs_dir


def _write_text_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _materialize_pg_conf(root: Path, spec: RunSpec) -> Path:
    _, util_dir, _ = _ensure_run_layout(root, spec.run_id)
    conf_path = util_dir / "postgresql.conf"
    content = "\n".join(spec.pg_conf_lines) + "\n"
    _write_text_file(conf_path, content)
    return conf_path


def _write_run_ids(root: Path, run_specs: Sequence[RunSpec]) -> Path:
    run_ids_path = root / "run_ids.txt"
    content = "\n".join(rs.run_id for rs in run_specs) + "\n"
    _write_text_file(run_ids_path, content)
    return run_ids_path


def _write_array_wrapper(root: Path) -> Path:
    wrapper_path = root / "array_wrapper.sh"
    wrapper = """#!/bin/bash
set -euo pipefail

RUN_IDS_FILE="$1"
RUNNER_SCRIPT="$2"

if [[ ! -f "$RUN_IDS_FILE" ]]; then
  echo "ERROR: run_ids file not found: $RUN_IDS_FILE" >&2
  exit 2
fi
if [[ ! -f "$RUNNER_SCRIPT" ]]; then
  echo "ERROR: runner script not found: $RUNNER_SCRIPT" >&2
  exit 2
fi

RUN_ID=$(sed -n "$((SLURM_ARRAY_TASK_ID + 1))p" "$RUN_IDS_FILE")
if [[ -z "${RUN_ID:-}" ]]; then
  echo "ERROR: Could not map SLURM_ARRAY_TASK_ID=$SLURM_ARRAY_TASK_ID to a run_id" >&2
  exit 2
fi

echo "=== RUN_ID: $RUN_ID ==="

bash "$RUNNER_SCRIPT" "$RUN_ID"
"""
    _write_text_file(wrapper_path, wrapper)
    wrapper_path.chmod(0o755)
    return wrapper_path


def _parse_sbatch_job_id(stdout: str) -> Optional[int]:
    # Typical: "Submitted batch job 123456"
    match = re.search(r"Submitted\s+batch\s+job\s+(\d+)", stdout)
    if not match:
        return None
    return int(match.group(1))


def _submit_array(
    *,
    root: Path,
    run_ids_path: Path,
    wrapper_path: Path,
    runner_script: Path,
    concurrency: int,
    sbatch_options: Sequence[str],
    dry_run: bool,
) -> Dict[str, Any]:
    run_ids = run_ids_path.read_text(encoding="utf-8").splitlines()
    n = len([x for x in run_ids if x.strip()])
    if n <= 0:
        raise ValueError("run_ids.txt is empty; nothing to submit")

    array_logs_dir = root / "results" / "array-logs"
    array_logs_dir.mkdir(parents=True, exist_ok=True)

    array_range = f"0-{n-1}%{concurrency}"

    cmd: List[str] = [
        "sbatch",
        f"--array={array_range}",
        f"--output={array_logs_dir}/%A_%a.out",
        f"--error={array_logs_dir}/%A_%a.err",
    ]
    cmd.extend(sbatch_options)
    cmd.extend([str(wrapper_path), str(run_ids_path), str(runner_script)])

    meta: Dict[str, Any] = {
        "created_utc": _utc_now_iso(),
        "root": str(root),
        "run_ids_file": str(run_ids_path),
        "array_wrapper": str(wrapper_path),
        "runner_script": str(runner_script),
        "n_runs": n,
        "concurrency": concurrency,
        "sbatch_cmd": cmd,
        "dry_run": dry_run,
    }

    if dry_run:
        return meta

    completed = subprocess.run(cmd, check=True, capture_output=True, text=True)
    meta["sbatch_stdout"] = completed.stdout.strip()
    meta["sbatch_stderr"] = completed.stderr.strip()
    meta["job_id"] = _parse_sbatch_job_id(completed.stdout)
    return meta


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Vorstudie orchestrator: generate per-run PostgreSQL configs and submit a Slurm job array.",
    )
    default_messplan = Path(__file__).with_name("messplan_vorstudie.csv")

    parser.add_argument(
        "--messplan",
        type=Path,
        default=default_messplan,
        help=f"Path to messplan CSV (default: {default_messplan})",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(os.environ.get("HOME", ".")) / "postgresql-measurements",
        help="Root directory on the VM where <run_id>/ folders will be created (default: $HOME/postgresql-measurements)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=3,
        help="Slurm job-array concurrency limit (default: 3)",
    )
    parser.add_argument(
        "--runner-script",
        type=Path,
        required=True,
        help="Path to the runner script on the VM. The array wrapper will call: bash <runner> <run_id>",
    )
    parser.add_argument(
        "--sbatch-option",
        action="append",
        default=[],
        help="Extra option forwarded to sbatch (repeatable), e.g. --sbatch-option=--partition=edison5a",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate files but do not call sbatch.",
    )

    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.concurrency <= 0:
        raise ValueError("--concurrency must be >= 1")

    run_specs = _read_messplan(args.messplan)

    args.root.mkdir(parents=True, exist_ok=True)

    for spec in run_specs:
        _materialize_pg_conf(args.root, spec)

    run_ids_path = _write_run_ids(args.root, run_specs)
    wrapper_path = _write_array_wrapper(args.root)

    submit_meta = _submit_array(
        root=args.root,
        run_ids_path=run_ids_path,
        wrapper_path=wrapper_path,
        runner_script=args.runner_script,
        concurrency=args.concurrency,
        sbatch_options=args.sbatch_option,
        dry_run=args.dry_run,
    )

    submit_meta_path = args.root / "submit_meta.json"
    submit_meta_path.write_text(json.dumps(submit_meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"Generated {len(run_specs)} run(s) under: {args.root}")
    print(f"Run IDs: {run_ids_path}")
    print(f"Array wrapper: {wrapper_path}")
    if args.dry_run:
        print("Dry-run: sbatch not executed")
    else:
        job_id = submit_meta.get("job_id")
        if job_id is None:
            print(f"Submitted array (job id unknown). sbatch said: {submit_meta.get('sbatch_stdout')}")
        else:
            print(f"Submitted Slurm array job: {job_id}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
