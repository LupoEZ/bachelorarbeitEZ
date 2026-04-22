"""Pipeline: train models and quantify uncertainty per workload.

This module implements the core pipeline for workload-separated modeling and
uncertainty quantification: for each workload of a configurable software system it
trains a regression model and computes prediction intervals via Conformal Prediction.

Inputs:
- A processed dataset CSV (canonical schema with workload + configuration ids)
- A matching metadata JSON that includes `columns.feature_columns`

Outputs (written to a run directory, typically under `BachelorarbeitEZ/results/`):
- `metrics_per_workload.csv`: per-workload performance + uncertainty metrics
- `predictions_test.csv`: per-test-sample predictions and prediction intervals
- `run_metadata.json`: run spec, resolved feature columns, environment versions

The in-memory return values mirror the CSV artefacts:
- `metrics_df` corresponds to `metrics_per_workload.csv` (one row per workload)
- `predictions_df` corresponds to `predictions_test.csv` (one row per test sample)

This module is designed to be imported and called from notebooks or driver scripts
(it is not a CLI entry point). For the German implementation overview, see:
`BachelorarbeitEZ/docs/implementierung/entrypoints-and-flow.md`.
"""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal
import numpy as np
import pandas as pd

from evaluation import regression_metrics
from utils.io_utils import ensure_dirs, now_utc_iso, write_json
from ml import ModelName, SplitSpec, as_numpy_xy, make_model, split_train_calib_test, split_train_test
from utils.schema import (
    COL_CONFIG_ID,
    COL_SOURCE,
    COL_SYSTEM,
    COL_WORKLOAD_ID,
    get_feature_columns_from_metadata,
    validate_target_col,
)
from uq.conformal import CvPlusSpec, predict_intervals_cv_plus
from uq.lcp import GuanLcpSpec, predict_intervals_guan_lcp_split


CpMethod = Literal["cv_plus", "lcp"]


@dataclass(frozen=True)
class RunSpec:
    """Configuration bundle for one pipeline run.

    Attributes:
        system: System identifier used for schema validation and labeling outputs.
        target_col: Target column name (e.g., performance metric) to predict.
        alpha: Miscoverage level for prediction intervals (target coverage: 1 - alpha).
        split: Train/calibration/test split specification (ratios + random seeds).
        cv_plus: Settings specific to CV+ prediction intervals.
        lcp: Settings specific to Guan's LCP (distance-localized split conformal).
    """

    system: str
    target_col: str
    alpha: float = 0.1
    split: SplitSpec = SplitSpec()
    cv_plus: CvPlusSpec = CvPlusSpec()
    lcp: GuanLcpSpec = GuanLcpSpec()


