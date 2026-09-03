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
from sklearn.base import clone

from ml import (
    ModelName,
    SplitSpec,
    TuningSpec,
    as_numpy_xy,
    build_global_config_split,
    make_model,
    scale_features_maxabs,
    split_train_test,
    split_train_test_by_config,
    tune_model,
)
from uq.conformal import (
    CvPlusSpec,
    SplitLocalizedSpec,
    predict_intervals_cv_plus,
    predict_intervals_split_localized,
)
from utils.io_utils import ensure_dirs, now_utc_iso, write_json
from utils.schema import (
    COL_CONFIG_ID,
    COL_SOURCE,
    COL_SYSTEM,
    COL_WORKLOAD_ID,
    get_context_columns_from_metadata,
    get_feature_columns_from_metadata,
    validate_target_col,
)


CpMethod = Literal["cv_plus", "split_localized"]


@dataclass(frozen=True)
class RunSpec:
    """Configuration bundle for one pipeline run.

    Attributes:
        system: System identifier used for schema validation and labeling outputs.
        target_col: Target column name (e.g., performance metric) to predict.
        alpha: Miscoverage level for prediction intervals (target coverage: 1 - alpha).
        model_random_state: Seed for stochastic performance models.
        split: Train/test split specification (ratios + random seeds).
        cv_plus: Settings specific to CV+ prediction intervals.
        split_localized: Settings specific to split localized prediction intervals.
    """

    system: str
    target_col: str
    alpha: float = 0.1
    model_random_state: int = 44
    split: SplitSpec = SplitSpec()
    cv_plus: CvPlusSpec = CvPlusSpec()
    split_localized: SplitLocalizedSpec = SplitLocalizedSpec()
    tuning: TuningSpec = TuningSpec()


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


def _workload_context_row(
    *,
    df_workload: pd.DataFrame,
    context_cols: list[str],
) -> dict[str, Any]:
    """Extract optional per-workload context columns from the first available row."""

    context: dict[str, Any] = {}
    if df_workload.empty:
        return context
    first = df_workload.iloc[0]
    for col in context_cols:
        if col in df_workload.columns:
            context[col] = first[col]
    return context


