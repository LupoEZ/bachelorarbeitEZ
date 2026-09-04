#!/usr/bin/env python3
"""Replace selected XZ measurement rows in the consolidated aggregation CSV.

This helper updates a *copy* of `all_aggregated_measurements.csv` by replacing
rows that were remeasured. It does not touch raw result folders and does not
overwrite the base CSV in place.

Inputs:
- `--base-csv`: consolidated XZ aggregation CSV
- `--retry-csv`: aggregation CSV produced from the remounted/retry campaign

Outputs:
- `--out-csv`: replaced consolidated CSV (default: beside base, `*_replaced.csv`)
- `--out-meta`: provenance JSON with counts and replaced run IDs

Replacement key: `run_id` (must be unique in both files). Fail-fast if:
- schemas differ
- retry keys are not unique
- any retry key is missing from base
- deleted/inserted/retry counts diverge
- final row count differs from base
- feature vectors for a replaced config_id disagree with remaining base rows
  (unless `--skip-feature-check`)

Example:
python3 BachelorarbeitEZ/xz-messungen/merging/replace_aggregated_measurements.py \\
  --base-csv Experiment-Daten/xz/aggregationen/all_aggregated_measurements.csv \\
  --retry-csv Experiment-Daten/xz/aggregationen/am_<JOBID>_retry/aggregated_measurements.csv

Python: 3.10+
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


_BASE_COLUMNS: Tuple[str, ...] = (
    "run_id",
    "corpus_name",
    "corpus_variant",
    "config_id",
    "workload_ladder",
    "input_size_bytes",
    "output_size_bytes",
    "compression_ratio",
    "time_s",
    "energy_total_joule",
)

_REQUIRED_KEY_COLUMNS: Tuple[str, ...] = ("run_id", "corpus_variant", "config_id")


def _utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _default_paths() -> Tuple[Path, Path]:
    coding_root = Path(__file__).resolve().parents[3]
    aggregations_root = coding_root / "Experiment-Daten" / "xz" / "aggregationen"
    base_csv = aggregations_root / "all_aggregated_measurements.csv"
    return aggregations_root, base_csv


def _read_csv(path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV has no header: {path}")
        columns = list(reader.fieldnames)
        rows = [{column: (row.get(column) or "") for column in columns} for row in reader]
    return columns, rows


def _write_csv(path: Path, columns: Sequence[str], rows: Sequence[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns))
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in columns})


def _feature_columns(columns: Sequence[str]) -> List[str]:
    return [column for column in columns if column not in _BASE_COLUMNS]


def _feature_tuple(row: Dict[str, str], feature_columns: Sequence[str]) -> Tuple[str, ...]:
    return tuple((row.get(column) or "").strip() for column in feature_columns)


def _pair_key(row: Dict[str, str]) -> Tuple[str, str]:
    return ((row.get("corpus_variant") or "").strip(), (row.get("config_id") or "").strip())


def _ew8_variant_rank(corpus_variant: str) -> Tuple[int, int]:
    if corpus_variant == "ew8":
        return (0, 100)
    match = re.match(r"^ew8_p(?P<pct>\d{3})$", corpus_variant)
    if not match:
        return (1, -1)
    return (0, int(match.group("pct")))


def _workload_group_rank(workload_ladder: str) -> int:
    order = {
        "sil_lofo": 0,
        "sil_loco": 1,
        "can_lodo": 2,
        "ew8": 3,
        "sil_base": 4,
        "can_base": 5,
    }
    return order.get(workload_ladder, 99)


def _row_sort_key(row: Dict[str, str]) -> Tuple[int, int, Any]:
    config_id = int(str(row["config_id"]))
    workload_ladder = str(row["workload_ladder"])
    corpus_variant = str(row["corpus_variant"])

    if workload_ladder == "ew8":
        ew8_group, ew8_pct = _ew8_variant_rank(corpus_variant)
        return (config_id, _workload_group_rank(workload_ladder), (ew8_group, -ew8_pct))

    return (config_id, _workload_group_rank(workload_ladder), corpus_variant)


def _require_columns(columns: Sequence[str], path: Path) -> None:
    missing = [column for column in _REQUIRED_KEY_COLUMNS if column not in columns]
    if missing:
        raise ValueError(f"Missing required columns in {path}: {missing}")
    missing_base = [column for column in _BASE_COLUMNS if column not in columns]
    if missing_base:
        raise ValueError(f"Missing required base columns in {path}: {missing_base}")


def _assert_unique_run_ids(rows: Sequence[Dict[str, str]], label: str) -> Dict[str, Dict[str, str]]:
    by_run_id: Dict[str, Dict[str, str]] = {}
    duplicates: List[str] = []
    for row in rows:
        run_id = (row.get("run_id") or "").strip()
        if not run_id:
            raise ValueError(f"{label} contains an empty run_id")
        if run_id in by_run_id:
            duplicates.append(run_id)
            continue
        by_run_id[run_id] = row
    if duplicates:
        sample = ", ".join(sorted(set(duplicates))[:10])
        raise ValueError(f"{label} has duplicate run_id values (showing up to 10): {sample}")
    return by_run_id


def _assert_unique_pair_keys(rows: Sequence[Dict[str, str]], label: str) -> None:
    seen: Dict[Tuple[str, str], str] = {}
    duplicates: List[str] = []
    for row in rows:
        pair = _pair_key(row)
        run_id = (row.get("run_id") or "").strip()
        if not pair[0] or not pair[1]:
            raise ValueError(f"{label} contains empty corpus_variant/config_id for run_id={run_id!r}")
        existing = seen.get(pair)
        if existing is not None and existing != run_id:
            duplicates.append(f"{pair[0]}__{pair[1]} ({existing} vs {run_id})")
            continue
        seen[pair] = run_id
    if duplicates:
        sample = "; ".join(duplicates[:10])
        raise ValueError(
            f"{label} has duplicate (corpus_variant, config_id) pairs with different run_ids "
            f"(showing up to 10): {sample}"
        )


def _check_feature_consistency(
    *,
    remaining_base_rows: Sequence[Dict[str, str]],
    retry_rows: Sequence[Dict[str, str]],
    feature_columns: Sequence[str],
) -> Dict[str, Any]:
    """Ensure replaced config_ids keep the same feature vector as remaining base rows."""

    remaining_by_config: Dict[str, Tuple[str, ...]] = {}
    for row in remaining_base_rows:
        config_id = (row.get("config_id") or "").strip()
        features = _feature_tuple(row, feature_columns)
        existing = remaining_by_config.get(config_id)
        if existing is None:
            remaining_by_config[config_id] = features
        elif existing != features:
            raise ValueError(
                f"Base CSV itself has inconsistent feature vectors for config_id={config_id}"
            )

    retry_by_config: Dict[str, Tuple[str, ...]] = {}
    for row in retry_rows:
        config_id = (row.get("config_id") or "").strip()
        features = _feature_tuple(row, feature_columns)
        existing = retry_by_config.get(config_id)
        if existing is None:
            retry_by_config[config_id] = features
        elif existing != features:
            raise ValueError(
                f"Retry CSV has inconsistent feature vectors for config_id={config_id}"
            )

    mismatches: List[str] = []
    compared = 0
    for config_id, retry_features in sorted(retry_by_config.items(), key=lambda item: int(item[0])):
        base_features = remaining_by_config.get(config_id)
        if base_features is None:
            continue
        compared += 1
        if base_features != retry_features:
            mismatches.append(config_id)

    if mismatches:
        sample = ", ".join(mismatches[:20])
        raise ValueError(
            "Feature vector mismatch between retry rows and remaining base rows for "
            f"config_id(s) (showing up to 20): {sample}"
        )

    return {
        "enabled": True,
        "n_config_ids_in_retry": len(retry_by_config),
        "n_config_ids_compared_to_remaining_base": compared,
        "n_mismatches": 0,
    }


def _replace_rows(
    *,
    base_columns: Sequence[str],
    base_rows: Sequence[Dict[str, str]],
    retry_rows: Sequence[Dict[str, str]],
    skip_feature_check: bool,
) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    base_by_run_id = _assert_unique_run_ids(base_rows, "Base CSV")
    retry_by_run_id = _assert_unique_run_ids(retry_rows, "Retry CSV")
    _assert_unique_pair_keys(base_rows, "Base CSV")
    _assert_unique_pair_keys(retry_rows, "Retry CSV")

    retry_run_ids = list(retry_by_run_id.keys())
    missing_in_base = [run_id for run_id in retry_run_ids if run_id not in base_by_run_id]
    if missing_in_base:
        sample = ", ".join(missing_in_base[:20])
        raise ValueError(
            "Retry CSV contains run_id values that are missing from the base CSV "
            f"(showing up to 20): {sample}"
        )

    replace_set = set(retry_run_ids)
    remaining_base_rows = [row for row in base_rows if (row.get("run_id") or "").strip() not in replace_set]
    n_deleted = len(base_rows) - len(remaining_base_rows)
    n_inserted = len(retry_rows)

    if not (n_deleted == n_inserted == len(retry_run_ids)):
        raise ValueError(
            "Replace count mismatch: "
            f"n_deleted={n_deleted}, n_inserted={n_inserted}, n_retry_keys={len(retry_run_ids)}"
        )

    feature_columns = _feature_columns(base_columns)
    if skip_feature_check:
        feature_check_meta: Dict[str, Any] = {"enabled": False}
    else:
        feature_check_meta = _check_feature_consistency(
            remaining_base_rows=remaining_base_rows,
            retry_rows=retry_rows,
            feature_columns=feature_columns,
        )

    # Keep only declared columns so schema stays identical to base.
    normalized_retry_rows = [
        {column: row.get(column, "") for column in base_columns} for row in retry_rows
    ]
    merged_rows = remaining_base_rows + normalized_retry_rows
    if len(merged_rows) != len(base_rows):
        raise ValueError(
            "Final row count differs from base after replace: "
            f"final={len(merged_rows)}, base={len(base_rows)}"
        )

    merged_rows.sort(key=_row_sort_key)
    _assert_unique_run_ids(merged_rows, "Replaced CSV")
    _assert_unique_pair_keys(merged_rows, "Replaced CSV")

    summary = {
        "n_base_rows": len(base_rows),
        "n_retry_rows": len(retry_rows),
        "n_deleted": n_deleted,
        "n_inserted": n_inserted,
        "n_final_rows": len(merged_rows),
        "replaced_run_ids": sorted(retry_run_ids),
        "feature_check": feature_check_meta,
        "feature_columns": feature_columns,
    }
    return merged_rows, summary


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    _, default_base_csv = _default_paths()
    default_out_csv = default_base_csv.with_name("all_aggregated_measurements_replaced.csv")
    default_out_meta = default_base_csv.with_name("all_aggregated_measurements_replaced.meta.json")

    parser = argparse.ArgumentParser(
        description=(
            "Replace remounted XZ measurement rows in a copy of all_aggregated_measurements.csv."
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
        help="Path to the retry/remount aggregation CSV.",
    )
    parser.add_argument(
        "--out-csv",
        type=Path,
        default=default_out_csv,
        help=f"Output CSV path (default: {default_out_csv})",
    )
    parser.add_argument(
        "--out-meta",
        type=Path,
        default=default_out_meta,
        help=f"Output metadata JSON path (default: {default_out_meta})",
    )
    parser.add_argument(
        "--skip-feature-check",
        action="store_true",
        help="Skip feature-vector consistency checks against remaining base rows.",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)

    base_csv: Path = args.base_csv
    retry_csv: Path = args.retry_csv
    out_csv: Path = args.out_csv
    out_meta: Path = args.out_meta

    if not base_csv.is_file():
        raise FileNotFoundError(f"Base CSV not found: {base_csv}")
    if not retry_csv.is_file():
        raise FileNotFoundError(f"Retry CSV not found: {retry_csv}")
    if out_csv.resolve() == base_csv.resolve():
        raise ValueError(
            "Refusing to overwrite the base CSV in place. Choose a different --out-csv path."
        )

    base_columns, base_rows = _read_csv(base_csv)
    retry_columns, retry_rows = _read_csv(retry_csv)
    _require_columns(base_columns, base_csv)
    _require_columns(retry_columns, retry_csv)

    if base_columns != retry_columns:
        raise ValueError(
            "Schema mismatch between base and retry CSV.\n"
            f"base columns ({len(base_columns)}): {base_columns}\n"
            f"retry columns ({len(retry_columns)}): {retry_columns}"
        )

    if not retry_rows:
        raise ValueError(f"Retry CSV is empty: {retry_csv}")

    merged_rows, replace_summary = _replace_rows(
        base_columns=base_columns,
        base_rows=base_rows,
        retry_rows=retry_rows,
        skip_feature_check=bool(args.skip_feature_check),
    )

    _write_csv(out_csv, base_columns, merged_rows)

    meta_out: Dict[str, Any] = {
        "created_utc": _utc_now_iso(),
        "base_csv": str(base_csv.resolve()),
        "retry_csv": str(retry_csv.resolve()),
        "out_csv": str(out_csv.resolve()),
        "replacement_key": "run_id",
        "n_base_rows": replace_summary["n_base_rows"],
        "n_retry_rows": replace_summary["n_retry_rows"],
        "n_deleted": replace_summary["n_deleted"],
        "n_inserted": replace_summary["n_inserted"],
        "n_final_rows": replace_summary["n_final_rows"],
        "n_replaced_run_ids": len(replace_summary["replaced_run_ids"]),
        "replaced_run_ids": replace_summary["replaced_run_ids"],
        "feature_check": replace_summary["feature_check"],
        "columns": list(base_columns),
        "sorted_by": [
            "config_id asc",
            "workload_ladder order: sil_lofo, sil_loco, can_lodo, ew8",
            "corpus_variant (alphabetical except ew8 linear 100 -> 10)",
        ],
    }
    out_meta.parent.mkdir(parents=True, exist_ok=True)
    out_meta.write_text(json.dumps(meta_out, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    print(f"Wrote replaced CSV: {out_csv}")
    print(f"Wrote meta:         {out_meta}")
    print(
        "Counts: "
        f"base={replace_summary['n_base_rows']}, "
        f"retry={replace_summary['n_retry_rows']}, "
        f"deleted={replace_summary['n_deleted']}, "
        f"inserted={replace_summary['n_inserted']}, "
        f"final={replace_summary['n_final_rows']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
