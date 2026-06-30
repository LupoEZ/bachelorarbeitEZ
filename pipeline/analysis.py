"""Post-run analysis for pipeline outputs.

This module analyzes a single run directory produced by `pipeline.run_pipeline`.
It reads the test-sample level predictions (`predictions_test.csv`) and derives:
- workload-level aggregates (mean/median/std/min/max of a chosen value)
- optional diagnostic plots (boxplot per workload)

Inputs:
- `<run_dir>/predictions_test.csv` with at least:
  - `workload_id` (workload identifier)
    - prediction-related columns used to derive metrics (e.g. `y_true`, `y_pred`, `pi_lower`, `pi_upper`)
    - one or more numeric metric columns to aggregate (e.g. `interval_width`)

Outputs (written under the same run directory):
- `<run_dir>/analysis/workload_aggregate_<value_col>.csv`
- `<run_dir>/figures/<value_col>_boxplot.png` (optional)
- `<run_dir>/analysis/analysis_summary.json`

This module is designed for non-interactive, headless runs (matplotlib backend "Agg").
For the German implementation overview, see:
`BachelorarbeitEZ/docs/implementierung/evaluation-and-plots.md`.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any, Literal

import gc

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from utils.io_utils import write_json


def _path_for_savefig(path: Path) -> str:
    """Return a path string that is safe for `matplotlib.pyplot.savefig` on Windows.

    Windows can fail with `OSError: [Errno 22] Invalid argument` for deep output
    directories (classic MAX_PATH issues). Prefixing absolute paths with `\\?\\`
    (or `\\?\\UNC\\` for network paths) enables extended-length path handling.
    """

    try:
        resolved = path.resolve()
    except OSError:
        resolved = path

    s = str(resolved)
    if os.name != "nt":
        return s
    if s.startswith("\\\\?\\"):
        return s
    if s.startswith("\\\\"):
        # UNC path: \\server\share\... -> \\?\UNC\server\share\...
        return "\\\\?\\UNC\\" + s.lstrip("\\")
    return "\\\\?\\" + s


@dataclass(frozen=True)
class AnalysisSpec:
    """Configuration for workload-level analysis and plots.

    Attributes:
        value_col: Backwards-compatible single metric to analyze.
        value_cols: Optional list of metrics to analyze. If set, it takes precedence over `value_col`.
            Metrics can be either columns already present in `predictions_test.csv` (e.g. `interval_width`)
            or derived metrics that this module can compute from predictions:
            - `abs_error`: |y_true - y_pred|
            - `ape`: |y_true - y_pred| / max(|y_true|, eps)
            - `covered`: 1 if y_true in [pi_lower, pi_upper] else 0
        workload_col: Column name that identifies workloads.
        boxplot_chunk_size: If the number of workloads is large, generate multiple boxplots in chunks of this size.
    """

    value_col: str = "interval_width"
    value_cols: list[str] | None = None
    workload_col: str = "workload_id"
    boxplot_chunk_size: int = 20


def _metrics_to_analyze(spec: AnalysisSpec) -> list[str]:
    if spec.value_cols is not None:
        return list(spec.value_cols)
    return [spec.value_col]


def _ensure_derived_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Add derived, per-test-sample metric columns if possible.

    This keeps the analysis centered on `predictions_test.csv` (per test sample / config)
    and enables analyzing performance-related metrics (MAE/MAPE) at the same granularity.
    """

    required = {"y_true", "y_pred", "pi_lower", "pi_upper"}
    if not required.issubset(df.columns):
        return df

    y_true = df["y_true"].to_numpy(dtype=float, copy=False)
    y_pred = df["y_pred"].to_numpy(dtype=float, copy=False)
    pi_lower = df["pi_lower"].to_numpy(dtype=float, copy=False)
    pi_upper = df["pi_upper"].to_numpy(dtype=float, copy=False)

    abs_error = np.abs(y_true - y_pred)
    eps = np.finfo(float).eps
    ape = abs_error / np.maximum(np.abs(y_true), eps)
    covered = ((y_true >= pi_lower) & (y_true <= pi_upper)).astype(float)

    if "abs_error" not in df.columns:
        df = df.assign(abs_error=abs_error)
    if "ape" not in df.columns:
        df = df.assign(ape=ape)
    if "covered" not in df.columns:
        df = df.assign(covered=covered)
    return df


def load_predictions(path: Path) -> pd.DataFrame:
    """Load the per-test-sample prediction artefact produced by the pipeline.

    Args:
        path: Path to `predictions_test.csv`.

    Returns:
        The predictions dataframe.
    """

    return pd.read_csv(path)


def _plot_workload_boxplot(df: pd.DataFrame, *, spec: AnalysisSpec, out_path: Path, title: str) -> None:
    """Plot the distribution of `spec.value_col` per workload as a boxplot.

    Args:
        df: Predictions dataframe (test samples), must contain `spec.workload_col` and `spec.value_col`.
        spec: Analysis configuration (columns).
        out_path: Target image path (directories are created if needed).
        title: Plot title.
    """

    out_path.parent.mkdir(parents=True, exist_ok=True)
    n_w = int(df[spec.workload_col].nunique())
    plt.figure(figsize=(max(8, 0.4 * n_w), 4))
    sns.boxplot(
        data=df, 
        x=spec.workload_col, 
        y=spec.value_col,
        showfliers=False
    )
    plt.xticks(rotation=30, ha="right")
    plt.title(title)
    plt.tight_layout()
    plt.savefig(_path_for_savefig(out_path), dpi=200)
    plt.close()


