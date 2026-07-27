#!/usr/bin/env python3
"""Aggregate per-run OLTPBench + energy outputs into one CSV.

This script is intentionally implemented as a mostly linear main() pipeline.
Only small utility helpers are extracted where code would otherwise be repeated
(e.g., run discovery, JSON/energy parsing).

Inputs:
- A results root directory, e.g. .../vm-results/results_1866521
  containing per-run folders like: <config_id>__<workload_id>/

Outputs:
- Coding/Experiment-Daten/postgresql/aggregationen/am_<slurm-id>/aggregated_measurements.csv
- Coding/Experiment-Daten/postgresql/aggregationen/am_<slurm-id>/aggregated_measurements.human_readable.csv
- Coding/Experiment-Daten/postgresql/aggregationen/am_<slurm-id>/aggregated_measurements.meta.json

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
_SLURM_RESULTS_DIR_RE = re.compile(r"^results_(?P<suffix>.+)$")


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


def _extract_slurm_id_from_results_root(results_root: Path) -> str:
    """Extract the numeric Slurm ID from names like results_1872335_merged."""

    match = _SLURM_RESULTS_DIR_RE.match(results_root.name)
    if not match:
        raise ValueError(
            "Could not extract slurm id from results root. "
            "Expected directory name like 'results_1867853' or "
            f"'results_1867853_merged', got: {results_root.name}"
        )

    suffix = match.group("suffix")
    slurm_id_match = re.match(r"^(?P<slurm_id>\d+)(?:_.+)?$", suffix)
    if not slurm_id_match:
        raise ValueError(
            "Could not extract numeric slurm id from results root. "
            "Expected a name starting with 'results_<digits>', got: "
            f"{results_root.name}"
        )
    return slurm_id_match.group("slurm_id")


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


def _find_latest_subdir(parent: Path) -> Path:
    subdirs = [p for p in parent.iterdir() if p.is_dir()]
    if not subdirs:
        raise RuntimeError(f"Expected at least 1 subdir in {parent}, found none")

    try:
        return max(subdirs, key=lambda p: float(p.name))
    except ValueError:
        # Fall back to modification time if directory names are not numeric timestamps.
        return max(subdirs, key=lambda p: (p.stat().st_mtime, p.name))


def _find_single_summary_file(results_dir: Path) -> Path:
    if not results_dir.exists() or not results_dir.is_dir():
        raise RuntimeError(f"Expected results directory for OLTPBench artifacts, found none: {results_dir}")

    summary_files = [p for p in results_dir.iterdir() if p.is_file() and p.suffix == ".summary"]
    if not summary_files:
        raise RuntimeError(f"Expected exactly 1 summary file in {results_dir}, found none")
    if len(summary_files) != 1:
        names = ", ".join(sorted(p.name for p in summary_files))
        raise RuntimeError(
            f"Expected exactly 1 summary file in {results_dir}, found {len(summary_files)}: {names}"
        )
    return summary_files[0]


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


def _human_sort_key(value: Any) -> Tuple[int, Any]:
    if value in (None, ""):
        return (1, "")

    text = str(value)
    try:
        return (0, int(text))
    except ValueError:
        return (0, text)


def _to_finite_float(value: Any) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"Value is not finite: {value!r}")
    return number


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


# Run command, flags not set: python3 postgresql-messungen/job-liste/messdaten-aggregation/aggregate_benchmark_data.py --results-root <PATH_ZU_results_JOBID> --strict --include-metadata
# Run command, flags set: python3 postgresql-messungen/job-liste/messdaten-aggregation/aggregate_benchmark_data.py --results-root Experiment-Daten/postgresql/messungen/results_2008780 --strict --include-metadata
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
        help="Output CSV path. Default: Coding/Experiment-Daten/postgresql/aggregationen/am_<JOBID>/aggregated_measurements.csv",
    )
    parser.add_argument(
        "--out-meta",
        type=Path,
        default=None,
        help="Output meta JSON path. Default: Coding/Experiment-Daten/postgresql/aggregationen/am_<JOBID>/aggregated_measurements.meta.json",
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

    try:
        slurm_id = _extract_slurm_id_from_results_root(results_root)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    # Resolve Coding/ from .../Coding/BachelorarbeitEZ/postgresql-messungen/job-liste/messdaten-aggregation/<this-file>
    coding_root = Path(__file__).resolve().parents[4]
    default_output_dir = (
        coding_root / "Experiment-Daten" / "postgresql" / "aggregationen" / f"am_{slurm_id}"
    )
    out_csv = args.out_csv or (default_output_dir / "aggregated_measurements.csv")
    out_human_csv = out_csv.with_name(f"{out_csv.stem}.human_readable.csv")
    out_meta = args.out_meta or (default_output_dir / "aggregated_measurements.meta.json")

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
    human_columns = [
        "run_id",
        "config_id",
        "workload_id",
        "benchmark",
        "ladder_id",
        "step_id",
        "workload_scalefactor",
        "workload_terminals",
        "workload_weights",
        "throughput_req_s",
        "energy_total_joule",
        "lat_avg_ms",
    ]

    # ──────────────────────────────────────────────────────────────────────────
    # 3) Iterate runs; parse summary + energy; produce one row per run
    # ──────────────────────────────────────────────────────────────────────────
    rows: List[Dict[str, Any]] = []
    failed_runs_missing_summary: List[str] = []
    failed_runs_empty_measurement: List[str] = []
    skipped: List[str] = []

    for run in runs:
        try:
            workload_spec_path = run.util_generated_dir / "workload-spec.json"
            pg_conf_path = run.util_generated_dir / "postgresql.conf"
            workload_spec = _read_optional_json(workload_spec_path)
            pg_conf = _read_optional_postgresql_conf(pg_conf_path)

            # 3.1) Load OLTPBench summary JSON
            try:
                summary_path = _find_single_summary_file(run.results_dir)
            except RuntimeError:
                failed_runs_missing_summary.append(run.run_id)
                print(
                    f"INFO: Run {run.run_id} has no unique summary file and is treated as unsuccessful benchmark run.",
                    file=sys.stderr,
                )
                continue
            summary = _read_json(summary_path)

            benchmark = str(summary.get("Benchmark Type") or "").strip() or run.workload_id.split("_")[0]

            lat = summary.get("Latency Distribution")
            if not isinstance(lat, dict):
                raise RuntimeError(f"Missing/invalid 'Latency Distribution' in {summary_path}")

            try:
                throughput_req_s = _to_finite_float(summary.get("Throughput (requests/second)"))
                lat_avg_ms = _to_finite_float(lat.get("Average Latency (milliseconds)"))
            except (TypeError, ValueError) as exc:
                failed_runs_empty_measurement.append(run.run_id)
                print(
                    f"INFO: Run {run.run_id} has invalid throughput/latency values and is treated as unsuccessful benchmark run: {exc}",
                    file=sys.stderr,
                )
                continue

            if throughput_req_s <= 0 or lat_avg_ms < 0:
                failed_runs_empty_measurement.append(run.run_id)
                print(
                    f"INFO: Run {run.run_id} has non-useful OLTPBench results "
                    f"(throughput={throughput_req_s}, lat_avg_ms={lat_avg_ms}) and is treated as unsuccessful benchmark run.",
                    file=sys.stderr,
                )
                continue

            # 3.2) Locate energy session + parse meta_json window
            try:
                energy_session = _find_latest_subdir(run.energy_root)
            except RuntimeError:
                failed_runs_missing_summary.append(run.run_id)
                print(
                    f"INFO: Run {run.run_id} has no energy session and is treated as unsuccessful benchmark run.",
                    file=sys.stderr,
                )
                continue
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
                "throughput_req_s": throughput_req_s,
                "lat_min_ms": lat.get("Minimum Latency (milliseconds)"),
                "lat_p25_ms": lat.get("25th Percentile Latency (milliseconds)"),
                "lat_p50_ms": lat.get("Median Latency (milliseconds)"),
                "lat_avg_ms": lat_avg_ms,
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
        print("ERROR: No rows produced (all runs failed or were skipped).", file=sys.stderr)
        return 2

    unique_config_ids = sorted({str(row.get("config_id", "")) for row in rows if row.get("config_id", "")})
    unique_workload_ids = sorted(
        {str(row.get("workload_id", "")) for row in rows if row.get("workload_id", "")}
    )
    expected_rows_from_unique_config_workload_product = len(unique_config_ids) * len(unique_workload_ids)

    # ──────────────────────────────────────────────────────────────────────────
    # 4) Write CSVs
    # ──────────────────────────────────────────────────────────────────────────
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})

    human_rows = sorted(
        rows,
        key=lambda row: (
            str(row.get("benchmark", "")),
            _human_sort_key(row.get("config_id", "")),
            str(row.get("ladder_id", "")),
            _human_sort_key(row.get("step_id", "")),
        ),
    )
    with out_human_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=human_columns)
        writer.writeheader()
        for row in human_rows:
            writer.writerow({k: row.get(k, "") for k in human_columns})

    # ──────────────────────────────────────────────────────────────────────────
    # 5) Write meta JSON
    # ──────────────────────────────────────────────────────────────────────────
    meta_out: Dict[str, Any] = {
        "created_utc": _utc_now_iso(),
        "results_root": str(results_root),
        "n_runs_discovered": len(runs),
        "n_rows_written": len(rows),
        "n_unique_config_ids": len(unique_config_ids),
        "n_unique_workload_ids": len(unique_workload_ids),
        "expected_rows_from_unique_config_workload_product": expected_rows_from_unique_config_workload_product,
        "n_runs_failed": len(failed_runs_missing_summary) + len(failed_runs_empty_measurement),
        "n_failed_runs_missing_summary": len(failed_runs_missing_summary),
        "failed_run_ids_missing_summary": failed_runs_missing_summary,
        "n_failed_runs_empty_measurement": len(failed_runs_empty_measurement),
        "failed_run_ids_empty_measurement": failed_runs_empty_measurement,
        "n_runs_skipped": len(skipped),
        "skipped_run_ids": skipped,
        "columns": columns,
        "human_readable_csv": {
            "path": str(out_human_csv),
            "columns": human_columns,
            "sorted_by": ["benchmark", "config_id", "ladder_id", "step_id"],
        },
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
    print(f"Wrote CSV:  {out_human_csv}")
    print(f"Wrote meta: {out_meta}")
    if failed_runs_missing_summary:
        print(
            f"Unsuccessful benchmark runs without summary: {len(failed_runs_missing_summary)} (see meta JSON)"
        )
    if failed_runs_empty_measurement:
        print(
            f"Unsuccessful benchmark runs with empty measurement: {len(failed_runs_empty_measurement)} (see meta JSON)"
        )
    if skipped:
        print(f"Skipped runs: {len(skipped)} (see meta JSON)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