def run_pipeline(
    *,
    df: pd.DataFrame,
    meta: dict[str, Any],
    model: ModelName,
    cp_methods: tuple[CpMethod, ...],
    spec: RunSpec,
    model_out_dir: Path,
) -> dict[CpMethod, pd.DataFrame]:
    """Train once per workload and evaluate multiple CP methods sequentially.

    For each workload in the input dataframe, the pipeline:
    - validates that target/features/config ids are complete for every sample
    - performs a deterministic split (based on `spec.split`)
    - trains the chosen regression model
    - computes prediction intervals sequentially for all selected CP methods
    - appends test-only predictions/intervals for later metric computation

    The function persists only raw experiment artefacts below `model_out_dir`. Metric
    computation, aggregation, and plotting are handled by later workflow steps.

    Args:
        df: Processed dataset containing at least workload id, config id, features
            and the target column specified in `spec.target_col`.
        meta: Importer metadata dictionary. Must contain `columns.feature_columns`.
        model: Base regression model identifier used by `make_model`.
        cp_methods: Conformal Prediction methods evaluated on the shared tuned model.
        spec: Run specification (system/target/alpha + split + method settings).
        model_out_dir: Parent output directory; each CP method gets a child directory.

    Returns:
        Mapping from CP method to its sample-level predictions dataframe.

        Granularity:
        - Each predictions dataframe has **one row per test sample**.

        Notes:
        - All dataframes include the run identifiers (`system`, `source`, `model`,
          `cp_method`, `target_col`, `alpha`) as well as `workload_id`.
        - `predictions_df` additionally includes `config_id` so analyses can align
          the same configuration across different workloads.
        - Workload-level experiment context is written separately to
          `experiment_per_workload.csv` to keep sample-level artefacts normalized.

    Raises:
        ValueError: If required metadata (feature columns) is missing, or if
            `cp_method` is unknown, or if one workload contains incomplete
            measurements / cannot support the required split configuration.
    """
    validate_target_col(system=spec.system, target_col=spec.target_col)

    feature_cols = get_feature_columns_from_metadata(meta)
    if feature_cols is None:
        raise ValueError("Metadata missing columns.feature_columns; importers should populate this.")
    context_cols = [c for c in get_context_columns_from_metadata(meta) if c in df.columns]
    required_non_missing_cols = [spec.target_col] + feature_cols + [COL_CONFIG_ID]

    if not cp_methods:
        raise ValueError("At least one CP method is required.")
    if len(set(cp_methods)) != len(cp_methods):
        raise ValueError(f"Duplicate CP methods are not allowed: {cp_methods!r}")
    unknown_cp_methods = [method for method in cp_methods if method not in ("cv_plus", "split_localized")]
    if unknown_cp_methods:
        raise ValueError(f"Unknown CP methods: {unknown_cp_methods!r}")

    method_out_dirs = {method: model_out_dir / method for method in cp_methods}
    for method_out_dir in method_out_dirs.values():
        ensure_dirs(method_out_dir, create_figures_dir=True)

    # Each workload gets its own model fit + prediction interval computation.
    workloads = sorted(df[COL_WORKLOAD_ID].unique())
    global_train_config_ids: set[int] | None = None
    global_test_config_ids: set[int] | None = None

    if df[required_non_missing_cols].isna().any(axis=1).any():
        raise ValueError(
            "Processed dataset contains missing target, feature, or config_id values. "
            "This must be cleaned during data import before the pipeline is run."
        )

    if spec.split.mode == "config_id_global":
        global_train_config_ids, global_test_config_ids = build_global_config_split(
            df.copy(),
            config_col=COL_CONFIG_ID,
            split=spec.split,
        )

    pred_rows: dict[CpMethod, list[pd.DataFrame]] = {method: [] for method in cp_methods}
    experiment_rows: dict[CpMethod, list[dict[str, Any]]] = {method: [] for method in cp_methods}

    for workload_id in workloads:
        # Workload-scoped slice; copied to avoid chained assignment pitfalls downstream.
        df_workload = df[df[COL_WORKLOAD_ID] == workload_id].copy()
        n_rows = int(len(df_workload))
        workload_context = _workload_context_row(df_workload=df_workload, context_cols=context_cols)

        if df_workload[required_non_missing_cols].isna().any(axis=1).any():
            raise ValueError(
                "Import contract violated for "
                f"{spec.system}/{spec.target_col}/{workload_id}: "
                "the processed dataset still contains missing target, feature, or config_id values."
            )

        # Guard: importers must already have removed undersized workloads.
        if n_rows < 25:
            raise ValueError(
                "Import contract violated for "
                f"{spec.system}/{spec.target_col}/{workload_id}: "
                f"expected at least 25 cleaned samples after import, got {n_rows}."
            )

        # Split, model fitting, and tuning are shared by all CP methods.
        estimator = make_model(model, random_state=spec.model_random_state)
        tuning_result: dict[str, Any] = {
            "applied": False,
            "cv_folds": None,
            "n_iter": None,
            "best_score": None,
            "best_params": None,
        }

        if spec.split.mode == "config_id_global":
            if global_train_config_ids is None or global_test_config_ids is None:
                raise ValueError("Global config split requested, but no config-id partition was prepared.")
            train_df, test_df = split_train_test_by_config(
                df_workload,
                config_col=COL_CONFIG_ID,
                train_config_ids=global_train_config_ids,
                test_config_ids=global_test_config_ids,
            )
        else:
            train_df, test_df = split_train_test(df_workload, split=spec.split)
        if len(train_df) < 2 or len(test_df) < 2:
            raise ValueError(
                "Incomplete workload split detected for "
                f"{spec.system}/{spec.target_col}/{workload_id}: "
                f"train={len(train_df)}, test={len(test_df)} after applying split mode {spec.split.mode!r}."
            )
        X_train, y_train = as_numpy_xy(train_df, feature_cols=feature_cols, target_col=spec.target_col)
        X_test, y_test = as_numpy_xy(test_df, feature_cols=feature_cols, target_col=spec.target_col)
        X_train, X_test = scale_features_maxabs(X_train, X_test)
        tuned = tune_model(
            estimator,
            model=model,
            X_train=X_train,
            y_train=y_train,
            spec=spec.tuning,
        )
        tuned_estimator = tuned.estimator
        tuning_result = {
            "applied": tuned.applied,
            "cv_folds": tuned.cv_folds,
            "n_iter": tuned.n_iter,
            "best_score": tuned.best_score,
            "best_params": tuned.best_params,
        }

        # Keep IDs to reattach configuration identifiers to test predictions.
        test_ids = test_df[[COL_CONFIG_ID]].reset_index(drop=True)

        for cp_method in cp_methods:
            cp_estimator = clone(tuned_estimator)
            if cp_method == "cv_plus":
                required_folds = spec.cv_plus.n_splits
                if len(train_df) < required_folds:
                    raise ValueError(
                        "Insufficient train samples for CV+ detected in "
                        f"{spec.system}/{spec.target_col}/{workload_id}: "
                        f"requires at least {required_folds} for {required_folds}-fold CV, "
                        f"got {len(train_df)}."
                    )

                cv_spec = CvPlusSpec(
                    alpha=spec.alpha,
                    n_splits=required_folds,
                    random_state=spec.cv_plus.random_state,
                )
                y_pred, y_lower, y_upper = predict_intervals_cv_plus(
                    estimator=cp_estimator,
                    X_train=X_train,
                    y_train=y_train,
                    X_test=X_test,
                    spec=cv_spec,
                )
            else:
                y_pred, y_lower, y_upper = predict_intervals_split_localized(
                    estimator=cp_estimator,
                    X_train=X_train,
                    y_train=y_train,
                    X_test=X_test,
                    spec=spec.split_localized,
                )

            experiment_rows[cp_method].append(
                {
                    COL_SYSTEM: spec.system,
                    COL_SOURCE: df_workload[COL_SOURCE].iloc[0],
                    COL_WORKLOAD_ID: workload_id,
                    "model": model,
                    "cp_method": cp_method,
                    "target_col": spec.target_col,
                    "alpha": spec.alpha,
                    "n_total_before_dropna": n_rows,
                    "n_total_after_dropna": n_rows,
                    "n_train": int(len(train_df)),
                    "n_test": int(len(test_df)),
                    "status": "success",
                    "reason": "",
                    "tuning_applied": tuning_result["applied"],
                    "tuning_cv_folds": tuning_result["cv_folds"],
                    "tuning_n_iter": tuning_result["n_iter"],
                    "tuning_best_score": tuning_result["best_score"],
                    "tuning_best_params_json": json.dumps(tuning_result["best_params"], sort_keys=True)
                    if tuning_result["best_params"] is not None
                    else None,
                    **workload_context,
                }
            )

            pred_df = pd.DataFrame(
                {
                    COL_SYSTEM: spec.system,
                    COL_SOURCE: df_workload[COL_SOURCE].iloc[0],
                    COL_WORKLOAD_ID: workload_id,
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
            for col in context_cols:
                if col in test_df.columns:
                    pred_df[col] = test_df[col].reset_index(drop=True)
            pred_rows[cp_method].append(pred_df)

    predictions_by_method: dict[CpMethod, pd.DataFrame] = {}
    for cp_method in cp_methods:
        predictions_df = (
            pd.concat(pred_rows[cp_method], ignore_index=True) if pred_rows[cp_method] else pd.DataFrame()
        )
        experiment_df = pd.DataFrame(experiment_rows[cp_method])
        method_out_dir = method_out_dirs[cp_method]
        preds_path = method_out_dir / "predictions_test.csv"
        experiment_path = method_out_dir / "experiment_per_workload.csv"
        predictions_df.to_csv(preds_path, index=False)
        experiment_df.to_csv(experiment_path, index=False)

        summary = {
            "generated_at_utc": now_utc_iso(),
            "spec": asdict(spec),
            "model": model,
            "cp_method": cp_method,
            "shared_training": {
                "cp_methods": list(cp_methods),
                "split_seed": spec.split.random_state,
                "tuning_seed": spec.tuning.random_state,
                "model_seed": spec.model_random_state,
            },
            "feature_columns": feature_cols,
            "context_columns": context_cols,
            "split_assignment": {
                "mode": spec.split.mode,
                "n_train_config_ids": len(global_train_config_ids) if global_train_config_ids is not None else None,
                "n_test_config_ids": len(global_test_config_ids) if global_test_config_ids is not None else None,
                "train_config_ids": sorted(global_train_config_ids) if global_train_config_ids is not None else None,
                "test_config_ids": sorted(global_test_config_ids) if global_test_config_ids is not None else None,
            },
            "paths": {
                "predictions_test": str(preds_path),
                "experiment_per_workload": str(experiment_path),
            },
            "workloads": {
                "total": len(workloads),
                "with_predictions": int(predictions_df[COL_WORKLOAD_ID].nunique())
                if not predictions_df.empty
                else 0,
                "successful": int((experiment_df["status"] == "success").sum())
                if not experiment_df.empty
                else 0,
                "skipped": experiment_df[experiment_df["status"] == "skipped"].to_dict(orient="records")
                if not experiment_df.empty
                else [],
            },
            "env": _env_versions(),
        }
        write_json(method_out_dir / "run_metadata.json", summary)
        predictions_by_method[cp_method] = predictions_df

    return predictions_by_method

