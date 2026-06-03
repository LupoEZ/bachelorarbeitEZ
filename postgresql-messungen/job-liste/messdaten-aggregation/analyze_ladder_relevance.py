#!/usr/bin/env python3
"""Analyze how strongly each workload ladder changes aggregated metrics.

This module reads an ``aggregated_measurements.human_readable.csv`` file and
derives ladder-level relevance scores for the final workload selection step of
the experiment pipeline.

Why this exists:
- the benchmark aggregation already collects per-run throughput/energy values
- for ladder selection we additionally need one compact summary per
  ``benchmark + ladder_id + metric``
- these summaries should capture both global variation across the ladder and
  local step-to-step changes

Inputs:
- ``aggregated_measurements.human_readable.csv`` produced by
  ``aggregate_benchmark_data.py``

Outputs in the same result directory:
- ``ladder_relevance_analysis.csv``
- ``ladder_relevance_analysis.meta.json``

How to run:
- ``python3 analyze_ladder_relevance.py --input path/to/aggregated_measurements.human_readable.csv``
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, DefaultDict, Dict, Iterable, List, Sequence, Tuple


_STEP_NUMERIC_SUFFIX_RE = re.compile(r"(\d+)$")
_DEFAULT_METRICS = ("throughput_req_s", "energy_total_joule")


def _utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""

    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for the ladder relevance analysis."""

    parser = argparse.ArgumentParser(
        description=(
            "Summarize workload ladder relevance from aggregated_measurements.human_readable.csv."
        )
    )
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Path to aggregated_measurements.human_readable.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional custom output CSV path. Defaults next to the input CSV.",
    )
    parser.add_argument(
        "--metrics",
        nargs="+",
        default=list(_DEFAULT_METRICS),
        help=(
            "Metric columns to analyze. Defaults to throughput_req_s and energy_total_joule."
        ),
    )
    return parser.parse_args(argv)


def _step_sort_key(step_id: str) -> Tuple[int, str]:
    """Create a stable sort key that follows the ladder step order."""

    match = _STEP_NUMERIC_SUFFIX_RE.search(step_id)
    if match:
        return (int(match.group(1)), step_id)
    return (sys.maxsize, step_id)


def _read_rows(path: Path) -> List[Dict[str, str]]:
    """Load CSV rows and validate that a header is present."""

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise RuntimeError(f"CSV file has no header: {path}")
        return list(reader)


def _require_columns(rows: List[Dict[str, str]], required_columns: Iterable[str], path: Path) -> None:
    """Ensure all required columns are present in the input CSV."""

    if not rows:
        raise RuntimeError(f"Input CSV contains no data rows: {path}")

    available = set(rows[0].keys())
    missing = [column for column in required_columns if column not in available]
    if missing:
        raise RuntimeError(
            f"Input CSV is missing required columns {missing}. Available columns: {sorted(available)}"
        )


def _parse_finite_float(raw_value: str, column_name: str, row: Dict[str, str]) -> float:
    """Parse a finite float from the CSV and fail loudly on malformed values."""

    try:
        value = float(raw_value)
    except ValueError as exc:
        run_id = row.get("run_id", "<unknown>")
        raise RuntimeError(
            f"Failed to parse float column {column_name!r} in run {run_id}: {raw_value!r}"
        ) from exc

    if not math.isfinite(value):
        run_id = row.get("run_id", "<unknown>")
        raise RuntimeError(
            f"Encountered non-finite value in column {column_name!r} for run {run_id}: {raw_value!r}"
        )
    return value


def _mean(values: Sequence[float]) -> float:
    """Return the arithmetic mean of non-empty numeric values."""

    if not values:
        raise ValueError("Cannot calculate mean of empty sequence")
    return sum(values) / len(values)


def _build_per_config_step_metrics(
    rows: List[Dict[str, str]],
    metrics: Sequence[str],
) -> Dict[Tuple[str, str, str, str], Dict[str, float]]:
    """Collect per-config metric values for each ladder step."""

    per_config_step_metrics: Dict[Tuple[str, str, str, str], Dict[str, float]] = {}
    for row in rows:
        group_key = (row["benchmark"], row["ladder_id"], row["config_id"], row["step_id"])
        per_config_step_metrics[group_key] = {
            metric: _parse_finite_float(row[metric], metric, row) for metric in metrics
        }
    return per_config_step_metrics


def _compute_step_change_abs_sum(values: Sequence[float]) -> float:
    """Sum absolute changes between adjacent ladder steps."""

    if len(values) < 2:
        return 0.0
    return sum(abs(current - previous) for previous, current in zip(values, values[1:]))


def _safe_divide(numerator: float, denominator: float) -> float:
    """Return a finite ratio or NaN for zero denominators."""

    if denominator == 0:
        return math.nan
    return numerator / denominator


