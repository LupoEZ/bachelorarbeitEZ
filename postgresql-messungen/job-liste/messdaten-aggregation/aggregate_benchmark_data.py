#!/usr/bin/env python3
"""Aggregate per-run OLTPBench + energy outputs into one CSV.

This script is intentionally implemented as a mostly linear main() pipeline.
Only small utility helpers are extracted where code would otherwise be repeated
(e.g., run discovery, JSON/energy parsing).

Inputs:
- A results root directory, e.g. .../vm-results/results_1866521
  containing per-run folders like: <config_id>__<workload_id>/

Outputs:
- aggregated_measurements.csv
- aggregated_measurements.meta.json (optional but enabled by default)

Energy:
- Uses the Java process window [java_start_epoch, java_end_epoch] from parameter.txt
- Integrates active_power_calculated (W) over time via trapezoidal rule -> Joule

Python: 3.10+
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


_RUN_ID_RE = re.compile(r"^(?P<config_id>[^_]+)__(?P<workload_id>.+)$")


@dataclass(frozen=True)
class RunPaths:
    run_id: str
    config_id: str
    workload_id: str
    run_dir: Path
    results_dir: Path
    energy_root: Path
    util_generated_dir: Path


def _utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}, got: {type(data).__name__}")
    return data


def _read_optional_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    return _read_json(path)


def _read_optional_postgresql_conf(path: Path) -> Dict[str, str]:
    if not path.exists():
        return {}

    values: Dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _discover_runs(results_root: Path) -> List[RunPaths]:
    runs: List[RunPaths] = []

    for child in sorted(results_root.iterdir()):
        if not child.is_dir():
            continue
        match = _RUN_ID_RE.match(child.name)
        if not match:
            continue

        run_id = child.name
        config_id = match.group("config_id")
        workload_id = match.group("workload_id")

        results_dir = child / "results" / "results"
        energy_root = child / "results" / "energy"
        util_generated_dir = child / "util-generated"

        runs.append(
            RunPaths(
                run_id=run_id,
                config_id=config_id,
                workload_id=workload_id,
                run_dir=child,
                results_dir=results_dir,
                energy_root=energy_root,
                util_generated_dir=util_generated_dir,
            )
        )

    return runs


def _find_single_subdir(parent: Path) -> Path:
    subdirs = [p for p in parent.iterdir() if p.is_dir()]
    if len(subdirs) != 1:
        names = ", ".join(sorted(p.name for p in subdirs)) if subdirs else "<none>"
        raise RuntimeError(f"Expected exactly 1 subdir in {parent}, found {len(subdirs)}: {names}")
    return subdirs[0]


def _parse_parameter_meta_json(parameter_txt: Path) -> Dict[str, Any]:
    """Extract meta_json from energy parameter.txt.

    Observed format:
    - several lines, one includes 'meta_json:{...}'

    Returns the parsed JSON object.
    """

    text = parameter_txt.read_text(encoding="utf-8", errors="replace")
    marker = "meta_json:"
    idx = text.find(marker)
    if idx < 0:
        raise RuntimeError(f"Could not find '{marker}' in {parameter_txt}")

    json_str = text[idx + len(marker) :].strip()
    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to parse meta_json in {parameter_txt}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"meta_json is not an object in {parameter_txt}")
    return data


def _read_energy_samples(path: Path) -> List[Tuple[float, float]]:
    """Read (t, val) samples from energy_measurements.csv.

    The file has an unnamed first column in the observed output.
    We parse columns by header names and ignore unknown columns.
    """

    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise RuntimeError(f"Energy CSV has no header: {path}")

        # Normalize: headers may contain leading/trailing whitespace.
        fieldnames = [h.strip() if h is not None else "" for h in reader.fieldnames]
        # DictReader uses original fieldnames; map them to stripped names.
        original_to_stripped = {orig: stripped for orig, stripped in zip(reader.fieldnames, fieldnames)}

        # Find the actual keys representing t and val.
        t_key = None
        val_key = None
        for orig, stripped in original_to_stripped.items():
            if stripped == "t":
                t_key = orig
            elif stripped == "val":
                val_key = orig

        if t_key is None or val_key is None:
            raise RuntimeError(
                f"Energy CSV missing required columns 't'/'val' in {path}. Found: {fieldnames}"
            )

        samples: List[Tuple[float, float]] = []
        for row in reader:
            t_raw = (row.get(t_key) or "").strip()
            v_raw = (row.get(val_key) or "").strip()
            if not t_raw or not v_raw:
                continue
            try:
                t = float(t_raw)
                v = float(v_raw)
            except ValueError:
                continue
            if not math.isfinite(t) or not math.isfinite(v):
                continue
            samples.append((t, v))

    samples.sort(key=lambda x: x[0])
    return samples


def _integrate_trapezoid(samples: List[Tuple[float, float]]) -> float:
    """Compute trapezoidal integral over samples (t seconds, v watts) -> joules."""

    if len(samples) < 2:
        return 0.0

    energy_j = 0.0
    for (t0, p0), (t1, p1) in zip(samples, samples[1:]):
        dt = t1 - t0
        if not math.isfinite(dt) or dt <= 0:
            continue
        energy_j += 0.5 * (p0 + p1) * dt
    return energy_j


# Run command, flags not set: python3 postgresql-messungen/job-liste/messdaten-aggregation/aggregate_benchmark_data.py --results-root <PATH_ZU_results_JOBID> --out-csv <OUTPUT_CSV> --out-meta <OUTPUT_META_JSON> --strict --include-metadata
# Run command, flags set: python3 postgresql-messungen/job-liste/messdaten-aggregation/aggregate_benchmark_data.py --results-root postgresql-messungen/job-liste/vorstudie/vm-results/results_1866521 --out-csv postgresql-messungen/job-liste/messdaten-aggregation/results/aggregated_measurements.csv --out-meta postgresql-messungen/job-liste/messdaten-aggregation/results/aggregated_measurements.meta.json --strict --include-metadata
def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Aggregate OLTPBench + energy outputs into one CSV table (one row per run)."
    )
    parser.add_argument(
        "--results-root",
        required=True,
        type=Path,
        help="Path to a results_<JOBID> directory containing per-run folders.",
    )
    parser.add_argument(
        "--out-csv",
        type=Path,
        default=None,
        help="Output CSV path. Default: <results-root>/aggregated_measurements.csv",
    )
    parser.add_argument(
        "--out-meta",
        type=Path,
        default=None,
        help="Output meta JSON path. Default: <results-root>/aggregated_measurements.meta.json",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail fast on missing/invalid run artifacts (default: skip broken runs with warnings).",
    )
    parser.add_argument(
        "--include-metadata",
        action="store_true",
        help="Include extra metadata columns (hostname, return codes, wrapper timestamps, ...).",
    )

    args = parser.parse_args(argv)

    # ──────────────────────────────────────────────────────────────────────────
    # 0) Resolve paths & basic checks
    # ──────────────────────────────────────────────────────────────────────────
    results_root: Path = args.results_root
    if not results_root.exists() or not results_root.is_dir():
        print(f"ERROR: results root not found or not a directory: {results_root}", file=sys.stderr)
        return 2

    out_csv = args.out_csv or (results_root / "aggregated_measurements.csv")
    out_meta = args.out_meta or (results_root / "aggregated_measurements.meta.json")

    # ──────────────────────────────────────────────────────────────────────────
    # 1) Discover runs
    # ──────────────────────────────────────────────────────────────────────────
    runs = _discover_runs(results_root)
    if not runs:
        print(f"ERROR: No run directories found under: {results_root}", file=sys.stderr)
        return 2

    # ──────────────────────────────────────────────────────────────────────────
    # 2) Define output schema (columns)
    # ──────────────────────────────────────────────────────────────────────────
    base_columns = [
        # Run IDs
        "run_id",
        "config_id",
        "workload_id",
        "benchmark",
        # Run metadata
        "ladder_id",
        "step_id",
        "template_file",
        "workload_scalefactor",
        "workload_terminals",
        "workload_weights",
        "pg_fsync",
        "pg_synchronous_commit",
        "pg_full_page_writes",
        "pg_track_activities",
        "pg_track_counts",
        "pg_shared_buffers",
        "pg_temp_buffers",
        "pg_work_mem",
        # Summary context
        "dbms_type",
        "dbms_version",
        "isolation",
        "scalefactor",
        "terminals",
        # Performance
        "throughput_req_s",
        "lat_min_ms",
        "lat_p25_ms",
        "lat_p50_ms",
        "lat_avg_ms",
        "lat_p75_ms",
        "lat_p90_ms",
        "lat_p95_ms",
        "lat_p99_ms",
        "lat_max_ms",
        # Energy
        "energy_window_start_epoch",
        "energy_window_end_epoch",
        "energy_n_samples_in_window",
        "energy_total_joule",
        "power_avg_watt",
    ]

    extra_meta_columns = [
        "hostname",
        "java_rc",
        "wrapper_start_epoch",
        "wrapper_end_epoch",
        "java_start_epoch",
        "java_end_epoch",
        "wrapper_duration_s",
        "java_duration_s",
    ]

    columns = base_columns + (extra_meta_columns if args.include_metadata else [])

    # ──────────────────────────────────────────────────────────────────────────
    # 3) Iterate runs; parse summary + energy; produce one row per run
    # ──────────────────────────────────────────────────────────────────────────
    rows: List[Dict[str, Any]] = []
    skipped: List[str] = []

    for run in runs:
        try:
            workload_spec_path = run.util_generated_dir / "workload-spec.json"
            pg_conf_path = run.util_generated_dir / "postgresql.conf"
            workload_spec = _read_optional_json(workload_spec_path)
            pg_conf = _read_optional_postgresql_conf(pg_conf_path)

            # 3.1) Load OLTPBench summary JSON
            summary_path = run.results_dir / f"{run.run_id}.summary"
            summary = _read_json(summary_path)

            benchmark = str(summary.get("Benchmark Type") or "").strip() or run.workload_id.split("_")[0]

            lat = summary.get("Latency Distribution")
            if not isinstance(lat, dict):
                raise RuntimeError(f"Missing/invalid 'Latency Distribution' in {summary_path}")

            # 3.2) Locate energy session + parse meta_json window
            energy_session = _find_single_subdir(run.energy_root)
            parameter_txt = energy_session / "parameter.txt"
            energy_csv = energy_session / "energy_measurements.csv"

            meta = _parse_parameter_meta_json(parameter_txt)

            java_start = float(meta["func_meta"]["java_start_epoch"])
            java_end = float(meta["func_meta"]["java_end_epoch"])
            if not (math.isfinite(java_start) and math.isfinite(java_end) and java_end > java_start):
                raise RuntimeError(
                    f"Invalid java window in {parameter_txt}: start={java_start!r}, end={java_end!r}"
                )

            # 3.3) Load energy samples, filter window, integrate
            samples_all = _read_energy_samples(energy_csv)
            samples_win = [(t, v) for (t, v) in samples_all if java_start <= t <= java_end]

            energy_j = _integrate_trapezoid(samples_win)
            duration_s = java_end - java_start
            power_avg = energy_j / duration_s if duration_s > 0 else float("nan")

            # 3.4) Build output row
            row: Dict[str, Any] = {
                "run_id": run.run_id,
                "config_id": run.config_id,
                "workload_id": run.workload_id,
                "benchmark": benchmark,
                "ladder_id": workload_spec.get("ladder_id", ""),
                "step_id": workload_spec.get("step_id", ""),
                "template_file": workload_spec.get("template_file", ""),
                "workload_scalefactor": workload_spec.get("scalefactor", ""),
                "workload_terminals": workload_spec.get("terminals", ""),
                "workload_weights": ",".join(str(x) for x in workload_spec.get("weights", []))
                if isinstance(workload_spec.get("weights"), list)
                else "",
                "pg_fsync": pg_conf.get("fsync", ""),
                "pg_synchronous_commit": pg_conf.get("synchronous_commit", ""),
                "pg_full_page_writes": pg_conf.get("full_page_writes", ""),
                "pg_track_activities": pg_conf.get("track_activities", ""),
                "pg_track_counts": pg_conf.get("track_counts", ""),
                "pg_shared_buffers": pg_conf.get("shared_buffers", ""),
                "pg_temp_buffers": pg_conf.get("temp_buffers", ""),
                "pg_work_mem": pg_conf.get("work_mem", ""),
                "dbms_type": summary.get("DBMS Type"),
                "dbms_version": summary.get("DBMS Version"),
                "isolation": summary.get("isolation"),
                "scalefactor": summary.get("scalefactor"),
                "terminals": summary.get("terminals"),
                "throughput_req_s": summary.get("Throughput (requests/second)"),
                "lat_min_ms": lat.get("Minimum Latency (milliseconds)"),
                "lat_p25_ms": lat.get("25th Percentile Latency (milliseconds)"),
                "lat_p50_ms": lat.get("Median Latency (milliseconds)"),
                "lat_avg_ms": lat.get("Average Latency (milliseconds)"),
                "lat_p75_ms": lat.get("75th Percentile Latency (milliseconds)"),
                "lat_p90_ms": lat.get("90th Percentile Latency (milliseconds)"),
                "lat_p95_ms": lat.get("95th Percentile Latency (milliseconds)"),
                "lat_p99_ms": lat.get("99th Percentile Latency (milliseconds)"),
                "lat_max_ms": lat.get("Maximum Latency (milliseconds)"),
                "energy_window_start_epoch": java_start,
                "energy_window_end_epoch": java_end,
                "energy_n_samples_in_window": len(samples_win),
                "energy_total_joule": energy_j,
                "power_avg_watt": power_avg,
            }

            if args.include_metadata:
                wrapper_start = float(meta.get("wrapper_start_epoch"))
                wrapper_end = float(meta.get("wrapper_end_epoch"))
                java_rc = meta.get("func_meta", {}).get("java_rc")
                hostname = meta.get("hostname")

                row.update(
                    {
                        "hostname": hostname,
                        "java_rc": java_rc,
                        "wrapper_start_epoch": wrapper_start,
                        "wrapper_end_epoch": wrapper_end,
                        "java_start_epoch": java_start,
                        "java_end_epoch": java_end,
                        "wrapper_duration_s": wrapper_end - wrapper_start,
                        "java_duration_s": float(meta.get("func_meta", {}).get("java_duration_s")),
                    }
                )

            # Ensure all declared columns exist (missing -> empty)
            for col in columns:
                row.setdefault(col, "")

            rows.append(row)

        except Exception as exc:  # noqa: BLE001
            msg = f"WARN: Skipping run {run.run_id}: {exc}"
            if args.strict:
                print(f"ERROR: {msg}", file=sys.stderr)
                raise
            print(msg, file=sys.stderr)
            skipped.append(run.run_id)
            continue

    if not rows:
        print("ERROR: No rows produced (all runs skipped).", file=sys.stderr)
        return 2

    # ──────────────────────────────────────────────────────────────────────────
    # 4) Write CSV
    # ──────────────────────────────────────────────────────────────────────────
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})

    # ──────────────────────────────────────────────────────────────────────────
    # 5) Write meta JSON
    # ──────────────────────────────────────────────────────────────────────────
    meta_out: Dict[str, Any] = {
        "created_utc": _utc_now_iso(),
        "results_root": str(results_root),
        "n_runs_discovered": len(runs),
        "n_rows_written": len(rows),
        "n_runs_skipped": len(skipped),
        "skipped_run_ids": skipped,
        "columns": columns,
        "energy": {
            "signal": "active_power_calculated",
            "unit": "W",
            "integration": "trapezoid",
            "output_energy_unit": "J",
            "time_window": "[java_start_epoch, java_end_epoch]",
        },
    }

    out_meta.parent.mkdir(parents=True, exist_ok=True)
    out_meta.write_text(json.dumps(meta_out, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    print(f"Wrote CSV:  {out_csv}")
    print(f"Wrote meta: {out_meta}")
    if skipped:
        print(f"Skipped runs: {len(skipped)} (see meta JSON)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
