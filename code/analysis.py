"""Post-run analysis for RQ1 pipeline outputs.

This module analyzes a single RQ1 run directory produced by `pipeline.run_pipeline`.
It reads the test-sample level predictions (`predictions_test.csv`) and derives:
- workload-level aggregates (mean/median/std/min/max of a chosen value)
- pairwise workload comparisons on the intersection of configuration ids
- optional diagnostic plots (boxplot per workload, heatmaps for pairwise matrices)

Inputs:
- `<run_dir>/predictions_test.csv` with at least:
  - `workload_id` (workload identifier)
  - `config_id` (identifier to align samples across workloads)
  - a numeric `value_col` (default: `interval_width`)

Outputs (written under the same run directory):
- `<run_dir>/analysis/workload_aggregate_<value_col>.csv`
- `<run_dir>/analysis/pairwise_spearman_<value_col>.csv` and `<run_dir>/analysis/pairwise_n_common_<value_col>.csv`
- `<run_dir>/analysis/pairwise_wilcoxon_pvalues_<value_col>.csv` and `<run_dir>/analysis/pairwise_wilcoxon_n_common_<value_col>.csv`
- `<run_dir>/analysis/heatmap_spearman_<value_col>.png` (optional)
- `<run_dir>/analysis/heatmap_wilcoxon_pvalues_<value_col>.png` (optional)
- `<run_dir>/figures/<value_col>_boxplot.png` (optional)
- `<run_dir>/analysis/analysis_summary.json`

This module is designed for non-interactive, headless runs (matplotlib backend "Agg").
For the German implementation overview, see:
`BachelorarbeitEZ/docs/implementierung/evaluation-and-plots.md`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

import gc

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.stats import spearmanr, wilcoxon

from utils.io_utils import write_json


@dataclass(frozen=True)
class PairwiseSpec:
    """Configuration for workload-level analysis, pairwise comparisons, and plots.

    Attributes:
        value_col: Backwards-compatible single metric to analyze.
        value_cols: Optional list of metrics to analyze. If set, it takes precedence over `value_col`.
            Metrics can be either columns already present in `predictions_test.csv` (e.g. `interval_width`)
            or derived metrics that this module can compute from predictions:
            - `abs_error`: |y_true - y_pred|
            - `ape`: |y_true - y_pred| / max(|y_true|, eps)
            - `covered`: 1 if y_true in [pi_lower, pi_upper] else 0
        id_col: Identifier column used to align rows across workloads (default: config id).
        workload_col: Column name that identifies workloads.
        min_common: Minimum number of common ids required to compute a statistic.
        max_workloads_for_plots: Safety guard to avoid generating huge pairwise plots/matrices (heatmaps).
        boxplot_chunk_size: If the number of workloads is large, generate multiple boxplots in chunks of this size.
    """

    value_col: str = "interval_width"
    value_cols: list[str] | None = None
    id_col: str = "config_id"
    workload_col: str = "workload_id"
    min_common: int = 10
    max_workloads_for_plots: int = 50
    boxplot_chunk_size: int = 20


def _metrics_to_analyze(spec: PairwiseSpec) -> list[str]:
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


def pairwise_spearman(
    df: pd.DataFrame, *, spec: PairwiseSpec
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute pairwise Spearman correlations between workloads.

    The correlation is computed on the intersection of configuration ids for each
    workload pair. For a workload pair `(w1, w2)` we:
    - select `id_col` and `value_col` for both workloads
    - inner-join on `id_col` to keep only common configurations
    - compute Spearman correlation on the paired `value_col` vectors

    Args:
        df: Predictions dataframe (typically loaded from `predictions_test.csv`).
        spec: Pairwise configuration (columns, thresholds).

    Returns:
        A tuple `(corr, n_common)` where:
        - `corr` is a square dataframe (workloads x workloads) with correlations
        - `n_common` is a square dataframe with the number of common ids per pair

    Notes:
        If fewer than `spec.min_common` common ids exist for a pair, the correlation
        is reported as NaN.
    """

    workloads = sorted(df[spec.workload_col].unique())
    corr = pd.DataFrame(index=workloads, columns=workloads, dtype=float)
    n_common = pd.DataFrame(index=workloads, columns=workloads, dtype=int)

    # Memory-efficient representation per workload: sorted arrays for fast intersection.
    arrays_by_w: dict[Any, tuple[np.ndarray, np.ndarray]] = {}
    for w, g in df[[spec.workload_col, spec.id_col, spec.value_col]].dropna().groupby(spec.workload_col, sort=True):
        ids = g[spec.id_col].to_numpy(copy=False)
        vals = g[spec.value_col].to_numpy(dtype=float, copy=False)
        order = np.argsort(ids)
        arrays_by_w[w] = (ids[order], vals[order])

    for i, w1 in enumerate(workloads):
        corr.loc[w1, w1] = 1.0
        ids1, x1 = arrays_by_w.get(w1, (np.array([], dtype=float), np.array([], dtype=float)))
        n_common.loc[w1, w1] = int(len(ids1))
        for j in range(i + 1, len(workloads)):
            w2 = workloads[j]
            ids2, x2 = arrays_by_w.get(w2, (np.array([], dtype=float), np.array([], dtype=float)))
            # Align via intersection of config ids without allocating a merged DataFrame.
            _common, idx1, idx2 = np.intersect1d(ids1, ids2, assume_unique=False, return_indices=True)
            n = int(len(idx1))
            n_common.loc[w1, w2] = n
            n_common.loc[w2, w1] = n

            if n < spec.min_common:
                c = np.nan
            else:
                x = x1[idx1]
                y = x2[idx2]

                # Spearman is undefined if either input is constant.
                if np.nanmax(x) == np.nanmin(x) or np.nanmax(y) == np.nanmin(y):
                    c = np.nan
                else:
                    res = spearmanr(x, y)
                    if hasattr(res, "statistic"):
                        c_val = cast(Any, res).statistic
                    else:
                        c_val = cast(Any, res)[0]
                    c = float(c_val)

            corr.loc[w1, w2] = c
            corr.loc[w2, w1] = c

    return corr, n_common


