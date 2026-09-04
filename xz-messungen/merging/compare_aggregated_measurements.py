#!/usr/bin/env python3
"""Compare base vs retry XZ measurements for remounted runs.

Builds a slim side-by-side CSV for the rows present in a retry aggregation:
corpus/config identity plus old and new time/energy values. Useful to judge
whether invalid metrics look like measurement noise or stable config×workload
effects before replacing rows in the consolidated dataset.

Inputs:
- `--base-csv`: consolidated XZ CSV (e.g. all_aggregated_measurements.csv)
- `--retry-csv`: aggregation CSV of the remounted/invalid-metrics campaign

Output:
- `--out-csv`: slim comparison table with columns
  `corpus_variant`, `config_id`,
  `time_s_old`, `time_s_new`,
  `energy_total_joule_old`, `energy_total_joule_new`

Matching key: `run_id` (same contract as the replace merger). Fail-fast if a
retry run_id is missing from base or keys are not unique.

Example:
python3 BachelorarbeitEZ/xz-messungen/merging/compare_aggregated_measurements.py \\
  --base-csv Experiment-Daten/xz/aggregationen/all_aggregated_measurements.csv \\
  --retry-csv Experiment-Daten/xz/aggregationen/am_<JOBID>_retry/aggregated_measurements.csv

Python: 3.10+
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from replace_aggregated_measurements import (
    _assert_unique_pair_keys,
    _assert_unique_run_ids,
    _default_paths,
    _read_csv,
    _write_csv,
)


_COMPARE_REQUIRED_COLUMNS: Tuple[str, ...] = (
    "run_id",
    "corpus_variant",
    "config_id",
    "time_s",
    "energy_total_joule",
)

_OUTPUT_COLUMNS: Tuple[str, ...] = (
    "corpus_variant",
    "config_id",
    "time_s_old",
    "time_s_new",
    "energy_total_joule_old",
    "energy_total_joule_new",
)


def _require_compare_columns(columns: Sequence[str], path: Path) -> None:
    """Fail if identity or metric columns needed for the comparison are missing."""

    missing = [column for column in _COMPARE_REQUIRED_COLUMNS if column not in columns]
    if missing:
        raise ValueError(f"Missing required columns in {path}: {missing}")


def _compare_sort_key(row: Dict[str, str]) -> Tuple[object, ...]:
    config_raw = (row.get("config_id") or "").strip()
    try:
        config_key: object = int(config_raw)
    except ValueError:
        config_key = config_raw
    return (config_key, str(row.get("corpus_variant", "")))


def _build_comparison_rows(
    *,
    base_rows: Sequence[Dict[str, str]],
    retry_rows: Sequence[Dict[str, str]],
) -> List[Dict[str, str]]:
    """Join retry rows onto base by run_id and emit the slim comparison table."""

    base_by_run_id = _assert_unique_run_ids(base_rows, "Base CSV")
    _assert_unique_run_ids(retry_rows, "Retry CSV")
    _assert_unique_pair_keys(base_rows, "Base CSV")
    _assert_unique_pair_keys(retry_rows, "Retry CSV")

    comparison_rows: List[Dict[str, str]] = []
    missing_in_base: List[str] = []

    for retry_row in retry_rows:
        run_id = (retry_row.get("run_id") or "").strip()
        base_row = base_by_run_id.get(run_id)
        if base_row is None:
            missing_in_base.append(run_id)
            continue

        comparison_rows.append(
            {
                "corpus_variant": (retry_row.get("corpus_variant") or "").strip(),
                "config_id": (retry_row.get("config_id") or "").strip(),
                "time_s_old": (base_row.get("time_s") or "").strip(),
                "time_s_new": (retry_row.get("time_s") or "").strip(),
                "energy_total_joule_old": (base_row.get("energy_total_joule") or "").strip(),
                "energy_total_joule_new": (retry_row.get("energy_total_joule") or "").strip(),
            }
        )

    if missing_in_base:
        sample = ", ".join(missing_in_base[:20])
        raise ValueError(
            "Retry CSV contains run_id values that are missing from the base CSV "
            f"(showing up to 20): {sample}"
        )

    comparison_rows.sort(key=_compare_sort_key)
    return comparison_rows


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    _, default_base_csv = _default_paths()
    default_out_csv = default_base_csv.with_name("all_aggregated_measurements_retry_comparison.csv")

    parser = argparse.ArgumentParser(
        description=(
            "Compare old vs new time/energy for XZ retry rows "
            "against the consolidated base CSV."
        )
    )
    parser.add_argument(
        "--base-csv",
        type=Path,
        default=default_base_csv,
        help=f"Path to the consolidated base CSV (default: {default_base_csv})",
    )
    parser.add_argument(
        "--retry-csv",
        type=Path,
        required=True,
        help="Path to the retry/invalid-metrics aggregation CSV.",
    )
    parser.add_argument(
        "--out-csv",
        type=Path,
        default=default_out_csv,
        help=f"Output comparison CSV path (default: {default_out_csv})",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)

    base_csv: Path = args.base_csv
    retry_csv: Path = args.retry_csv
    out_csv: Path = args.out_csv

    if not base_csv.is_file():
        raise FileNotFoundError(f"Base CSV not found: {base_csv}")
    if not retry_csv.is_file():
        raise FileNotFoundError(f"Retry CSV not found: {retry_csv}")

    base_columns, base_rows = _read_csv(base_csv)
    retry_columns, retry_rows = _read_csv(retry_csv)
    _require_compare_columns(base_columns, base_csv)
    _require_compare_columns(retry_columns, retry_csv)

    if not retry_rows:
        raise ValueError(f"Retry CSV is empty: {retry_csv}")

    comparison_rows = _build_comparison_rows(base_rows=base_rows, retry_rows=retry_rows)
    _write_csv(out_csv, _OUTPUT_COLUMNS, comparison_rows)

    print(f"Wrote comparison CSV: {out_csv}")
    print(f"Compared rows: {len(comparison_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
