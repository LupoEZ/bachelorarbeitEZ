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
    # .../Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/data_import/lingeling.py
    return Path(__file__).resolve().parents[4]


def default_raw_dir() -> Path:
    coding_root = _coding_root_from_here()
    return coding_root / "input_sensitivity" / "data" / "lingeling"


def default_output_paths() -> tuple[Path, Path]:
    coding_root = _coding_root_from_here()
    out_dir = coding_root / "BachelorarbeitEZ" / "data" / "processed"
    return out_dir / "lingeling.csv", out_dir / "lingeling_metadata.json"


def _load_one_csv(path: Path, *, workload_id: str) -> pd.DataFrame:
    # skipinitialspace handles headers/values like ", 78846 , 7871.0 , 18"
    df = pd.read_csv(path, skipinitialspace=True)
    df = df.rename(columns={"configurationID": COL_CONFIG_ID})
    df.insert(0, COL_WORKLOAD_ID, workload_id)
    df.insert(0, COL_SOURCE, "lesoil")
    df.insert(0, COL_SYSTEM, "lingeling")
    return df


def build_processed_lingeling(
    *,
    raw_dir: Path,
    zero_vector_as_missing: bool = True,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    csv_paths = sorted(raw_dir.glob("*.csv"))
    if not csv_paths:
        raise FileNotFoundError(f"No *.csv files found in {raw_dir}")

    parts: list[pd.DataFrame] = []
    for p in csv_paths:
        workload_id = p.stem
        parts.append(_load_one_csv(p, workload_id=workload_id))

    df = pd.concat(parts, ignore_index=True)

    # Coerce numeric columns where possible
    if COL_CONFIG_ID in df.columns:
        df[COL_CONFIG_ID] = pd.to_numeric(df[COL_CONFIG_ID], errors="raise").astype(int)

    metric_cols = [c for c in ["conflicts", "cps", "reductions"] if c in df.columns]
    for c in metric_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # Treat all-zero metric vectors as missing (common timeout/failed-run encoding)
    zero_vector_rows = 0
    if zero_vector_as_missing and set(metric_cols) == {"conflicts", "cps", "reductions"}:
        mask = (df["conflicts"] == 0) & (df["cps"] == 0) & (df["reductions"] == 0)
        zero_vector_rows = int(mask.sum())
        df.loc[mask, metric_cols] = pd.NA

    # Coerce remaining feature columns (options) to numeric if possible
    feature_cols = infer_feature_columns(columns=list(df.columns), metric_columns=metric_cols)
    for c in feature_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # Column order: ids -> metrics -> features
    ordered_cols = [COL_SYSTEM, COL_SOURCE, COL_WORKLOAD_ID, COL_CONFIG_ID] + metric_cols + feature_cols
    df = df[ordered_cols]

    DEFAULT_SCHEMA.validate_columns(columns=df.columns, required_metrics=tuple(metric_cols))

    # Quality checks
    n_rows = int(len(df))
    n_cols = int(df.shape[1])
    n_workloads = int(df[COL_WORKLOAD_ID].nunique())
    n_configs = int(df[COL_CONFIG_ID].nunique())
    dup_pairs = int(df.duplicated(subset=[COL_CONFIG_ID, COL_WORKLOAD_ID]).sum())

    # Per-workload config coverage
    configs_per_workload = df.groupby(COL_WORKLOAD_ID)[COL_CONFIG_ID].nunique()
    expected_pairs = int(configs_per_workload.sum())
    missing_pairs = int(expected_pairs - n_rows)

    qc: dict[str, Any] = {
        "n_rows": n_rows,
        "n_cols": n_cols,
        "n_workloads": n_workloads,
        "n_configs": n_configs,
        "duplicate_pairs_config_workload": dup_pairs,
        "expected_pairs_config_workload_sum": expected_pairs,
        "missing_pairs_config_workload_sum": missing_pairs,
        "configs_per_workload": {
            "min": int(configs_per_workload.min()),
            "median": float(configs_per_workload.median()),
            "max": int(configs_per_workload.max()),
        },
        "zero_vector_rows_set_to_missing": zero_vector_rows,
    }
    for c in metric_cols:
        s = df[c]
        qc[c] = {
            "count": int(s.count()),
            "missing": int(s.isna().sum()),
            "min": float(s.min()) if s.count() else None,
            "median": float(s.median()) if s.count() else None,
            "max": float(s.max()) if s.count() else None,
        }

    meta = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": now_utc_iso(),
        "system": "lingeling",
        "source": "lesoil",
        "raw_paths": {
            "raw_dir": str(raw_dir),
            "n_files": len(csv_paths),
        },
        "columns": {
            "id_columns": [COL_SYSTEM, COL_SOURCE, COL_WORKLOAD_ID, COL_CONFIG_ID],
            "metric_columns": metric_cols,
            "feature_columns": feature_cols,
        },
        "quality_checks": qc,
        "notes": {
            "zero_vector_as_missing": zero_vector_as_missing,
            "units": {
                "conflicts": "unknown",
                "cps": "unknown",
                "reductions": "unknown",
            },
        },
    }

    return df, meta


def run_import(*, raw_dir: Path, out_csv: Path, out_metadata_json: Path, zero_vector_as_missing: bool) -> None:
    df, meta = build_processed_lingeling(raw_dir=raw_dir, zero_vector_as_missing=zero_vector_as_missing)

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False)
    meta["output_paths"] = {"processed_csv": str(out_csv)}
    write_json(out_metadata_json, meta)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Import Lesoil lingeling per-workload CSVs into processed schema.")
    p.add_argument("--raw-dir", type=Path, default=default_raw_dir())
    out_csv, out_meta = default_output_paths()
    p.add_argument("--out-csv", type=Path, default=out_csv)
    p.add_argument("--out-metadata", type=Path, default=out_meta)
    p.add_argument(
        "--keep-zero-vectors",
        action="store_true",
        default=False,
        help="Do not convert all-zero metric vectors (conflicts/cps/reductions) to missing.",
    )
    return p.parse_args()


def main() -> None:
    args = _parse_args()
    zero_vector_as_missing = not args.keep_zero_vectors
    run_import(
        raw_dir=args.raw_dir,
        out_csv=args.out_csv,
        out_metadata_json=args.out_metadata,
        zero_vector_as_missing=zero_vector_as_missing,
    )


if __name__ == "__main__":
    main()

