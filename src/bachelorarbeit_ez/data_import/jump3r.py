from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd

from bachelorarbeit_ez.io_utils import now_utc_iso, write_json
from bachelorarbeit_ez.schema import (
    COL_CONFIG_ID,
    COL_SOURCE,
    COL_SYSTEM,
    COL_WORKLOAD_ID,
    DEFAULT_SCHEMA,
    SCHEMA_VERSION,
    infer_feature_columns,
)


def _coding_root_from_here() -> Path:
    # .../Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/data_import/jump3r.py
    return Path(__file__).resolve().parents[4]


def default_raw_paths() -> tuple[Path, Path]:
    coding_root = _coding_root_from_here()
    base = (
        coding_root
        / "Mühlbauer Arbeit"
        / "artifact_excluding_raw_coverage"
        / "icse22_supplementary-main"
        / "dashboard"
        / "resources"
        / "jump3r"
    )
    return base / "measurements.csv", base / "sample.csv"


def default_output_paths() -> tuple[Path, Path]:
    coding_root = _coding_root_from_here()
    out_dir = coding_root / "BachelorarbeitEZ" / "data" / "processed"
    return out_dir / "jump3r.csv", out_dir / "jump3r_metadata.json"


def _coerce_bool_01(s: pd.Series) -> pd.Series:
    if s.dtype == bool:
        return s.astype(int)
    # common cases: "True"/"False" strings
    if s.dtype == object:
        lowered = s.astype(str).str.strip().str.lower()
        if set(lowered.unique()).issubset({"true", "false"}):
            return lowered.map({"true": 1, "false": 0}).astype(int)
    return s


def load_jump3r_raw(*, measurements_csv: Path, sample_csv: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    measurements = pd.read_csv(measurements_csv)
    sample = pd.read_csv(sample_csv)
    return measurements, sample


def build_processed_jump3r(
    *,
    measurements: pd.DataFrame,
    sample: pd.DataFrame,
    source: str = "muehlbauer",
) -> pd.DataFrame:
    # Normalize column names
    measurements = measurements.rename(columns={"workload": COL_WORKLOAD_ID})

    # Coerce dtypes
    if COL_CONFIG_ID in measurements.columns:
        measurements[COL_CONFIG_ID] = pd.to_numeric(measurements[COL_CONFIG_ID], errors="raise").astype(int)

    if COL_CONFIG_ID in sample.columns:
        sample[COL_CONFIG_ID] = pd.to_numeric(sample[COL_CONFIG_ID], errors="raise").astype(int)

    # Coerce booleans in sample to 0/1 (keep numeric columns as-is)
    for col in sample.columns:
        if col == COL_CONFIG_ID:
            continue
        sample[col] = _coerce_bool_01(sample[col])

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

    return df


def compute_quality_checks(df: pd.DataFrame) -> dict[str, Any]:
    # keys
    n_rows = int(len(df))
    n_cols = int(df.shape[1])
    n_workloads = int(df[COL_WORKLOAD_ID].nunique())
    n_configs = int(df[COL_CONFIG_ID].nunique()) if COL_CONFIG_ID in df.columns else None

    # duplicates for (config_id, workload_id)
    dup_key_count = int(df.duplicated(subset=[COL_CONFIG_ID, COL_WORKLOAD_ID]).sum())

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
    }


def run_import(
    *,
    measurements_csv: Path,
    sample_csv: Path,
    out_csv: Path,
    out_metadata_json: Path,
) -> None:
    measurements, sample = load_jump3r_raw(measurements_csv=measurements_csv, sample_csv=sample_csv)
    df = build_processed_jump3r(measurements=measurements, sample=sample)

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
        "quality_checks": compute_quality_checks(df),
        "notes": {
            "units": {"time": "unknown"},
        },
    }
    write_json(out_metadata_json, meta)


def _parse_args() -> argparse.Namespace:
    default_meas, default_sample = default_raw_paths()
    default_out_csv, default_out_meta = default_output_paths()

    p = argparse.ArgumentParser(description="Import Mühlbauer jump3r dashboard CSVs into processed schema.")
    p.add_argument("--measurements", type=Path, default=default_meas)
    p.add_argument("--sample", type=Path, default=default_sample)
    p.add_argument("--out-csv", type=Path, default=default_out_csv)
    p.add_argument("--out-metadata", type=Path, default=default_out_meta)
    return p.parse_args()


def main() -> None:
    args = _parse_args()
    run_import(
        measurements_csv=args.measurements,
        sample_csv=args.sample,
        out_csv=args.out_csv,
        out_metadata_json=args.out_metadata,
    )


if __name__ == "__main__":
    main()

