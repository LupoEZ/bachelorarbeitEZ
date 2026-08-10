#!/usr/bin/env python3
"""Merge all XZ aggregation artifacts into one consolidated CSV dataset.

This script scans `Coding/Experiment-Daten/xz/aggregationen/` for aggregation
folders like `am_2108921/` that contain:
- `aggregated_measurements.csv`
- `aggregated_measurements.meta.json`

It validates that all source CSVs share the same schema, merges all measurement
rows into one consolidated CSV, aborts on duplicate config IDs or duplicate
configuration tuples, and writes a summary metadata JSON beside the merged CSV.

Outputs by default:
- `Coding/Experiment-Daten/xz/aggregationen/all_aggregated_measurements.csv`
- `Coding/Experiment-Daten/xz/aggregationen/all_aggregated_measurements.meta.json`

Python: 3.10+
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, DefaultDict, Dict, List, Optional, Sequence, Tuple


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


def _utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _default_paths() -> Tuple[Path, Path, Path]:
    coding_root = Path(__file__).resolve().parents[3]
    aggregations_root = coding_root / "Experiment-Daten" / "xz" / "aggregationen"
    out_csv = aggregations_root / "all_aggregated_measurements.csv"
    out_meta = aggregations_root / "all_aggregated_measurements.meta.json"
    return aggregations_root, out_csv, out_meta


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    aggregations_root, default_out_csv, default_out_meta = _default_paths()

    parser = argparse.ArgumentParser(
        description="Merge all XZ aggregated measurement CSVs into one consolidated dataset."
    )
    parser.add_argument(
        "--aggregations-root",
        type=Path,
        default=aggregations_root,
        help=f"Directory containing am_*/ aggregation folders (default: {aggregations_root})",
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
    return parser.parse_args(list(argv) if argv is not None else None)


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}, got: {type(data).__name__}")
    return data


def _read_csv_rows(path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV has no header: {path}")
        fieldnames = list(reader.fieldnames)
        rows = [dict(row) for row in reader]
    return fieldnames, rows


def _feature_columns_from_columns(columns: Sequence[str]) -> List[str]:
    return [column for column in columns if column not in _BASE_COLUMNS]


def _discover_aggregation_dirs(aggregations_root: Path) -> List[Path]:
    if not aggregations_root.exists() or not aggregations_root.is_dir():
        raise FileNotFoundError(f"Aggregations root not found or not a directory: {aggregations_root}")

    discovered: List[Path] = []
    for child in sorted(aggregations_root.iterdir()):
        if not child.is_dir():
            continue
        csv_path = child / "aggregated_measurements.csv"
        meta_path = child / "aggregated_measurements.meta.json"
        if csv_path.is_file() and meta_path.is_file():
            discovered.append(child)

    if not discovered:
        raise RuntimeError(f"No aggregation folders with CSV + meta.json found under: {aggregations_root}")
    return discovered


def _normalize_tuple_value(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _human_sort_key(value: Any) -> Tuple[int, Any]:
    if value in (None, ""):
        return (1, "")

    text = str(value)
    try:
        return (0, int(text))
    except ValueError:
        return (0, text)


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


def _row_sort_key(row: Dict[str, Any]) -> Tuple[int, int, Any]:
    config_id = int(str(row["config_id"]))
    workload_ladder = str(row["workload_ladder"])
    corpus_variant = str(row["corpus_variant"])

    if workload_ladder == "ew8":
        ew8_group, ew8_pct = _ew8_variant_rank(corpus_variant)
        return (config_id, _workload_group_rank(workload_ladder), (ew8_group, -ew8_pct))

    return (config_id, _workload_group_rank(workload_ladder), corpus_variant)


def _validate_required_columns(columns: Sequence[str], source_dir: Path) -> None:
    missing = [column for column in _BASE_COLUMNS if column not in columns]
    if missing:
        raise ValueError(f"Missing required columns in {source_dir / 'aggregated_measurements.csv'}: {missing}")


def _format_config_tuple(feature_columns: Sequence[str], feature_values: Sequence[str]) -> str:
    return ", ".join(f"{name}={value}" for name, value in zip(feature_columns, feature_values))


def _raise_duplicate_config_id_error(
    duplicates: Dict[str, List[Dict[str, Any]]],
    feature_columns: Sequence[str],
) -> None:
    lines = ["Duplicate config_id values detected across aggregations:"]
    for config_id in sorted(duplicates, key=lambda value: int(value)):
        entries = duplicates[config_id]
        lines.append(f"- config_id={config_id}")
        for entry in entries:
            tuple_text = _format_config_tuple(feature_columns, entry["feature_values"])
            lines.append(f"  source={entry['source_dir']} tuple=({tuple_text})")
    raise ValueError("\n".join(lines))


def _raise_duplicate_config_tuple_error(
    duplicates: Dict[Tuple[str, ...], List[Dict[str, Any]]],
    feature_columns: Sequence[str],
) -> None:
    lines = ["Duplicate configuration tuples detected across different config_id values:"]
    for feature_values, entries in sorted(
        duplicates.items(),
        key=lambda item: [_human_sort_key(value) for value in item[0]],
    ):
        tuple_text = _format_config_tuple(feature_columns, feature_values)
        lines.append(f"- tuple=({tuple_text})")
        for entry in sorted(entries, key=lambda item: (int(item["config_id"]), item["source_dir"])):
            lines.append(f"  config_id={entry['config_id']} source={entry['source_dir']}")
    raise ValueError("\n".join(lines))


def _check_duplicate_configs(
    rows: Sequence[Dict[str, str]],
    *,
    columns: Sequence[str],
) -> Dict[str, Any]:
    feature_columns = _feature_columns_from_columns(columns)
    configs_by_id: Dict[str, Tuple[str, ...]] = {}
    config_sources: DefaultDict[str, List[Dict[str, Any]]] = defaultdict(list)
    tuple_sources: DefaultDict[Tuple[str, ...], List[Dict[str, Any]]] = defaultdict(list)

    for row in rows:
        config_id = _normalize_tuple_value(row.get("config_id"))
        source_dir = _normalize_tuple_value(row.get("_source_aggregation_dir"))
        feature_values = tuple(_normalize_tuple_value(row.get(column)) for column in feature_columns)

        if not config_id:
            raise ValueError("Encountered row without config_id during duplicate checks")

        existing = configs_by_id.get(config_id)
        if existing is None:
            configs_by_id[config_id] = feature_values
            config_sources[config_id].append(
                {
                    "config_id": config_id,
                    "source_dir": source_dir,
                    "feature_values": feature_values,
                }
            )
            tuple_sources[feature_values].append(
                {
                    "config_id": config_id,
                    "source_dir": source_dir,
                }
            )
            continue

        if existing != feature_values:
            config_sources[config_id].append(
                {
                    "config_id": config_id,
                    "source_dir": source_dir,
                    "feature_values": feature_values,
                }
            )
            _raise_duplicate_config_id_error({config_id: config_sources[config_id]}, feature_columns)

        if source_dir not in {entry["source_dir"] for entry in config_sources[config_id]}:
            config_sources[config_id].append(
                {
                    "config_id": config_id,
                    "source_dir": source_dir,
                    "feature_values": feature_values,
                }
            )

    duplicate_config_ids = {
        config_id: entries for config_id, entries in config_sources.items() if len(entries) > 1
    }
    if duplicate_config_ids:
        _raise_duplicate_config_id_error(duplicate_config_ids, feature_columns)

    duplicate_tuples = {
        feature_values: entries
        for feature_values, entries in tuple_sources.items()
        if len({entry["config_id"] for entry in entries}) > 1
    }
    if duplicate_tuples:
        _raise_duplicate_config_tuple_error(duplicate_tuples, feature_columns)

    return {
        "n_unique_config_ids": len(configs_by_id),
        "n_unique_configuration_tuples": len(tuple_sources),
        "feature_columns": feature_columns,
    }


def _merge_aggregations(aggregation_dirs: Sequence[Path]) -> Tuple[List[str], List[Dict[str, str]], Dict[str, Any]]:
    merged_rows: List[Dict[str, str]] = []
    canonical_columns: Optional[List[str]] = None
    source_summaries: List[Dict[str, Any]] = []
    failed_runs_total = 0
    skipped_runs_total = 0

    for source_dir in aggregation_dirs:
        csv_path = source_dir / "aggregated_measurements.csv"
        meta_path = source_dir / "aggregated_measurements.meta.json"

        meta = _read_json(meta_path)
        columns_meta = meta.get("columns")
        if not isinstance(columns_meta, list) or not all(isinstance(item, str) for item in columns_meta):
            raise ValueError(f"Metadata field 'columns' is missing or invalid in {meta_path}")

        csv_columns, rows = _read_csv_rows(csv_path)
        _validate_required_columns(csv_columns, source_dir)

        if csv_columns != list(columns_meta):
            raise ValueError(
                f"Column mismatch between CSV header and metadata in {source_dir}: "
                f"csv={csv_columns}, meta={columns_meta}"
            )

        if canonical_columns is None:
            canonical_columns = list(csv_columns)
        elif csv_columns != canonical_columns:
            raise ValueError(
                f"Column mismatch across aggregation CSVs. "
                f"Expected {canonical_columns} but found {csv_columns} in {csv_path}"
            )

        for row in rows:
            merged_row = {column: row.get(column, "") for column in csv_columns}
            merged_row["_source_aggregation_dir"] = source_dir.name
            merged_rows.append(merged_row)

        failed_runs = meta.get("failed_run_ids_missing_measurement", [])
        skipped_runs = meta.get("skipped_runs", [])
        if not isinstance(failed_runs, list):
            raise TypeError(f"Metadata field 'failed_run_ids_missing_measurement' must be a list in {meta_path}")
        if not isinstance(skipped_runs, list):
            raise TypeError(f"Metadata field 'skipped_runs' must be a list in {meta_path}")

        failed_runs_total += len(failed_runs)
        skipped_runs_total += len(skipped_runs)
        source_summaries.append(
            {
                "aggregation_dir": source_dir.name,
                "csv_path": str(csv_path),
                "meta_path": str(meta_path),
                "results_root": meta.get("results_root"),
                "configs_csv": meta.get("configs_csv"),
                "n_rows_written": meta.get("n_rows_written"),
                "n_runs_discovered": meta.get("n_runs_discovered"),
                "n_failed_missing_measurement": len(failed_runs),
                "n_skipped_runs": len(skipped_runs),
            }
        )

    if canonical_columns is None:
        raise RuntimeError("No canonical CSV schema could be determined")

    merged_rows.sort(key=_row_sort_key)
    duplicate_summary = _check_duplicate_configs(merged_rows, columns=canonical_columns)

    cleaned_rows = []
    for row in merged_rows:
        cleaned_rows.append({column: row.get(column, "") for column in canonical_columns})

    merge_meta = {
        "n_source_aggregations": len(aggregation_dirs),
        "n_rows_merged": len(cleaned_rows),
        "n_failed_missing_measurement_total": failed_runs_total,
        "n_skipped_runs_total": skipped_runs_total,
        "sources": source_summaries,
        "duplicate_checks": duplicate_summary,
    }
    return canonical_columns, cleaned_rows, merge_meta


def _write_csv(path: Path, columns: Sequence[str], rows: Sequence[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns))
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in columns})


def _write_meta(
    *,
    path: Path,
    aggregations_root: Path,
    out_csv: Path,
    columns: Sequence[str],
    rows: Sequence[Dict[str, str]],
    merge_meta: Dict[str, Any],
) -> None:
    feature_columns = _feature_columns_from_columns(columns)
    unique_corpus_variants = sorted({str(row["corpus_variant"]) for row in rows})

    meta_out: Dict[str, Any] = {
        "created_utc": _utc_now_iso(),
        "aggregations_root": str(aggregations_root),
        "output_csv": str(out_csv),
        "n_source_aggregations": merge_meta["n_source_aggregations"],
        "n_rows_written": len(rows),
        "n_unique_config_ids": merge_meta["duplicate_checks"]["n_unique_config_ids"],
        "n_unique_configuration_tuples": merge_meta["duplicate_checks"]["n_unique_configuration_tuples"],
        "n_unique_corpus_variants": len(unique_corpus_variants),
        "n_failed_missing_measurement_total": merge_meta["n_failed_missing_measurement_total"],
        "n_skipped_runs_total": merge_meta["n_skipped_runs_total"],
        "columns": list(columns),
        "feature_columns": feature_columns,
        "sorted_by": [
            "config_id asc",
            "workload_ladder order: sil_lofo, sil_loco, can_lodo, ew8",
            "corpus_variant (alphabetical except ew8 linear 100 -> 10)",
        ],
        "duplicate_checks": merge_meta["duplicate_checks"],
        "source_aggregations": merge_meta["sources"],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta_out, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)

    aggregation_dirs = _discover_aggregation_dirs(args.aggregations_root)
    columns, rows, merge_meta = _merge_aggregations(aggregation_dirs)

    _write_csv(args.out_csv, columns, rows)
    _write_meta(
        path=args.out_meta,
        aggregations_root=args.aggregations_root,
        out_csv=args.out_csv,
        columns=columns,
        rows=rows,
        merge_meta=merge_meta,
    )

    print(f"Merged aggregations: {len(aggregation_dirs)}")
    print(f"Wrote CSV:  {args.out_csv}")
    print(f"Wrote meta: {args.out_meta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
