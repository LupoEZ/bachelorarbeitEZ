"""Metric computation and aggregation for experiment outputs.

This module implements step 5 of the thesis workflow. It reads raw experiment
artefacts produced by `pipeline.run_pipeline(...)`, computes sample-level metrics,
and persists workload-level as well as cross-run aggregations.

Inputs:
- `<run_dir>/predictions_test.csv` with raw experiment outputs
- `<run_dir>/experiment_per_workload.csv` with workload-level experiment context
- Optional run manifests listing multiple `run_dir` locations

Outputs:
- `<run_dir>/metrics_per_sample.csv`
- `<run_dir>/metrics_per_workload.csv`
- `<run_dir>/metrics/metrics_summary.json`
- a combined `metrics_all.csv` across multiple runs

This module intentionally keeps all metric logic centralized so that later
analysis steps can focus on interpretation, statistical procedures, and plots.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_percentage_error

from evaluation import mae as mae_score, mape as mape_score
from utils.io_utils import now_utc_iso, write_json


@dataclass(frozen=True)
class MetricsSpec:
    """Configuration for step-5 metric computation."""

    workload_col: str = "workload_id"
    eps: float = float(np.finfo(float).eps)


def load_predictions(path: Path) -> pd.DataFrame:
    """Load raw step-4 predictions from disk."""

    return pd.read_csv(path)


def load_experiment_per_workload(path: Path) -> pd.DataFrame:
    """Load workload-level experiment context from disk."""

    return pd.read_csv(path)


def _expand_analysis_workload_ladders(df: pd.DataFrame) -> pd.DataFrame:
    """Return a dataframe with analysis-specific workload ladder assignments.

    For most systems, the original `workload_ladder` is reused unchanged as
    `analysis_workload_ladder`.

    For `xz`, the basis corpora are folded into the comparison ladders used for
    downstream analysis:
    - `can_base` -> `can_lodo`
    - `sil_base` -> `sil_loco`, `sil_lofo`

    This means one input row can expand to multiple analysis rows. The original
    `workload_ladder` column is preserved for provenance.
    """

    df = df.copy()
    if "analysis_workload_ladder" in df.columns:
        return df

    if "workload_ladder" not in df.columns:
        return df.assign(analysis_workload_ladder=pd.Series([pd.NA] * len(df), index=df.index, dtype="object"))

    if "system" not in df.columns or not (df["system"] == "xz").any():
        return df.assign(analysis_workload_ladder=df["workload_ladder"])

    expansion_map = {
        "can_base": ["can_lodo"],
        "sil_base": ["sil_loco", "sil_lofo"],
    }

    expanded_parts: list[pd.DataFrame] = []
    for ladder, ladder_df in df.groupby("workload_ladder", dropna=False, sort=False):
        ladder_targets = expansion_map.get(ladder, [ladder])
        for analysis_ladder in ladder_targets:
            expanded_parts.append(ladder_df.assign(analysis_workload_ladder=analysis_ladder))

    if not expanded_parts:
        return df.assign(analysis_workload_ladder=df["workload_ladder"])

    return pd.concat(expanded_parts, ignore_index=True)


def compute_metrics_per_sample(
    predictions_df: pd.DataFrame,
    *,
    spec: MetricsSpec = MetricsSpec(),
) -> pd.DataFrame:
    """Return a cumulative sample-level metrics table.

    The returned dataframe preserves all raw experiment columns and appends
    sample-level metric columns derived from them.
    """

    required = {"y_true", "y_pred", "pi_lower", "pi_upper", spec.workload_col}
    missing = sorted(required.difference(predictions_df.columns))
    if missing:
        raise KeyError(f"Missing required columns for metric computation: {missing}")

    df = _expand_analysis_workload_ladders(predictions_df)
    y_true = df["y_true"].to_numpy(dtype=float, copy=False)
    y_pred = df["y_pred"].to_numpy(dtype=float, copy=False)
    pi_lower = df["pi_lower"].to_numpy(dtype=float, copy=False)
    pi_upper = df["pi_upper"].to_numpy(dtype=float, copy=False)

    abs_error = np.abs(y_true - y_pred)
    ape = abs_error / np.maximum(np.abs(y_true), spec.eps)
    interval_width = np.abs(pi_upper - pi_lower)
    inter = interval_width / np.maximum(np.abs(y_pred), spec.eps)
    inter_y_true = interval_width / np.maximum(np.abs(y_true), spec.eps)
    covered = ((y_true >= pi_lower) & (y_true <= pi_upper)).astype(float)

    return df.assign(
        abs_error=abs_error,
        APE=ape,
        interval_width=interval_width,
        Inter=inter,
        Inter_y_true=inter_y_true,
        covered=covered,
    )


def _aggregate_workload(
    df_workload: pd.DataFrame,
    *,
    workload_col: str,
) -> dict[str, Any]:
    """Aggregate one workload from `metrics_per_sample.csv` to one summary row."""

    y_true = df_workload["y_true"].to_numpy(dtype=float, copy=False)
    y_pred = df_workload["y_pred"].to_numpy(dtype=float, copy=False)
    first = df_workload.iloc[0]
    return {
        "system": first["system"],
        "source": first["source"],
        "workload_id": first[workload_col],
        "analysis_workload_ladder": first.get("analysis_workload_ladder"),
        "model": first["model"],
        "cp_method": first["cp_method"],
        "target_col": first["target_col"],
        "alpha": float(first["alpha"]),
        "coverage": float(df_workload["covered"].mean()),
        "mean_interval_width": float(df_workload["interval_width"].mean()),
        "median_interval_width": float(df_workload["interval_width"].median()),
        "mean_inter": float(df_workload["Inter"].mean()),
        "median_inter": float(df_workload["Inter"].median()),
        "mean_inter_y_true": float(df_workload["Inter_y_true"].mean()),
        "median_inter_y_true": float(df_workload["Inter_y_true"].median()),
        "mae": float(mae_score(y_true=y_true, y_pred=y_pred)),
        "mape": float(mape_score(y_true=y_true, y_pred=y_pred)),
        "mean_abs_error": float(df_workload["abs_error"].mean()),
        "median_abs_error": float(df_workload["abs_error"].median()),
        # Sample-level `APE` becomes workload-level `MAPE` once averaged.
        "mean_ape": float(df_workload["APE"].mean()),
        "median_ape": float(df_workload["APE"].median()),
    }


def aggregate_metrics_per_workload(
    metrics_per_sample_df: pd.DataFrame,
    *,
    experiment_per_workload_df: pd.DataFrame,
    spec: MetricsSpec = MetricsSpec(),
) -> pd.DataFrame:
    """Aggregate sample-level metrics to one row per workload."""

    group_cols = [spec.workload_col]
    if "analysis_workload_ladder" in metrics_per_sample_df.columns:
        group_cols.append("analysis_workload_ladder")
    grouped = metrics_per_sample_df.groupby(group_cols, sort=True, dropna=False)
    rows = [_aggregate_workload(df_workload, workload_col=spec.workload_col) for _, df_workload in grouped]
    metrics_per_workload_df = pd.DataFrame(rows)

    if metrics_per_workload_df.empty:
        return metrics_per_workload_df

    mape_exact = (
        metrics_per_sample_df.groupby(spec.workload_col)[["y_true", "y_pred"]]
        .apply(
            lambda g: mean_absolute_percentage_error(
                g["y_true"].to_numpy(dtype=float),
                g["y_pred"].to_numpy(dtype=float),
            )
        )
        .reset_index(name="mape_exact")
        .rename(columns={spec.workload_col: "workload_id"})
    )
    metrics_per_workload_df = metrics_per_workload_df.drop(columns=["mape"]).merge(
        mape_exact,
        on="workload_id",
        how="left",
    )
    metrics_per_workload_df = metrics_per_workload_df.rename(columns={"mape_exact": "mape"})

    context_cols = [
        "system",
        "source",
        "workload_id",
        "model",
        "cp_method",
        "target_col",
        "alpha",
        "n_total_before_dropna",
        "n_total_after_dropna",
        "n_train",
        "n_test",
        "status",
        "reason",
    ]
    optional_context_cols = [
        c for c in experiment_per_workload_df.columns
        if c not in context_cols
        and c not in {"coverage", "mean_interval_width", "median_interval_width", "mean_inter", "median_inter",
                      "mean_inter_y_true", "median_inter_y_true", "mae", "mape", "mean_abs_error",
                      "median_abs_error", "mean_ape", "median_ape"}
    ]
    context_cols = context_cols + optional_context_cols
    metrics_per_workload_df = metrics_per_workload_df.merge(
        experiment_per_workload_df[context_cols],
        on=["system", "source", "workload_id", "model", "cp_method", "target_col", "alpha"],
        how="left",
    )

    sort_cols = ["system", "target_col", "model", "cp_method"]
    if "analysis_workload_ladder" in metrics_per_workload_df.columns:
        sort_cols.append("analysis_workload_ladder")
    sort_cols.append("workload_id")
    return metrics_per_workload_df.sort_values(sort_cols).reset_index(drop=True)


def compute_metrics_for_run_dir(
    *,
    run_dir: Path,
    spec: MetricsSpec = MetricsSpec(),
) -> dict[str, Any]:
    """Compute and persist step-5 artefacts for one run directory."""

    preds_path = run_dir / "predictions_test.csv"
    experiment_path = run_dir / "experiment_per_workload.csv"
    if not preds_path.exists():
        raise FileNotFoundError(f"Missing {preds_path}")
    if not experiment_path.exists():
        raise FileNotFoundError(f"Missing {experiment_path}")

    predictions_df = load_predictions(preds_path)
    experiment_per_workload_df = load_experiment_per_workload(experiment_path)
    metrics_per_sample_df = compute_metrics_per_sample(predictions_df, spec=spec)
    metrics_per_workload_df = aggregate_metrics_per_workload(
        metrics_per_sample_df,
        experiment_per_workload_df=experiment_per_workload_df,
        spec=spec,
    )

    sample_path = run_dir / "metrics_per_sample.csv"
    workload_path = run_dir / "metrics_per_workload.csv"
    metrics_dir = run_dir / "metrics"
    metrics_dir.mkdir(parents=True, exist_ok=True)
    summary_path = metrics_dir / "metrics_summary.json"

    metrics_per_sample_df.to_csv(sample_path, index=False)
    metrics_per_workload_df.to_csv(workload_path, index=False)

    summary = {
        "generated_at_utc": now_utc_iso(),
        "run_dir": str(run_dir),
        "paths": {
            "predictions_test": str(preds_path),
            "experiment_per_workload": str(experiment_path),
            "metrics_per_sample": str(sample_path),
            "metrics_per_workload": str(workload_path),
        },
        "counts": {
            "sample_rows": int(len(metrics_per_sample_df)),
            "workload_rows": int(len(metrics_per_workload_df)),
        },
        "sample_metric_columns": ["abs_error", "APE", "interval_width", "Inter", "Inter_y_true", "covered"],
    }
    write_json(summary_path, summary)

    return {
        "run_dir": str(run_dir),
        "metrics_per_sample": str(sample_path),
        "metrics_per_workload": str(workload_path),
        "summary_json": str(summary_path),
    }


def build_metrics_all(
    *,
    run_dirs: list[Path],
    out_path: Path,
) -> pd.DataFrame:
    """Combine all per-run workload tables into one global metrics table."""

    frames: list[pd.DataFrame] = []
    for run_dir in run_dirs:
        workload_path = run_dir / "metrics_per_workload.csv"
        if not workload_path.exists():
            raise FileNotFoundError(f"Missing {workload_path}")
        frames.append(pd.read_csv(workload_path))

    metrics_all_df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if not metrics_all_df.empty:
        metrics_all_df = metrics_all_df.sort_values(
            ["system", "target_col", "model", "cp_method", "workload_id"]
        ).reset_index(drop=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_all_df.to_csv(out_path, index=False)
    return metrics_all_df
