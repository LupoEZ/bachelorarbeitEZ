"""Import jump3r measurements (Mühlbauer et al.) into the processed BachelorarbeitEZ schema.

This module turns the two dashboard CSVs from the Mühlbauer reference artefact into a single
processed dataset:
- `measurements.csv`: runtime measurements per (workload, config_id); `time` is in seconds
  (GNU `/usr/bin/time` elapsed real time / wall-clock, format `%e`)
- `sample.csv`: configuration option values per config_id

The importer joins both tables on `config_id`, normalizes dtypes (e.g. bool options to 0/1),
and writes:
- `BachelorarbeitEZ/pipeline/data/processed/jump3r.csv`
- `BachelorarbeitEZ/pipeline/data/processed/jump3r_metadata.json` (provenance + quality checks)

Expected local raw inputs (copied into the artefact beforehand):
- `BachelorarbeitEZ/pipeline/data/raw/jump3r/measurements.csv`
- `BachelorarbeitEZ/pipeline/data/raw/jump3r/sample.csv`

Run:
    python -m data_import.import_jump3r --help

See also (German implementation notes):
- `BachelorarbeitEZ/docs/implementierung/data-import-jump3r.md`
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd

from data_import.filtering import filter_complete_measurements
from utils.io_utils import now_utc_iso, write_json
from utils.project_paths import coding_root_from_file
from utils.schema import (
    COL_CONFIG_ID,
    COL_SOURCE,
    COL_SYSTEM,
    COL_WORKLOAD_ID,
    DEFAULT_SCHEMA,
    SCHEMA_VERSION,
    infer_feature_columns,
)


def default_raw_paths() -> tuple[Path, Path]:
    """Return default paths for local raw jump3r CSV copies."""

    coding_root = coding_root_from_file(__file__)
    # Data locality rule: keep a copy of the reference inputs inside the artefact.
    base = coding_root / "BachelorarbeitEZ" / "pipeline" / "data" / "raw" / "jump3r"
    return base / "measurements.csv", base / "sample.csv"


def default_output_paths() -> tuple[Path, Path]:
    """Return default output paths for the processed dataset and metadata."""

    coding_root = coding_root_from_file(__file__)
    out_dir = coding_root / "BachelorarbeitEZ" / "pipeline" / "data" / "processed"
    return out_dir / "jump3r.csv", out_dir / "jump3r_metadata.json"


def _coerce_bool_01(s: pd.Series) -> pd.Series:
    """Normalize boolean-ish option columns from jump3r data to 0/1 integers.

    Handles native bool dtype and common "True"/"False" string encodings.
    Non-boolean columns are returned unchanged.
    """

    if s.dtype == bool:
        return s.astype(int)
    # Common case in CSVs: "True"/"False" strings (possibly with whitespace).
    if s.dtype == object:
        lowered = s.astype(str).str.strip().str.lower()
        if set(lowered.unique()).issubset({"true", "false"}):
            return lowered.map({"true": 1, "false": 0}).astype(int)
    return s


def load_jump3r_raw(*, measurements_csv: Path, sample_csv: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load the raw jump3r CSV inputs (measurements + sample table)."""

    missing = [p for p in (measurements_csv, sample_csv) if not p.exists()]
    if missing:
        expected_base = coding_root_from_file(__file__) / "BachelorarbeitEZ" / "pipeline" / "data" / "raw" / "jump3r"
        missing_str = "\n".join(f"- {p}" for p in missing)
        raise FileNotFoundError(
            "Missing raw input file(s):\n"
            f"{missing_str}\n\n"
            f"Copy the raw CSVs into {expected_base} (measurements.csv, sample.csv) "
            "or provide explicit paths via --measurements/--sample."
        )

    measurements = pd.read_csv(measurements_csv)
    sample = pd.read_csv(sample_csv)
    return measurements, sample