def _build_per_config_analysis_rows(
    per_config_step_metrics: Dict[Tuple[str, str, str, str], Dict[str, float]],
    metrics: Sequence[str],
) -> List[Dict[str, Any]]:
    """Compute ladder scores separately for each PostgreSQL configuration."""

    ladder_to_steps: DefaultDict[
        Tuple[str, str, str], List[Tuple[str, Dict[str, float]]]
    ] = defaultdict(list)
    for (benchmark, ladder_id, config_id, step_id), metric_values in per_config_step_metrics.items():
        ladder_to_steps[(benchmark, ladder_id, config_id)].append((step_id, metric_values))

    per_config_rows: List[Dict[str, Any]] = []
    for (benchmark, ladder_id, config_id), steps in sorted(ladder_to_steps.items()):
        ordered_steps = sorted(steps, key=lambda item: _step_sort_key(item[0]))
        ordered_step_ids = [step_id for step_id, _ in ordered_steps]

        for metric in metrics:
            ordered_values = [metric_values[metric] for _, metric_values in ordered_steps]
            mean_value = _mean(ordered_values)
            min_value = min(ordered_values)
            max_value = max(ordered_values)
            range_abs = max_value - min_value
            step_change_abs_sum = _compute_step_change_abs_sum(ordered_values)

            per_config_rows.append(
                {
                    "benchmark": benchmark,
                    "ladder_id": ladder_id,
                    "config_id": config_id,
                    "metric": metric,
                    "n_steps": len(ordered_values),
                    "step_ids": ",".join(ordered_step_ids),
                    "mean_value": mean_value,
                    "min_value": min_value,
                    "max_value": max_value,
                    "range_abs": range_abs,
                    "range_rel_mean": _safe_divide(range_abs, mean_value),
                    "step_change_abs_sum": step_change_abs_sum,
                    "step_change_rel_mean": _safe_divide(step_change_abs_sum, mean_value),
                    "step_change_rel_mean_per_transition": _safe_divide(
                        step_change_abs_sum,
                        mean_value * max(len(ordered_values) - 1, 0),
                    ),
                }
            )

    return per_config_rows


def _build_analysis_rows(per_config_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Average per-config ladder scores into one final row per ladder and metric."""

    grouped_rows: DefaultDict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in per_config_rows:
        grouped_rows[(row["benchmark"], row["ladder_id"], row["metric"])].append(row)

    analysis_rows: List[Dict[str, Any]] = []
    numeric_fields = [
        "mean_value",
        "min_value",
        "max_value",
        "range_abs",
        "range_rel_mean",
        "step_change_abs_sum",
        "step_change_rel_mean",
        "step_change_rel_mean_per_transition",
    ]
    for (benchmark, ladder_id, metric), rows_for_group in sorted(grouped_rows.items()):
        analysis_row: Dict[str, Any] = {
            "benchmark": benchmark,
            "ladder_id": ladder_id,
            "metric": metric,
            "n_configs": len(rows_for_group),
            "config_ids": ",".join(sorted(str(row["config_id"]) for row in rows_for_group)),
            "n_steps": rows_for_group[0]["n_steps"],
            "step_ids": rows_for_group[0]["step_ids"],
        }
        for field in numeric_fields:
            analysis_row[field] = _mean([float(row[field]) for row in rows_for_group])

        analysis_rows.append(analysis_row)

    analysis_rows.sort(key=lambda row: (row["benchmark"], row["ladder_id"], row["metric"]))
    return analysis_rows


def _write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    """Write analysis rows to CSV."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ladder relevance analysis entry point."""

    args = _parse_args(argv)
    input_csv = args.input.resolve()
    output_csv = (
        args.output.resolve()
        if args.output is not None
        else input_csv.with_name("ladder_relevance_analysis.csv")
    )
    output_meta = output_csv.with_suffix(".meta.json")

    rows = _read_rows(input_csv)
    required_columns = ["run_id", "benchmark", "ladder_id", "step_id", "config_id", *args.metrics]
    _require_columns(rows, required_columns, input_csv)

    per_config_step_metrics = _build_per_config_step_metrics(rows, args.metrics)
    per_config_rows = _build_per_config_analysis_rows(per_config_step_metrics, args.metrics)
    analysis_rows = _build_analysis_rows(per_config_rows)
    if not analysis_rows:
        raise RuntimeError("No analysis rows were produced from the input CSV.")

    fieldnames = [
        "benchmark",
        "ladder_id",
        "metric",
        "n_configs",
        "config_ids",
        "n_steps",
        "step_ids",
        "mean_value",
        "min_value",
        "max_value",
        "range_abs",
        "range_rel_mean",
        "step_change_abs_sum",
        "step_change_rel_mean",
        "step_change_rel_mean_per_transition",
    ]
    _write_csv(output_csv, analysis_rows, fieldnames)

    meta = {
        "created_utc": _utc_now_iso(),
        "input_csv": str(input_csv),
        "output_csv": str(output_csv),
        "n_input_rows": len(rows),
        "n_unique_ladders": len({(row["benchmark"], row["ladder_id"]) for row in rows}),
        "n_per_config_rows": len(per_config_rows),
        "n_rows_written": len(analysis_rows),
        "metrics": list(args.metrics),
        "aggregation_level": {
            "config_level": "Scores computed per benchmark + ladder_id + config_id over ordered step values",
            "final_level": "Per-config ladder scores averaged across all available config_ids",
        },
        "python_version": platform.python_version(),
        "platform": platform.platform(),
    }
    output_meta.write_text(json.dumps(meta, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    print(f"Wrote CSV:  {output_csv}")
    print(f"Wrote meta: {output_meta}")
    print(f"Rows written: {len(analysis_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
