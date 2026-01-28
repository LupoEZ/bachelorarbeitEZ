from __future__ import annotations

import json
import platform
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Sequence

import matplotlib

matplotlib.use("Agg")  # safe default for non-interactive runs

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from bachelorarbeit_ez.evaluation import regression_metrics
from bachelorarbeit_ez.io_utils import now_utc_iso, write_json
from bachelorarbeit_ez.ml import ModelName, SplitSpec, as_numpy_xy, make_model, split_train_calib_test, split_train_test
from bachelorarbeit_ez.schema import (
    COL_CONFIG_ID,
    COL_SOURCE,
    COL_SYSTEM,
    COL_WORKLOAD_ID,
    validate_target_col,
)
from bachelorarbeit_ez.uq.conformal import CvPlusSpec, LocalizedKnnSpec, predict_intervals_cv_plus, predict_intervals_localized_knn_split


CpMethod = Literal["cv_plus", "localized_knn"]


@dataclass(frozen=True)
class Rq1RunSpec:
    system: str
    target_col: str
    alpha: float = 0.1
    split: SplitSpec = SplitSpec()
    cv_plus: CvPlusSpec = CvPlusSpec()
    localized: LocalizedKnnSpec = LocalizedKnnSpec()


def _env_versions() -> dict[str, Any]:
    import numpy
    import pandas
    import sklearn
    import mapie

    return {
        "python": sys.version,
        "platform": platform.platform(),
        "numpy": numpy.__version__,
        "pandas": pandas.__version__,
        "sklearn": sklearn.__version__,
        "mapie": mapie.__version__,
    }


