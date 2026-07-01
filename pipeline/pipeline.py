"""Pipeline: run workload-separated experiments and persist raw predictions.

This module implements step 4 of the thesis workflow: for each workload of a
configurable software system it trains a regression model and computes prediction
intervals via Conformal Prediction.

Inputs:
- A processed dataset CSV (canonical schema with workload + configuration ids)
- A matching metadata JSON that includes `columns.feature_columns`

Outputs (written to a run directory, typically under `BachelorarbeitEZ/pipeline/results/`):
- `predictions_test.csv`: per-test-sample raw experiment outputs
- `experiment_per_workload.csv`: workload-level experiment context
- `run_metadata.json`: run spec, resolved feature columns, environment versions

The in-memory return value mirrors the main sample-level CSV artefact:
- `predictions_df` corresponds to `predictions_test.csv` (one row per test sample)

Metric computation, aggregation, and plotting are intentionally handled by later
workflow steps so that all metric logic is centralized outside the experiment step.

This module is designed to be imported and called from notebooks or driver scripts
(it is not a CLI entry point).
"""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from ml import ModelName, SplitSpec, as_numpy_xy, make_model, split_train_test
from uq.conformal import CvPlusSpec, predict_intervals_cv_plus
from utils.io_utils import ensure_dirs, now_utc_iso, write_json
from utils.schema import (
    COL_CONFIG_ID,
    COL_SOURCE,
    COL_SYSTEM,
    COL_WORKLOAD_ID,
    get_feature_columns_from_metadata,
    validate_target_col,
)


CpMethod = Literal["cv_plus"]


@dataclass(frozen=True)
class RunSpec:
    """Configuration bundle for one pipeline run.

    Attributes:
        system: System identifier used for schema validation and labeling outputs.
        target_col: Target column name (e.g., performance metric) to predict.
        alpha: Miscoverage level for prediction intervals (target coverage: 1 - alpha).
        split: Train/test split specification (ratios + random seeds).
        cv_plus: Settings specific to CV+ prediction intervals.
    """

    system: str
    target_col: str
    alpha: float = 0.1
    split: SplitSpec = SplitSpec()
    cv_plus: CvPlusSpec = CvPlusSpec()


def _env_versions() -> dict[str, Any]:
    """Collect runtime environment versions for run metadata.

    Returns:
        A dictionary with Python/platform info and key library versions.

    Notes:
        Imports are done inside the function to keep top-level import time low and
        to avoid version queries during module import.
    """

    import numpy
    import pandas
    import sklearn

    try:
        import mapie  # type: ignore

        mapie_version: str | None = mapie.__version__
    except Exception:
        mapie_version = None

    return {
        "python": sys.version,
        "platform": platform.platform(),
        "numpy": numpy.__version__,
        "pandas": pandas.__version__,
        "sklearn": sklearn.__version__,
        "mapie": mapie_version,
    }


