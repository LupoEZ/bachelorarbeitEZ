"""Import XZ ladder measurements into the processed BachelorarbeitEZ schema.

This importer targets the aggregated measurement CSV produced by the local XZ
measurement workflow under `Coding/Experiment-Daten/xz/aggregationen/`.
The aggregation already contains a ready-to-use `workload_ladder`, so the import
mainly normalizes identifiers, targets, and feature columns for the shared pipeline.

Outputs:
- `BachelorarbeitEZ/pipeline/data/processed/xz.csv`
- `BachelorarbeitEZ/pipeline/data/processed/xz_metadata.json`
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd

from data_import.filtering import filter_complete_measurements
from data_import.quality_checks import (
    check_duplicate_feature_configs,
    check_modified_zscore_outliers,
    check_positive_metrics,
)
from utils.io_utils import now_utc_iso, write_json
from utils.project_paths import coding_root_from_file
from utils.schema import (
    COL_CONFIG_ID,
    COL_SOURCE,
    COL_SYSTEM,
    COL_WORKLOAD_ID,
    COL_WORKLOAD_LADDER,
    DEFAULT_SCHEMA,
    SCHEMA_VERSION,
)


def default_raw_csv() -> Path:
    """Return the current default XZ aggregation CSV used for importer tests."""

    coding_root = coding_root_from_file(__file__)
    return (
        coding_root
        / "Experiment-Daten"
        / "xz"
        / "aggregationen"
        / "all_aggregated_measurements.csv"
    )


def default_output_paths() -> tuple[Path, Path]:
    """Return default output paths for the processed XZ dataset and metadata."""

    coding_root = coding_root_from_file(__file__)
    out_dir = coding_root / "BachelorarbeitEZ" / "pipeline" / "data" / "processed"
    return out_dir / "xz.csv", out_dir / "xz_metadata.json"


def load_xz_raw(*, raw_csv: Path) -> pd.DataFrame:
    """Load the aggregated XZ measurement CSV."""

    if not raw_csv.exists():
        raise FileNotFoundError(
            f"Missing XZ aggregated measurements CSV: {raw_csv}. "
            "Provide --raw-csv explicitly or update the importer default path."
        )
    return pd.read_csv(raw_csv)


def build_processed_xz(
    *,
    raw_df: pd.DataFrame,
    source: str = "measurement",
) -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame, list[str], list[str]]:
    """Build the processed XZ dataframe (ids + targets + features + context)."""

    required_cols = [
        "corpus_variant",
        "config_id",
        "workload_ladder",
        "time_s",
        "energy_total_joule",
    ]
    missing = [c for c in required_cols if c not in raw_df.columns]
    if missing:
        raise ValueError(f"Missing required XZ import columns: {missing}")

    df = raw_df.copy()
    df[COL_WORKLOAD_ID] = df["corpus_variant"].astype(str).str.strip()
    df[COL_WORKLOAD_LADDER] = df[COL_WORKLOAD_LADDER].astype(str).str.strip()
    df[COL_CONFIG_ID] = pd.to_numeric(df[COL_CONFIG_ID], errors="raise").astype(int)
    df["time"] = pd.to_numeric(df["time_s"], errors="coerce")
    df["energy_total"] = pd.to_numeric(df["energy_total_joule"], errors="coerce")

    feature_cols = [
        c
        for c in raw_df.columns
        if c
        not in {
            "run_id",
            "corpus_name",
            "corpus_variant",
            COL_CONFIG_ID,
            COL_WORKLOAD_LADDER,
            "input_size_bytes",
            "output_size_bytes",
            "compression_ratio",
            "time_s",
            "energy_total_joule",
        }
    ]
    for col in feature_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df.insert(0, COL_SOURCE, source)
    df.insert(0, COL_SYSTEM, "xz")

    metric_cols = ["time", "energy_total"]
    context_cols = [COL_WORKLOAD_LADDER]
    ordered_cols = [COL_SYSTEM, COL_SOURCE, COL_WORKLOAD_ID, COL_CONFIG_ID] + metric_cols + feature_cols + context_cols
    df = df[ordered_cols]
    df_pre_filter = df
    filtering = filter_complete_measurements(
        df=df,
        required_columns=[COL_WORKLOAD_ID, COL_CONFIG_ID] + metric_cols + feature_cols,
    )
    df = filtering.df

    DEFAULT_SCHEMA.validate_columns(columns=df.columns, required_metrics=tuple(metric_cols))
    return df, filtering.metadata, df_pre_filter, metric_cols, feature_cols


def default_invalid_metrics_report_path(*, out_metadata_json: Path) -> Path:
    """Return the default sidecar report path for non-positive metric violations."""

    return out_metadata_json.with_name("xz_invalid_metrics.txt")


def default_outliers_report_path(*, out_metadata_json: Path) -> Path:
    """Return the default sidecar report path for combined outlier pairs."""

    return out_metadata_json.with_name("xz_outliers.txt")


def compute_quality_checks(
    df: pd.DataFrame,
    *,
    filtering_metadata: dict[str, Any],
    duplicate_feature_configs: dict[str, Any],
    invalid_performance_metrics: dict[str, Any],
    modified_zscore_outliers: dict[str, Any],
) -> dict[str, Any]:
    """Compute lightweight quality checks for the processed XZ dataset."""

    n_rows = int(len(df))
    n_cols = int(df.shape[1])
    n_workloads = int(df[COL_WORKLOAD_ID].nunique())
    n_ladders = int(df[COL_WORKLOAD_LADDER].nunique())
    n_configs = int(df[COL_CONFIG_ID].nunique())
    dup_pairs = int(df.duplicated(subset=[COL_CONFIG_ID, COL_WORKLOAD_ID]).sum())
    configs_per_workload = df.groupby(COL_WORKLOAD_ID)[COL_CONFIG_ID].nunique()

    return {
        "n_rows": n_rows,
        "n_cols": n_cols,
        "n_workloads": n_workloads,
        "n_ladders": n_ladders,
        "n_configs": n_configs,
        "duplicate_pairs_config_workload": dup_pairs,
        "duplicate_feature_configs": duplicate_feature_configs,
        "invalid_performance_metrics": invalid_performance_metrics,
        "modified_zscore_outliers": modified_zscore_outliers,
        "configs_per_workload": {
            "min": int(configs_per_workload.min()),
            "median": float(configs_per_workload.median()),
            "max": int(configs_per_workload.max()),
        },
        "time": {
            "count": int(df["time"].count()),
            "missing": int(df["time"].isna().sum()),
            "min": float(df["time"].min()) if df["time"].count() else None,
            "median": float(df["time"].median()) if df["time"].count() else None,
            "max": float(df["time"].max()) if df["time"].count() else None,
        },
        "energy_total": {
            "count": int(df["energy_total"].count()),
            "missing": int(df["energy_total"].isna().sum()),
            "min": float(df["energy_total"].min()) if df["energy_total"].count() else None,
            "median": float(df["energy_total"].median()) if df["energy_total"].count() else None,
            "max": float(df["energy_total"].max()) if df["energy_total"].count() else None,
        },
        "filtering": filtering_metadata,
    }


def run_import(*, raw_csv: Path, out_csv: Path, out_metadata_json: Path) -> None:
    """End-to-end XZ import."""

    raw_df = load_xz_raw(raw_csv=raw_csv)
    df, filtering_metadata, df_pre_filter, metric_cols, feature_cols = build_processed_xz(raw_df=raw_df)

    duplicate_feature_configs = check_duplicate_feature_configs(
        df=df_pre_filter,
        feature_cols=feature_cols,
    )
    invalid_performance_metrics = check_positive_metrics(
        df=df_pre_filter,
        metric_cols=metric_cols,
        report_path=default_invalid_metrics_report_path(out_metadata_json=out_metadata_json),
    )
    # Combined outlier scan on the final filtered dataframe (pipeline training input).
    modified_zscore_outliers = check_modified_zscore_outliers(
        df=df,
        metric_cols=metric_cols,
        report_path=default_outliers_report_path(out_metadata_json=out_metadata_json),
        tail_quantile=0.01,
        median_ratio_high=10.0,
    )

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False)

    meta = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": now_utc_iso(),
        "system": "xz",
        "source": "measurement",
        "raw_paths": {
            "aggregated_measurements_csv": str(raw_csv),
        },
        "output_paths": {
            "processed_csv": str(out_csv),
        },
        "columns": {
            "id_columns": [COL_SYSTEM, COL_SOURCE, COL_WORKLOAD_ID, COL_CONFIG_ID],
            "metric_columns": ["time", "energy_total"],
            "feature_columns": feature_cols,
            "context_columns": [COL_WORKLOAD_LADDER],
        },
        "quality_checks": compute_quality_checks(
            df,
            filtering_metadata=filtering_metadata,
            duplicate_feature_configs=duplicate_feature_configs,
            invalid_performance_metrics=invalid_performance_metrics,
            modified_zscore_outliers=modified_zscore_outliers,
        ),
        "notes": {
            "quality_check_policy": {
                "duplicate_feature_configs": "logging_only",
                "invalid_performance_metrics": "logging_only",
                "modified_zscore_outliers": "logging_only",
            },
            "units": {
                "time": "second",
                "energy_total": "joule",
            },
        },
    }
    write_json(out_metadata_json, meta)


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the XZ importer entry point."""

    default_out_csv, default_out_meta = default_output_paths()
    p = argparse.ArgumentParser(description="Import XZ aggregated measurements into processed schema.")
    p.add_argument("--raw-csv", type=Path, default=default_raw_csv())
    p.add_argument("--out-csv", type=Path, default=default_out_csv)
    p.add_argument("--out-metadata", type=Path, default=default_out_meta)
    return p.parse_args()


def main() -> None:
    """CLI entry point (used by `python -m ...`)."""

    args = _parse_args()
    run_import(
        raw_csv=args.raw_csv,
        out_csv=args.out_csv,
        out_metadata_json=args.out_metadata,
    )


if __name__ == "__main__":
    main()