def load_processed(*, processed_csv: Path, metadata_json: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    df = pd.read_csv(processed_csv)
    meta = json.loads(metadata_json.read_text(encoding="utf-8"))
    return df, meta


def _feature_columns_from_metadata(meta: dict[str, Any]) -> list[str] | None:
    cols = meta.get("columns", {})
    feats = cols.get("feature_columns")
    if isinstance(feats, list) and all(isinstance(x, str) for x in feats):
        return feats
    return None


def _ensure_dirs(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "figures").mkdir(parents=True, exist_ok=True)


def run_rq1(
    *,
    df: pd.DataFrame,
    meta: dict[str, Any],
    model: ModelName,
    cp_method: CpMethod,
    spec: Rq1RunSpec,
    out_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run RQ1 pipeline for a single (system, model, cp_method, target_col).

    Returns:
    - metrics_per_workload dataframe
    - predictions dataframe (test-only, all workloads concatenated)
    """
    validate_target_col(system=spec.system, target_col=spec.target_col)

    feature_cols = _feature_columns_from_metadata(meta)
    if feature_cols is None:
        raise ValueError("Metadata missing columns.feature_columns; importers should populate this.")

    _ensure_dirs(out_dir)

    workloads = sorted(df[COL_WORKLOAD_ID].unique())

    metrics_rows: list[dict[str, Any]] = []
    pred_rows: list[pd.DataFrame] = []

    for workload_id in workloads:
        df_w = df[df[COL_WORKLOAD_ID] == workload_id].copy()
        n_before_dropna = int(len(df_w))

        # basic cleaning
        df_w = df_w.dropna(subset=[spec.target_col] + feature_cols + [COL_CONFIG_ID])
        n_after_dropna = int(len(df_w))

        # Guard: skip workloads with too few usable samples
        if n_after_dropna < 20:
            metrics_rows.append(
                {
                    "system": spec.system,
                    "source": df_w[COL_SOURCE].iloc[0] if n_after_dropna else None,
                    "workload_id": workload_id,
                    "model": model,
                    "cp_method": cp_method,
                    "target_col": spec.target_col,
                    "alpha": spec.alpha,
                    "n_total": n_after_dropna,
                    "n_total_before_dropna": n_before_dropna,
                    "n_test": 0,
                    "coverage": np.nan,
                    "mean_interval_width": np.nan,
                    "median_interval_width": np.nan,
                    "mae": np.nan,
                    "mape": np.nan,
                    "skipped": True,
                    "skip_reason": "too_few_samples_after_dropna",
                }
            )
            continue

        estimator = make_model(model, random_state=spec.split.random_state)

        if cp_method == "cv_plus":
            train_df, test_df = split_train_test(df_w, split=spec.split)
            if len(train_df) < 2 or len(test_df) < 2:
                metrics_rows.append(
                    {
                        "system": spec.system,
                        "source": df_w[COL_SOURCE].iloc[0],
                        "workload_id": workload_id,
                        "model": model,
                        "cp_method": cp_method,
                        "target_col": spec.target_col,
                        "alpha": spec.alpha,
                        "n_total": int(len(df_w)),
                        "n_total_before_dropna": n_before_dropna,
                        "n_test": int(len(test_df)),
                        "coverage": np.nan,
                        "mean_interval_width": np.nan,
                        "median_interval_width": np.nan,
                        "mae": np.nan,
                        "mape": np.nan,
                        "skipped": True,
                        "skip_reason": "too_few_samples_after_split",
                    }
                )
                continue
            X_train, y_train = as_numpy_xy(train_df, feature_cols=feature_cols, target_col=spec.target_col)
            X_test, y_test = as_numpy_xy(test_df, feature_cols=feature_cols, target_col=spec.target_col)

            n_splits = int(min(spec.cv_plus.n_splits, len(train_df)))
            if n_splits < 2:
                metrics_rows.append(
                    {
                        "system": spec.system,
                        "source": df_w[COL_SOURCE].iloc[0],
                        "workload_id": workload_id,
                        "model": model,
                        "cp_method": cp_method,
                        "target_col": spec.target_col,
                        "alpha": spec.alpha,
                        "n_total": int(len(df_w)),
                        "n_total_before_dropna": n_before_dropna,
                        "n_test": int(len(test_df)),
                        "coverage": np.nan,
                        "mean_interval_width": np.nan,
                        "median_interval_width": np.nan,
                        "mae": np.nan,
                        "mape": np.nan,
                        "skipped": True,
                        "skip_reason": "cv_n_splits_too_large_for_train",
                    }
                )
                continue

            cv_spec = CvPlusSpec(alpha=spec.alpha, n_splits=n_splits, random_state=spec.cv_plus.random_state)
            y_pred, y_lower, y_upper = predict_intervals_cv_plus(
                estimator=estimator,
                X_train=X_train,
                y_train=y_train,
                X_test=X_test,
                spec=cv_spec,
            )

            test_ids = test_df[[COL_CONFIG_ID]].reset_index(drop=True)

        elif cp_method == "localized_knn":
            train_df, calib_df, test_df = split_train_calib_test(df_w, split=spec.split)
            if len(calib_df) < 2 or len(train_df) < 2 or len(test_df) < 2:
                metrics_rows.append(
                    {
                        "system": spec.system,
                        "source": df_w[COL_SOURCE].iloc[0],
                        "workload_id": workload_id,
                        "model": model,
                        "cp_method": cp_method,
                        "target_col": spec.target_col,
                        "alpha": spec.alpha,
                        "n_total": int(len(df_w)),
                        "n_total_before_dropna": n_before_dropna,
                        "n_test": int(len(test_df)),
                        "coverage": np.nan,
                        "mean_interval_width": np.nan,
                        "median_interval_width": np.nan,
                        "mae": np.nan,
                        "mape": np.nan,
                        "skipped": True,
                        "skip_reason": "too_few_samples_for_localized_split",
                    }
                )
                continue
            X_train, y_train = as_numpy_xy(train_df, feature_cols=feature_cols, target_col=spec.target_col)
            X_calib, y_calib = as_numpy_xy(calib_df, feature_cols=feature_cols, target_col=spec.target_col)
            X_test, y_test = as_numpy_xy(test_df, feature_cols=feature_cols, target_col=spec.target_col)

            loc_spec = LocalizedKnnSpec(alpha=spec.alpha, n_neighbors=spec.localized.n_neighbors)
            y_pred, y_lower, y_upper = predict_intervals_localized_knn_split(
                estimator=estimator,
                X_train=X_train,
                y_train=y_train,
                X_calib=X_calib,
                y_calib=y_calib,
                X_test=X_test,
                spec=loc_spec,
            )

            test_ids = test_df[[COL_CONFIG_ID]].reset_index(drop=True)

        else:
            raise ValueError(f"Unknown cp_method: {cp_method}")

        m = regression_metrics(y_true=y_test, y_pred=y_pred, y_lower=y_lower, y_upper=y_upper)

        metrics_rows.append(
            {
                "system": spec.system,
                "source": df_w[COL_SOURCE].iloc[0],
                "workload_id": workload_id,
                "model": model,
                "cp_method": cp_method,
                "target_col": spec.target_col,
                "alpha": spec.alpha,
                "n_total": int(len(df_w)),
                "n_total_before_dropna": n_before_dropna,
                "n_test": int(len(y_test)),
                "coverage": m.coverage,
                "mean_interval_width": m.mean_interval_width,
                "median_interval_width": m.median_interval_width,
                "mae": m.mae,
                "mape": m.mape,
                "skipped": False,
                "skip_reason": None,
            }
        )

        pred_df = pd.DataFrame(
            {
                COL_SYSTEM: spec.system,
                COL_SOURCE: df_w[COL_SOURCE].iloc[0],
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
                "interval_width": (y_upper - y_lower),
            }
        )
        pred_rows.append(pred_df)

    metrics_df = pd.DataFrame(metrics_rows)
    predictions_df = pd.concat(pred_rows, ignore_index=True) if pred_rows else pd.DataFrame()

    # Persist results
    metrics_path = out_dir / "metrics_per_workload.csv"
    preds_path = out_dir / "predictions_test.csv"
    metrics_df.to_csv(metrics_path, index=False)
    predictions_df.to_csv(preds_path, index=False)

    # Summary + environment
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

    # Basic figure: interval width distribution per workload (only if we have predictions)
    if not predictions_df.empty:
        fig_path = out_dir / "figures" / "interval_width_boxplot.png"
        plt.figure(figsize=(10, 4))
        sns.boxplot(data=predictions_df, x=COL_WORKLOAD_ID, y="interval_width")
        plt.xticks(rotation=30, ha="right")
        plt.title(f"{spec.system} – {model} – {cp_method} – {spec.target_col} (alpha={spec.alpha})")
        plt.tight_layout()
        plt.savefig(fig_path, dpi=200)
        plt.close()

    return metrics_df, predictions_df