def pairwise_wilcoxon_pvalues(
    df: pd.DataFrame, *, spec: PairwiseSpec
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute pairwise Wilcoxon signed-rank p-values between workloads.

    For each workload pair, values are aligned by `id_col` (intersection via inner join)
    and compared using the paired Wilcoxon signed-rank test.

    Args:
        df: Predictions dataframe (typically loaded from `predictions_test.csv`).
        spec: Pairwise configuration (columns, thresholds).

    Returns:
        A tuple `(pvals, n_common)` where:
        - `pvals` is a square dataframe (workloads x workloads) with p-values
        - `n_common` is a square dataframe with the number of common ids per pair

    Notes:
        If fewer than `spec.min_common` common ids exist for a pair, the p-value is NaN.
    """

    workloads = sorted(df[spec.workload_col].unique())
    pvals = pd.DataFrame(index=workloads, columns=workloads, dtype=float)
    n_common = pd.DataFrame(index=workloads, columns=workloads, dtype=int)

    arrays_by_w: dict[Any, tuple[np.ndarray, np.ndarray]] = {}
    for w, g in df[[spec.workload_col, spec.id_col, spec.value_col]].dropna().groupby(spec.workload_col, sort=True):
        ids = g[spec.id_col].to_numpy(copy=False)
        vals = g[spec.value_col].to_numpy(dtype=float, copy=False)
        order = np.argsort(ids)
        arrays_by_w[w] = (ids[order], vals[order])

    for i, w1 in enumerate(workloads):
        pvals.loc[w1, w1] = 1.0
        ids1, x1 = arrays_by_w.get(w1, (np.array([], dtype=float), np.array([], dtype=float)))
        n_common.loc[w1, w1] = int(len(ids1))
        for j in range(i + 1, len(workloads)):
            w2 = workloads[j]
            ids2, x2 = arrays_by_w.get(w2, (np.array([], dtype=float), np.array([], dtype=float)))
            _common, idx1, idx2 = np.intersect1d(ids1, ids2, assume_unique=False, return_indices=True)
            n = int(len(idx1))
            n_common.loc[w1, w2] = n
            n_common.loc[w2, w1] = n

            if n < spec.min_common:
                p = np.nan
            else:
                x = x1[idx1]
                y = x2[idx2]
                d = x - y

                if np.all(d == 0):
                    p = 1.0
                else:
                    try:
                        _stat, p = wilcoxon(x, y)
                    except ValueError:
                        p = 1.0
                    except TypeError:
                        try:
                            _stat, p = wilcoxon(d)
                        except ValueError:
                            p = 1.0

            pvals.loc[w1, w2] = p
            pvals.loc[w2, w1] = p

    return pvals, n_common


def _plot_heatmap(matrix: pd.DataFrame, *, out_path: Path, title: str, vmin: float | None = None, vmax: float | None = None) -> None:
    """Plot a square heatmap for a workload-by-workload matrix."""

    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(max(6, 0.4 * len(matrix)), max(4, 0.35 * len(matrix))))
    sns.heatmap(matrix, cmap="viridis", vmin=vmin, vmax=vmax, square=True)
    plt.title(title)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()


def _plot_workload_boxplot(df: pd.DataFrame, *, spec: PairwiseSpec, out_path: Path, title: str) -> None:
    """Plot the distribution of `spec.value_col` per workload as a boxplot.

    Args:
        df: Predictions dataframe (test samples), must contain `spec.workload_col` and `spec.value_col`.
        spec: Pairwise configuration (columns).
        out_path: Target image path (directories are created if needed).
        title: Plot title.
    """

    out_path.parent.mkdir(parents=True, exist_ok=True)
    n_w = int(df[spec.workload_col].nunique())
    plt.figure(figsize=(max(8, 0.4 * n_w), 4))
    sns.boxplot(data=df, x=spec.workload_col, y=spec.value_col)
    plt.xticks(rotation=30, ha="right")
    plt.title(title)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()


def _plot_workload_boxplots_chunked(
    df: pd.DataFrame,
    *,
    spec: PairwiseSpec,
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
    spec: PairwiseSpec = PairwiseSpec(),
) -> dict[str, Any]:
    """Analyze one pipeline run directory produced by `pipeline.run_pipeline`.

    This function reads `<run_dir>/predictions_test.csv` and writes analysis artefacts under
    `<run_dir>/analysis/`. It also writes an `analysis_summary.json` that enumerates the
    produced artefacts and basic context (workloads, value column).

    Args:
        run_dir: Directory containing `predictions_test.csv` from a single pipeline run.
        spec: Analysis configuration (columns, thresholds, plot guards).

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
        # Pairwise Spearman/Wilcoxon and boxplots are typically not meaningful for it,
        # and can be misleading. We therefore only aggregate it.
        aggregate_only = metric == "covered"

        # Create a temporary spec for this metric to re-use pairwise/plot helpers.
        spec_m = PairwiseSpec(
            value_col=metric,
            value_cols=None,
            id_col=spec.id_col,
            workload_col=spec.workload_col,
            min_common=spec.min_common,
            max_workloads_for_plots=spec.max_workloads_for_plots,
            boxplot_chunk_size=spec.boxplot_chunk_size,
        )

        # Reduce working set for this metric to keep memory bounded.
        df_metric = df[[spec_m.workload_col, spec_m.id_col, spec_m.value_col]].dropna()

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

        # Pairwise only if multiple workloads
        if (not aggregate_only) and len(workloads) >= 2:
            corr, n_corr = pairwise_spearman(df_metric, spec=spec_m)
            corr_path = out_dir / f"pairwise_spearman_{metric}.csv"
            n_corr_path = out_dir / f"pairwise_n_common_{metric}.csv"
            corr.to_csv(corr_path)
            n_corr.to_csv(n_corr_path)

            pvals, n_wx = pairwise_wilcoxon_pvalues(df_metric, spec=spec_m)
            pvals_path = out_dir / f"pairwise_wilcoxon_pvalues_{metric}.csv"
            n_wx_path = out_dir / f"pairwise_wilcoxon_n_common_{metric}.csv"
            pvals.to_csv(pvals_path)
            n_wx.to_csv(n_wx_path)

            metric_result["pairwise"] = {
                "spearman_corr_csv": str(corr_path),
                "spearman_n_common_csv": str(n_corr_path),
                "wilcoxon_pvalues_csv": str(pvals_path),
                "wilcoxon_n_common_csv": str(n_wx_path),
            }

            # Heatmaps (guard for huge matrices)
            if len(workloads) <= spec_m.max_workloads_for_plots:
                _plot_heatmap(
                    corr,
                    out_path=out_dir / f"heatmap_spearman_{metric}.png",
                    title=f"Spearman (pairwise) – {metric}",
                    vmin=-1.0,
                    vmax=1.0,
                )
                _plot_heatmap(
                    pvals,
                    out_path=out_dir / f"heatmap_wilcoxon_pvalues_{metric}.png",
                    title=f"Wilcoxon p-values (pairwise) – {metric}",
                    vmin=0.0,
                    vmax=1.0,
                )
                metric_result["heatmaps"] = {
                    "spearman_png": str(out_dir / f"heatmap_spearman_{metric}.png"),
                    "wilcoxon_pvalues_png": str(out_dir / f"heatmap_wilcoxon_pvalues_{metric}.png"),
                }

        result["artifacts"][metric] = metric_result

        # Proactively free memory (important for long notebook runs / limited-RAM VMs).
        del df_metric
        gc.collect()

    summary_path = out_dir / "analysis_summary.json"
    write_json(summary_path, result)
    result["summary_json"] = str(summary_path)
    return result