def load_processed(*, processed_csv: Path, metadata_json: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load a processed dataset and its importer metadata.

    Args:
        processed_csv: Path to the canonical processed CSV produced by an importer.
        metadata_json: Path to the matching metadata JSON file.

    Returns:
        A tuple `(df, meta)` where `df` is the dataset dataframe and `meta` is the
        parsed metadata dictionary.
    """

    df = pd.read_csv(processed_csv)
    meta = json.loads(metadata_json.read_text(encoding="utf-8"))
    return df, meta


def run_pipeline(
    *,
    df: pd.DataFrame,
    meta: dict[str, Any],
    model: ModelName,
    cp_method: CpMethod,
    spec: RunSpec,
    out_dir: Path,
) -> pd.DataFrame:
    """Run one experiment configuration and persist raw per-sample outputs.

    For each workload in the input dataframe, the pipeline:
    - filters to that workload and drops rows with missing target/features/ids
    - performs a deterministic split (based on `spec.split`)
    - trains the chosen regression model
    - computes prediction intervals using the selected CP method
    - appends test-only predictions/intervals for later metric computation

    The function persists only raw experiment artefacts into `out_dir`. Metric
    computation, aggregation, and plotting are handled by later workflow steps.

    Args:
        df: Processed dataset containing at least workload id, config id, features
            and the target column specified in `spec.target_col`.
        meta: Importer metadata dictionary. Must contain `columns.feature_columns`.
        model: Base regression model identifier used by `make_model`.
        cp_method: Conformal Prediction method ("cv_plus").
        spec: Run specification (system/target/alpha + split + method settings).
        out_dir: Output directory for this run; will be created if missing.

    Returns:
        `predictions_df` for this *single run configuration*.

        Granularity:
        - `predictions_df` has **one row per test sample** (only for non-skipped
          workloads).

        Notes:
        - Both dataframes include the run identifiers (`system`, `source`, `model`,
          `cp_method`, `target_col`, `alpha`) as well as `workload_id`.
        - `predictions_df` additionally includes `config_id` so analyses can align
          the same configuration across different workloads.
        - `predictions_df` may be empty if every workload is skipped.
        - Workload-level experiment context is written separately to
          `experiment_per_workload.csv` to keep sample-level artefacts normalized.

    Raises:
        ValueError: If required metadata (feature columns) is missing, or if
            `cp_method` is unknown.
    """
    validate_target_col(system=spec.system, target_col=spec.target_col)

    feature_cols = get_feature_columns_from_metadata(meta)
    if feature_cols is None:
        raise ValueError("Metadata missing columns.feature_columns; importers should populate this.")

    ensure_dirs(out_dir, create_figures_dir=True)

    # Each workload gets its own model fit + prediction interval computation.
    workloads = sorted(df[COL_WORKLOAD_ID].unique())

    pred_rows: list[pd.DataFrame] = []
    experiment_rows: list[dict[str, Any]] = []

    for workload_id in workloads:
        # Workload-scoped slice; copied to avoid chained assignment pitfalls downstream.
        df_workload = df[df[COL_WORKLOAD_ID] == workload_id].copy()
        n_before_dropna = int(len(df_workload))

        # Basic cleaning: enforce that target/features/config id exist for every sample.
        df_workload = df_workload.dropna(subset=[spec.target_col] + feature_cols + [COL_CONFIG_ID]) # type: ignore
        n_after_dropna = int(len(df_workload))

        # Guard: skip workloads with too few usable samples
        if n_after_dropna < 20:
            experiment_rows.append(
                {
                    COL_SYSTEM: spec.system,
                    COL_SOURCE: df_workload[COL_SOURCE].iloc[0] if n_after_dropna else None,
                    COL_WORKLOAD_ID: workload_id,
                    "model": model,
                    "cp_method": cp_method,
                    "target_col": spec.target_col,
                    "alpha": spec.alpha,
                    "n_total_before_dropna": n_before_dropna,
                    "n_total_after_dropna": n_after_dropna,
                    "n_train": 0,
                    "n_test": 0,
                    "status": "skipped",
                    "reason": "too_few_samples_after_dropna",
                }
            )
            continue

        # Base estimator; randomness (if any) is controlled by the split random_state.
        estimator = make_model(model, random_state=spec.split.random_state)

        if cp_method == "cv_plus":
            # CV+ uses only a train/test split; calibration happens via cross-validation on train.
            train_df, test_df = split_train_test(df_workload, split=spec.split)
            if len(train_df) < 2 or len(test_df) < 2:
                experiment_rows.append(
                    {
                        COL_SYSTEM: spec.system,
                        COL_SOURCE: df_workload[COL_SOURCE].iloc[0],
                        COL_WORKLOAD_ID: workload_id,
                        "model": model,
                        "cp_method": cp_method,
                        "target_col": spec.target_col,
                        "alpha": spec.alpha,
                        "n_total_before_dropna": n_before_dropna,
                        "n_total_after_dropna": int(len(df_workload)),
                        "n_train": int(len(train_df)),
                        "n_test": int(len(test_df)),
                        "status": "skipped",
                        "reason": "too_few_samples_after_split",
                    }
                )
                continue
            X_train, y_train = as_numpy_xy(train_df, feature_cols=feature_cols, target_col=spec.target_col)
            X_test, y_test = as_numpy_xy(test_df, feature_cols=feature_cols, target_col=spec.target_col)

        # Ensure a valid number of folds given the available training samples.
        n_splits = min(spec.cv_plus.n_splits, len(train_df))
        if n_splits < 2:
            experiment_rows.append(
                {
                    COL_SYSTEM: spec.system,
                    COL_SOURCE: df_workload[COL_SOURCE].iloc[0],
                    COL_WORKLOAD_ID: workload_id,
                    "model": model,
                    "cp_method": cp_method,
                    "target_col": spec.target_col,
                    "alpha": spec.alpha,
                    "n_total_before_dropna": n_before_dropna,
                    "n_total_after_dropna": int(len(df_workload)),
                    "n_train": int(len(train_df)),
                    "n_test": int(len(test_df)),
                    "status": "skipped",
                    "reason": "cv_n_splits_too_large_for_train",
                }
            )
            continue

        # Use per-run alpha, but keep CV+ random_state configurable separately.
        cv_spec = CvPlusSpec(alpha=spec.alpha, n_splits=n_splits, random_state=spec.cv_plus.random_state)
        y_pred, y_lower, y_upper = predict_intervals_cv_plus(
            estimator=estimator,
            X_train=X_train,
            y_train=y_train,
            X_test=X_test,
            spec=cv_spec,
        )

        # Keep IDs to reattach configuration identifiers to test predictions.
        test_ids = test_df[[COL_CONFIG_ID]].reset_index(drop=True)

        experiment_rows.append(
            {
                COL_SYSTEM: spec.system,
                COL_SOURCE: df_workload[COL_SOURCE].iloc[0],
                COL_WORKLOAD_ID: workload_id,
                "model": model,
                "cp_method": cp_method,
                "target_col": spec.target_col,
                "alpha": spec.alpha,
                "n_total_before_dropna": n_before_dropna,
                "n_total_after_dropna": int(len(df_workload)),
                "n_train": int(len(train_df)),
                "n_test": int(len(test_df)),
                "status": "success",
                "reason": "",
            }
        )

        pred_df = pd.DataFrame(
            {
                COL_SYSTEM: spec.system,
                COL_SOURCE: df_workload[COL_SOURCE].iloc[0],
                COL_WORKLOAD_ID: workload_id,
                # Store config ids as int to keep a stable on-disk dtype across runs.
                COL_CONFIG_ID: test_ids[COL_CONFIG_ID].astype(int),
                "model": model,
                "cp_method": cp_method,
                "target_col": spec.target_col,
                "alpha": spec.alpha,
                "y_true": y_test,
                "y_pred": y_pred,
                "pi_lower": y_lower,
                "pi_upper": y_upper,
            }
        )
        pred_rows.append(pred_df)

    predictions_df = pd.concat(pred_rows, ignore_index=True) if pred_rows else pd.DataFrame()
    experiment_df = pd.DataFrame(experiment_rows)

    # Persist results
    preds_path = out_dir / "predictions_test.csv"
    experiment_path = out_dir / "experiment_per_workload.csv"
    predictions_df.to_csv(preds_path, index=False)
    experiment_df.to_csv(experiment_path, index=False)

    # Summary + environment for reproducibility and later provenance checks.
    summary = {
        "generated_at_utc": now_utc_iso(),
        "spec": asdict(spec),
        "model": model,
        "cp_method": cp_method,
        "feature_columns": feature_cols,
        "paths": {
            "predictions_test": str(preds_path),
            "experiment_per_workload": str(experiment_path),
        },
        "workloads": {
            "total": len(workloads),
            "with_predictions": int(predictions_df[COL_WORKLOAD_ID].nunique()) if not predictions_df.empty else 0,
            "successful": int((experiment_df["status"] == "success").sum()) if not experiment_df.empty else 0,
            "skipped": experiment_df[experiment_df["status"] == "skipped"].to_dict(orient="records")
            if not experiment_df.empty
            else [],
        },
        "env": _env_versions(),
    }
    write_json(out_dir / "run_metadata.json", summary)

    return predictions_df