def build_processed_jump3r(
    *,
    measurements: pd.DataFrame,
    sample: pd.DataFrame,
    source: str = "muehlbauer",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build the processed jump3r dataframe (schema: ids + metric + features).

    Steps (high-level):
    - Normalize column names (e.g. workload -> workload_id)
    - Coerce ids and option columns to stable dtypes
    - Join measurements with configuration options on config_id
    - Validate against the processed schema (requires the 'time' metric)
    """

    # Normalize column names for the canonical schema.
    # We accept either the original `workload` column name or the already-normalized `workload_id`.
    if "workload" not in measurements.columns and COL_WORKLOAD_ID not in measurements.columns:
        raise ValueError(
            "Required column missing in jump3r measurements: 'workload' (or already-normalized 'workload_id')."
        )
    measurements = measurements.rename(columns={"workload": COL_WORKLOAD_ID})

    # `config_id` is the required join key for this importer.
    missing_required: list[str] = []
    if COL_CONFIG_ID not in measurements.columns:
        missing_required.append(f"measurements.{COL_CONFIG_ID}")
    if COL_CONFIG_ID not in sample.columns:
        missing_required.append(f"sample.{COL_CONFIG_ID}")
    if missing_required:
        raise ValueError(
            "Required column(s) missing for jump3r import: "
            f"{', '.join(missing_required)}. "
            "The importer expects 'config_id' to be present in both measurements.csv and sample.csv."
        )

    # Coerce ids to numeric ints (the join key must be stable).
    try:
        measurements[COL_CONFIG_ID] = pd.to_numeric(measurements[COL_CONFIG_ID], errors="raise").astype(int)
        sample[COL_CONFIG_ID] = pd.to_numeric(sample[COL_CONFIG_ID], errors="raise").astype(int)
    except (ValueError, TypeError) as e:
        raise ValueError(
            "Failed to parse 'config_id' as integer for jump3r import. "
            "Ensure both measurements.csv and sample.csv contain a numeric config_id column."
        ) from e

    # Coerce booleans in the sample (option values) to 0/1. Keep numeric columns as-is.
    for col in sample.columns:
        if col == COL_CONFIG_ID:
            continue
        sample[col] = _coerce_bool_01(sample[col])

    # Join measurement rows with their option values (many measurements per config_id).
    df = measurements.merge(sample, on=COL_CONFIG_ID, how="left", validate="many_to_one")
    df.insert(0, COL_SOURCE, source)
    df.insert(0, COL_SYSTEM, "jump3r")

    # Schema validation (requires time metric to exist)
    DEFAULT_SCHEMA.validate_columns(columns=df.columns, required_metrics=("time",))

    # Stable column order: ids -> metrics -> features
    metric_cols = ["time"]
    feature_cols = infer_feature_columns(columns=list(df.columns), metric_columns=metric_cols)
    ordered_cols = [COL_SYSTEM, COL_SOURCE, COL_WORKLOAD_ID, COL_CONFIG_ID] + metric_cols + feature_cols
    df = df[ordered_cols]
    filtering = filter_complete_measurements(
        df=df,
        required_columns=[COL_WORKLOAD_ID, COL_CONFIG_ID] + metric_cols + feature_cols,
    )
    df = filtering.df

    return df, filtering.metadata


def compute_quality_checks(df: pd.DataFrame, *, filtering_metadata: dict[str, Any]) -> dict[str, Any]:
    """Compute lightweight data quality checks for the processed dataset."""

    # Keys / basic size stats
    n_rows = int(len(df))
    n_cols = int(df.shape[1])
    n_workloads = int(df[COL_WORKLOAD_ID].nunique())
    n_configs = int(df[COL_CONFIG_ID].nunique()) if COL_CONFIG_ID in df.columns else None

    # Duplicates for (config_id, workload_id) pairs (should usually be 0)
    dup_key_count = int(df.duplicated(subset=[COL_CONFIG_ID, COL_WORKLOAD_ID]).sum())

    # If the dataset is a full grid, we'd expect workloads * configs rows.
    expected = int(n_workloads * n_configs) if (n_workloads is not None and n_configs is not None) else None
    missing_pairs = int(expected - n_rows) if expected is not None else None

    time_desc = None
    if "time" in df.columns:
        s = pd.to_numeric(df["time"], errors="coerce")
        time_desc = {
            "count": int(s.count()),
            "missing": int(s.isna().sum()),
            "min": float(s.min()),
            "median": float(s.median()),
            "max": float(s.max()),
            "mean": float(s.mean()),
        }

    metric_cols = ["time"] if "time" in df.columns else []
    feature_cols = infer_feature_columns(columns=list(df.columns), metric_columns=metric_cols)
    n_rows_missing_any_feature = int(df[feature_cols].isna().any(axis=1).sum()) if feature_cols else 0

    return {
        "n_rows": n_rows,
        "n_cols": n_cols,
        "n_workloads": n_workloads,
        "n_configs": n_configs,
        "duplicate_pairs_config_workload": dup_key_count,
        "expected_pairs_config_workload": expected,
        "missing_pairs_config_workload": missing_pairs,
        "time": time_desc,
        "rows_with_any_missing_feature": n_rows_missing_any_feature,
        "filtering": filtering_metadata,
    }


def run_import(
    *,
    measurements_csv: Path,
    sample_csv: Path,
    out_csv: Path,
    out_metadata_json: Path,
) -> None:
    """End-to-end import: read raw CSVs, build processed dataset, write outputs."""

    measurements, sample = load_jump3r_raw(measurements_csv=measurements_csv, sample_csv=sample_csv)
    df, filtering_metadata = build_processed_jump3r(measurements=measurements, sample=sample)

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False)

    metric_cols = ["time"]
    feature_cols = infer_feature_columns(columns=list(df.columns), metric_columns=metric_cols)
    meta = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": now_utc_iso(),
        "system": "jump3r",
        "source": "muehlbauer",
        "raw_paths": {
            "measurements_csv": str(measurements_csv),
            "sample_csv": str(sample_csv),
        },
        "output_paths": {
            "processed_csv": str(out_csv),
        },
        "columns": {
            "id_columns": [COL_SYSTEM, COL_SOURCE, COL_WORKLOAD_ID, COL_CONFIG_ID],
            "metric_columns": metric_cols,
            "feature_columns": feature_cols,
        },
        "quality_checks": compute_quality_checks(df, filtering_metadata=filtering_metadata),
        "notes": {
            "units": {"time": "second"},
        },
    }
    write_json(out_metadata_json, meta)


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the importer entry point."""

    default_meas, default_sample = default_raw_paths()
    default_out_csv, default_out_meta = default_output_paths()

    p = argparse.ArgumentParser(description="Import Mühlbauer jump3r dashboard CSVs into processed schema.")
    p.add_argument("--measurements", type=Path, default=default_meas)
    p.add_argument("--sample", type=Path, default=default_sample)
    p.add_argument("--out-csv", type=Path, default=default_out_csv)
    p.add_argument("--out-metadata", type=Path, default=default_out_meta)
    return p.parse_args()


def main() -> None:
    """CLI entry point (used by `python -m ...`)."""

    args = _parse_args()
    run_import(
        measurements_csv=args.measurements,
        sample_csv=args.sample,
        out_csv=args.out_csv,
        out_metadata_json=args.out_metadata,
    )


if __name__ == "__main__":
    main()

