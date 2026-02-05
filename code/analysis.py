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
from typing import Any, Literal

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
    """Configuration for pairwise workload comparisons and plots.

    Attributes:
        value_col: Numeric column to compare across workloads (default: interval width).
        id_col: Identifier column used to align rows across workloads (default: config id).
        workload_col: Column name that identifies workloads.
        min_common: Minimum number of common ids required to compute a statistic.
        max_workloads_for_plots: Safety guard to avoid generating huge plots/matrices.
    """

    value_col: str = "interval_width"
    id_col: str = "config_id"
    workload_col: str = "workload_id"
    min_common: int = 10
    max_workloads_for_plots: int = 50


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

    # Pre-slice per workload to avoid repeating filters inside the nested loops.
    by_w = {w: df[df[spec.workload_col] == w][[spec.id_col, spec.value_col]].dropna() for w in workloads}

    for i, w1 in enumerate(workloads):
        corr.loc[w1, w1] = 1.0
        n_common.loc[w1, w1] = len(by_w[w1])
        for j in range(i + 1, len(workloads)):
            w2 = workloads[j]
            # Inner join on config ids to align the same configuration across workloads.
            merged = by_w[w1].merge(by_w[w2], on=spec.id_col, suffixes=("_1", "_2"))
            n = len(merged)
            n_common.loc[w1, w2] = n
            n_common.loc[w2, w1] = n
            if n < spec.min_common:
                c = np.nan
            else:
                x = merged[f"{spec.value_col}_1"].to_numpy(dtype=float, copy=False)
                y = merged[f"{spec.value_col}_2"].to_numpy(dtype=float, copy=False)

                # Spearman is undefined if either input is constant (SciPy would warn and return NaN).
                if np.nanmax(x) == np.nanmin(x) or np.nanmax(y) == np.nanmin(y):
                    c = np.nan
                else:
                    # Spearman correlation of paired values (rank-based, robust to monotonic transforms).
                    c, _p = spearmanr(x, y)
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

    # Pre-slice per workload to avoid repeating filters inside the nested loops.
    by_w = {w: df[df[spec.workload_col] == w][[spec.id_col, spec.value_col]].dropna() for w in workloads}

    for i, w1 in enumerate(workloads):
        pvals.loc[w1, w1] = 1.0
        n_common.loc[w1, w1] = len(by_w[w1])
        for j in range(i + 1, len(workloads)):
            w2 = workloads[j]
            # Inner join on ids to ensure paired comparisons over the same configurations.
            merged = by_w[w1].merge(by_w[w2], on=spec.id_col, suffixes=("_1", "_2"))
            n = len(merged)
            n_common.loc[w1, w2] = n
            n_common.loc[w2, w1] = n
            if n < spec.min_common:
                p = np.nan
            else:
                x = merged[f"{spec.value_col}_1"].to_numpy(dtype=float, copy=False)
                y = merged[f"{spec.value_col}_2"].to_numpy(dtype=float, copy=False)
                d = x - y

                # SciPy raises if all paired differences are exactly zero.
                # In that case the two paired samples are identical -> no evidence for a shift.
                if np.all(d == 0):
                    p = 1.0
                else:
                    try:
                        _stat, p = wilcoxon(x, y)
                    except ValueError:
                        p = 1.0
                    except TypeError:
                        # very old scipy versions may have different signatures; fall back to difference vector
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
    workloads = sorted(df[spec.workload_col].unique())

    out_dir = run_dir / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Workload-level aggregates
    # Aggregate the value distribution per workload to enable workload-level comparisons.
    agg = (
        df.groupby(spec.workload_col)[spec.value_col]
        .agg(["count", "mean", "median", "std", "min", "max"])
        .reset_index()
        .rename(columns={spec.workload_col: "workload_id"})
    )
    agg_path = out_dir / f"workload_aggregate_{spec.value_col}.csv"
    agg.to_csv(agg_path, index=False)

    result: dict[str, Any] = {
        "run_dir": str(run_dir),
        "workloads": workloads,
        "value_col": spec.value_col,
        "aggregate_csv": str(agg_path),
        "pairwise": {},
    }

    # Basic plot: distribution per workload (kept in `run_dir/figures` for consistency with older runs).
    if not df.empty and len(workloads) <= spec.max_workloads_for_plots:
        boxplot_path = run_dir / "figures" / f"{spec.value_col}_boxplot.png"
        _plot_workload_boxplot(
            df,
            spec=spec,
            out_path=boxplot_path,
            title=f"Boxplot per workload – {spec.value_col}",
        )
        result["boxplot_png"] = str(boxplot_path)

    # Pairwise only if multiple workloads
    if len(workloads) >= 2:
        corr, n_corr = pairwise_spearman(df, spec=spec)
        corr_path = out_dir / f"pairwise_spearman_{spec.value_col}.csv"
        n_corr_path = out_dir / f"pairwise_n_common_{spec.value_col}.csv"
        corr.to_csv(corr_path)
        n_corr.to_csv(n_corr_path)

        pvals, n_wx = pairwise_wilcoxon_pvalues(df, spec=spec)
        pvals_path = out_dir / f"pairwise_wilcoxon_pvalues_{spec.value_col}.csv"
        n_wx_path = out_dir / f"pairwise_wilcoxon_n_common_{spec.value_col}.csv"
        pvals.to_csv(pvals_path)
        n_wx.to_csv(n_wx_path)

        result["pairwise"] = {
            "spearman_corr_csv": str(corr_path),
            "spearman_n_common_csv": str(n_corr_path),
            "wilcoxon_pvalues_csv": str(pvals_path),
            "wilcoxon_n_common_csv": str(n_wx_path),
        }

        # Plots (guard for huge matrices)
        if len(workloads) <= spec.max_workloads_for_plots:
            _plot_heatmap(
                corr,
                out_path=out_dir / f"heatmap_spearman_{spec.value_col}.png",
                title=f"Spearman (pairwise) – {spec.value_col}",
                vmin=-1.0,
                vmax=1.0,
            )
            _plot_heatmap(
                pvals,
                out_path=out_dir / f"heatmap_wilcoxon_pvalues_{spec.value_col}.png",
                title=f"Wilcoxon p-values (pairwise) – {spec.value_col}",
                vmin=0.0,
                vmax=1.0,
            )

    summary_path = out_dir / "analysis_summary.json"
    write_json(summary_path, result)
    result["summary_json"] = str(summary_path)
    return result