def _plot_workload_boxplots_chunked(
    df: pd.DataFrame,
    *,
    spec: AnalysisSpec,
    out_dir: Path,
    title_prefix: str,
) -> list[str]:
    """Generate one or multiple boxplots, chunked by workload to keep plots readable."""

    out_dir.mkdir(parents=True, exist_ok=True)
    workloads = sorted(df[spec.workload_col].unique())
    if not workloads:
        return []

    chunk_size = int(spec.boxplot_chunk_size)
    if chunk_size <= 0:
        raise ValueError("boxplot_chunk_size must be positive")

    n_parts = int(np.ceil(len(workloads) / chunk_size))
    out_paths: list[str] = []
    for part_idx in range(n_parts):
        start = part_idx * chunk_size
        end = min((part_idx + 1) * chunk_size, len(workloads))
        w_chunk = workloads[start:end]
        df_chunk = df[df[spec.workload_col].isin(w_chunk)]

        if n_parts == 1:
            filename = f"{spec.value_col}_boxplot.png"
            title = f"{title_prefix} – {spec.value_col}"
        else:
            filename = f"{spec.value_col}_boxplot_part{part_idx + 1:02d}of{n_parts:02d}.png"
            title = f"{title_prefix} – {spec.value_col} (part {part_idx + 1}/{n_parts})"

        out_path = out_dir / filename
        _plot_workload_boxplot(df_chunk, spec=spec, out_path=out_path, title=title)
        out_paths.append(str(out_path))
    return out_paths


def analyze_run_dir(
    *,
    run_dir: Path,
    spec: AnalysisSpec = AnalysisSpec(),
) -> dict[str, Any]:
    """Analyze one pipeline run directory produced by `pipeline.run_pipeline`.

    This function reads `<run_dir>/predictions_test.csv` and writes analysis artefacts under
    `<run_dir>/analysis/`. It also writes an `analysis_summary.json` that enumerates the
    produced artefacts and basic context (workloads, value column).

    Args:
        run_dir: Directory containing `predictions_test.csv` from a single pipeline run.
        spec: Analysis configuration (columns and plot guards).

    Returns:
        A dictionary with paths to generated artefacts (CSV/PNG/JSON) and basic metadata.

    Raises:
        FileNotFoundError: If `<run_dir>/predictions_test.csv` does not exist.
    """
    preds_path = run_dir / "predictions_test.csv"
    if not preds_path.exists():
        raise FileNotFoundError(f"Missing {preds_path}")

    df = load_predictions(preds_path)
    df = _ensure_derived_metrics(df)
    workloads = sorted(df[spec.workload_col].unique())

    metrics = _metrics_to_analyze(spec)

    out_dir = run_dir / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)

    result: dict[str, Any] = {
        "run_dir": str(run_dir),
        "workloads": workloads,
        "metrics": metrics,
        "artifacts": {},
    }

    for metric in metrics:
        if metric not in df.columns:
            raise KeyError(
                f"Metric '{metric}' not found in predictions dataframe. "
                f"Available columns: {sorted(df.columns)}"
            )

        # Coverage is a bounded/binary indicator at sample-level.
        # Aggregates are typically more meaningful than a boxplot.
        aggregate_only = metric == "covered"

        # Create a temporary spec for this metric to re-use plot helpers.
        spec_m = AnalysisSpec(
            value_col=metric,
            value_cols=None,
            workload_col=spec.workload_col,
            boxplot_chunk_size=spec.boxplot_chunk_size,
        )

        # Reduce working set for this metric to keep memory bounded.
        df_metric = df[[spec_m.workload_col, spec_m.value_col]].dropna()

        # Workload-level aggregates (per metric)
        agg = (
            df_metric.groupby(spec_m.workload_col)[spec_m.value_col]
            .agg(["count", "mean", "median", "std", "min", "max"])
            .reset_index()
            .rename(columns={spec_m.workload_col: "workload_id"})
        )
        agg_path = out_dir / f"workload_aggregate_{metric}.csv"
        agg.to_csv(agg_path, index=False)

        metric_result: dict[str, Any] = {
            "aggregate_csv": str(agg_path),
        }

        # Boxplots: chunked to keep readability (stored in `run_dir/figures`).
        if not aggregate_only and not df_metric.empty:
            boxplot_paths = _plot_workload_boxplots_chunked(
                df_metric,
                spec=spec_m,
                out_dir=run_dir / "figures",
                title_prefix="Boxplot per workload",
            )
            metric_result["boxplot_pngs"] = boxplot_paths

        result["artifacts"][metric] = metric_result

        # Proactively free memory (important for long notebook runs / limited-RAM VMs).
        del df_metric
        gc.collect()

    summary_path = out_dir / "analysis_summary.json"
    write_json(summary_path, result)
    result["summary_json"] = str(summary_path)
    return result