@dataclass(frozen=True)
class WorkloadMetricsRow:
    """One row in `metrics_per_workload.csv` for a single workload."""

    system: str
    source: str | None
    workload_id: Any
    model: ModelName
    cp_method: CpMethod
    target_col: str
    alpha: float
    n_total: int
    n_total_before_dropna: int
    n_test: int
    coverage: float
    mean_interval_width: float
    median_interval_width: float
    mae: float
    mape: float
    n_non_finite_intervals: int
    frac_non_finite_intervals: float
    skipped: bool
    skip_reason: str | None

    @classmethod
    def make_skipped(
        cls,
        *,
        system: str,
        source: str | None,
        workload_id: Any,
        model: ModelName,
        cp_method: CpMethod,
        target_col: str,
        alpha: float,
        n_total: int,
        n_total_before_dropna: int,
        n_test: int,
        skip_reason: str,
    ) -> "WorkloadMetricsRow":
        """Create a skipped-workload row with NaNs for numeric metrics."""

        return cls(
            system=system,
            source=source,
            workload_id=workload_id,
            model=model,
            cp_method=cp_method,
            target_col=target_col,
            alpha=alpha,
            n_total=n_total,
            n_total_before_dropna=n_total_before_dropna,
            n_test=n_test,
            coverage=float(np.nan),
            mean_interval_width=float(np.nan),
            median_interval_width=float(np.nan),
            mae=float(np.nan),
            mape=float(np.nan),
            n_non_finite_intervals=0,
            frac_non_finite_intervals=float(np.nan),
            skipped=True,
            skip_reason=skip_reason,
        )

    @classmethod
    def success(
        cls,
        *,
        system: str,
        source: str,
        workload_id: Any,
        model: ModelName,
        cp_method: CpMethod,
        target_col: str,
        alpha: float,
        n_total: int,
        n_total_before_dropna: int,
        n_test: int,
        coverage: float,
        mean_interval_width: float,
        median_interval_width: float,
        mae: float,
        mape: float,
        n_non_finite_intervals: int,
        frac_non_finite_intervals: float,
    ) -> "WorkloadMetricsRow":
        """Create a successful workload row."""

        return cls(
            system=system,
            source=source,
            workload_id=workload_id,
            model=model,
            cp_method=cp_method,
            target_col=target_col,
            alpha=alpha,
            n_total=n_total,
            n_total_before_dropna=n_total_before_dropna,
            n_test=n_test,
            coverage=float(coverage),
            mean_interval_width=float(mean_interval_width),
            median_interval_width=float(median_interval_width),
            mae=float(mae),
            mape=float(mape),
            n_non_finite_intervals=int(n_non_finite_intervals),
            frac_non_finite_intervals=float(frac_non_finite_intervals),
            skipped=False,
            skip_reason=None,
        )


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
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the pipeline for a single (system, model, cp_method, target_col).

    For each workload in the input dataframe, the pipeline:
    - filters to that workload and drops rows with missing target/features/ids
    - performs a deterministic split (based on `spec.split`)
    - trains the chosen regression model
    - computes prediction intervals using the selected CP method
    - computes metrics (coverage, interval width, MAE, MAPE, ...)
    - appends test-only predictions/intervals for later analysis

    The function persists CSV/JSON artefacts into `out_dir`. Plot generation and
    deeper analyses are handled by `analysis.py`.

    Args:
        df: Processed dataset containing at least workload id, config id, features
            and the target column specified in `spec.target_col`.
        meta: Importer metadata dictionary. Must contain `columns.feature_columns`.
        model: Base regression model identifier used by `make_model`.
        cp_method: Conformal Prediction method ("cv_plus" or "lcp").
        spec: Run specification (system/target/alpha + split + method settings).
        out_dir: Output directory for this run; will be created if missing.

    Returns:
        A tuple `(metrics_df, predictions_df)` for this *single run configuration*.

        Granularity:
        - `metrics_df` has **one row per workload** (including skipped workloads).
        - `predictions_df` has **one row per test sample** (only for non-skipped
          workloads).

        Notes:
        - Both dataframes include the run identifiers (`system`, `source`, `model`,
          `cp_method`, `target_col`, `alpha`) as well as `workload_id`.
        - `predictions_df` additionally includes `config_id` so analyses can align
          the same configuration across different workloads.
        - `predictions_df` may be empty if every workload is skipped.

    Raises:
        ValueError: If required metadata (feature columns) is missing, or if
            `cp_method` is unknown.
    """
    validate_target_col(system=spec.system, target_col=spec.target_col)

    feature_cols = get_feature_columns_from_metadata(meta)
    if feature_cols is None:
        raise ValueError("Metadata missing columns.feature_columns; importers should populate this.")

    ensure_dirs(out_dir, create_figures_dir=True)

    # Each workload gets its own model fit + CP calibration and a separate metrics row.
    workloads = sorted(df[COL_WORKLOAD_ID].unique())

    metrics_rows: list[WorkloadMetricsRow] = []
    pred_rows: list[pd.DataFrame] = []

    for workload_id in workloads:
        # Workload-scoped slice; copied to avoid chained assignment pitfalls downstream.
        df_workload = df[df[COL_WORKLOAD_ID] == workload_id].copy()
        n_before_dropna = int(len(df_workload))

        # Basic cleaning: enforce that target/features/config id exist for every sample.
        df_workload = df_workload.dropna(subset=[spec.target_col] + feature_cols + [COL_CONFIG_ID]) # type: ignore
        n_after_dropna = int(len(df_workload))

        # Guard: skip workloads with too few usable samples
        if n_after_dropna < 20:
            metrics_rows.append(
                WorkloadMetricsRow.make_skipped(
                    system=spec.system,
                    source=df_workload[COL_SOURCE].iloc[0] if n_after_dropna else None,
                    workload_id=workload_id,
                    model=model,
                    cp_method=cp_method,
                    target_col=spec.target_col,
                    alpha=spec.alpha,
                    n_total=n_after_dropna,
                    n_total_before_dropna=n_before_dropna,
                    n_test=0,
                    skip_reason="too_few_samples_after_dropna",
                )
            )
            continue

        # Base estimator; randomness (if any) is controlled by the split random_state.
        estimator = make_model(model, random_state=spec.split.random_state)

        if cp_method == "cv_plus":
            # CV+ uses only a train/test split; calibration happens via cross-validation on train.
            train_df, test_df = split_train_test(df_workload, split=spec.split)
            if len(train_df) < 2 or len(test_df) < 2:
                metrics_rows.append(
                    WorkloadMetricsRow.make_skipped(
                        system=spec.system,
                        source=df_workload[COL_SOURCE].iloc[0],
                        workload_id=workload_id,
                        model=model,
                        cp_method=cp_method,
                        target_col=spec.target_col,
                        alpha=spec.alpha,
                        n_total=int(len(df_workload)),
                        n_total_before_dropna=n_before_dropna,
                        n_test=int(len(test_df)),
                        skip_reason="too_few_samples_after_split",
                    )
                )
                continue
            X_train, y_train = as_numpy_xy(train_df, feature_cols=feature_cols, target_col=spec.target_col)
            X_test, y_test = as_numpy_xy(test_df, feature_cols=feature_cols, target_col=spec.target_col)

            # Ensure a valid number of folds given the available training samples.
            n_splits = int(min(spec.cv_plus.n_splits, len(train_df)))
            if n_splits < 2:
                metrics_rows.append(
                    WorkloadMetricsRow.make_skipped(
                        system=spec.system,
                        source=df_workload[COL_SOURCE].iloc[0],
                        workload_id=workload_id,
                        model=model,
                        cp_method=cp_method,
                        target_col=spec.target_col,
                        alpha=spec.alpha,
                        n_total=int(len(df_workload)),
                        n_total_before_dropna=n_before_dropna,
                        n_test=int(len(test_df)),
                        skip_reason="cv_n_splits_too_large_for_train",
                    )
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

        elif cp_method == "lcp":
            # LCP uses an explicit calibration set: train/calib/test.
            train_df, calib_df, test_df = split_train_calib_test(df_workload, split=spec.split)
            if len(train_df) < 2 or len(calib_df) < 2 or len(test_df) < 2:
                metrics_rows.append(
                    WorkloadMetricsRow.make_skipped(
                        system=spec.system,
                        source=df_workload[COL_SOURCE].iloc[0],
                        workload_id=workload_id,
                        model=model,
                        cp_method=cp_method,
                        target_col=spec.target_col,
                        alpha=spec.alpha,
                        n_total=int(len(df_workload)),
                        n_total_before_dropna=n_before_dropna,
                        n_test=int(len(test_df)),
                        skip_reason="too_few_samples_after_split",
                    )
                )
                continue

            X_train, y_train = as_numpy_xy(train_df, feature_cols=feature_cols, target_col=spec.target_col)
            X_calib, y_calib = as_numpy_xy(calib_df, feature_cols=feature_cols, target_col=spec.target_col)
            X_test, y_test = as_numpy_xy(test_df, feature_cols=feature_cols, target_col=spec.target_col)

            # Keep per-run alpha; allow h to be configured separately in the spec.
            lcp_spec = GuanLcpSpec(alpha=spec.alpha, h=spec.lcp.h)
            y_pred, y_lower, y_upper = predict_intervals_guan_lcp_split(
                estimator=estimator,
                X_train=X_train,
                y_train=y_train,
                X_calib=X_calib,
                y_calib=y_calib,
                X_test=X_test,
                spec=lcp_spec,
            )

            test_ids = test_df[[COL_CONFIG_ID]].reset_index(drop=True)

        else:
            raise ValueError(f"Unknown cp_method: {cp_method}")

        interval_width_raw = np.asarray(y_upper, dtype=float) - np.asarray(y_lower, dtype=float)
        non_finite_mask = ~np.isfinite(interval_width_raw)
        n_non_finite = int(np.sum(non_finite_mask))
        frac_non_finite = float(n_non_finite / len(interval_width_raw)) if len(interval_width_raw) else float(np.nan)

        # Compute metrics on the held-out test set for this workload.
        m = regression_metrics(y_true=y_test, y_pred=y_pred, y_lower=y_lower, y_upper=y_upper)

        metrics_rows.append(
            WorkloadMetricsRow.success(
                system=spec.system,
                source=df_workload[COL_SOURCE].iloc[0],
                workload_id=workload_id,
                model=model,
                cp_method=cp_method,
                target_col=spec.target_col,
                alpha=spec.alpha,
                n_total=int(len(df_workload)),
                n_total_before_dropna=n_before_dropna,
                n_test=int(len(y_test)),
                coverage=m.coverage,
                mean_interval_width=m.mean_interval_width,
                median_interval_width=m.median_interval_width,
                mae=m.mae,
                mape=m.mape,
                n_non_finite_intervals=n_non_finite,
                frac_non_finite_intervals=frac_non_finite,
            )
        )

        interval_width_clean = interval_width_raw.copy()
        interval_width_clean[non_finite_mask] = np.nan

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
                # Keep bounds as-is (may include +/-inf), but sanitize width for downstream
                # analysis pipelines that assume finite numeric values.
                "interval_width": interval_width_clean,
            }
        )
        pred_rows.append(pred_df)

    metrics_df = pd.DataFrame([asdict(r) for r in metrics_rows])
    predictions_df = pd.concat(pred_rows, ignore_index=True) if pred_rows else pd.DataFrame()

    # Persist results
    metrics_path = out_dir / "metrics_per_workload.csv"
    preds_path = out_dir / "predictions_test.csv"
    metrics_df.to_csv(metrics_path, index=False)
    predictions_df.to_csv(preds_path, index=False)

    # Summary + environment for reproducibility and later provenance checks.
    summary = {
        "generated_at_utc": now_utc_iso(),
        "spec": asdict(spec),
        "model": model,
        "cp_method": cp_method,
        "feature_columns": feature_cols,
        "paths": {
            "metrics_per_workload": str(metrics_path),
            "predictions_test": str(preds_path),
        },
        "env": _env_versions(),
    }
    write_json(out_dir / "run_metadata.json", summary)

    return metrics_df, predictions_df

