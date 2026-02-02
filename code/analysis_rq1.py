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
    value_col: str = "interval_width"
    id_col: str = "config_id"
    workload_col: str = "workload_id"
    min_common: int = 10
    max_workloads_for_plots: int = 50


def load_predictions(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def pairwise_spearman(
    df: pd.DataFrame, *, spec: PairwiseSpec
) -> tuple[pd.DataFrame, pd.DataFrame]:
    workloads = sorted(df[spec.workload_col].unique())
    corr = pd.DataFrame(index=workloads, columns=workloads, dtype=float)
    n_common = pd.DataFrame(index=workloads, columns=workloads, dtype=int)

    by_w = {w: df[df[spec.workload_col] == w][[spec.id_col, spec.value_col]].dropna() for w in workloads}

    for i, w1 in enumerate(workloads):
        corr.loc[w1, w1] = 1.0
        n_common.loc[w1, w1] = len(by_w[w1])
        for j in range(i + 1, len(workloads)):
            w2 = workloads[j]
            merged = by_w[w1].merge(by_w[w2], on=spec.id_col, suffixes=("_1", "_2"))
            n = len(merged)
            n_common.loc[w1, w2] = n
            n_common.loc[w2, w1] = n
            if n < spec.min_common:
                c = np.nan
            else:
                c, _p = spearmanr(merged[f"{spec.value_col}_1"], merged[f"{spec.value_col}_2"])
            corr.loc[w1, w2] = c
            corr.loc[w2, w1] = c

    return corr, n_common


def pairwise_wilcoxon_pvalues(
    df: pd.DataFrame, *, spec: PairwiseSpec
) -> tuple[pd.DataFrame, pd.DataFrame]:
    workloads = sorted(df[spec.workload_col].unique())
    pvals = pd.DataFrame(index=workloads, columns=workloads, dtype=float)
    n_common = pd.DataFrame(index=workloads, columns=workloads, dtype=int)

    by_w = {w: df[df[spec.workload_col] == w][[spec.id_col, spec.value_col]].dropna() for w in workloads}

    for i, w1 in enumerate(workloads):
        pvals.loc[w1, w1] = 1.0
        n_common.loc[w1, w1] = len(by_w[w1])
        for j in range(i + 1, len(workloads)):
            w2 = workloads[j]
            merged = by_w[w1].merge(by_w[w2], on=spec.id_col, suffixes=("_1", "_2"))
            n = len(merged)
            n_common.loc[w1, w2] = n
            n_common.loc[w2, w1] = n
            if n < spec.min_common:
                p = np.nan
            else:
                try:
                    _stat, p = wilcoxon(
                        merged[f"{spec.value_col}_1"].to_numpy(),
                        merged[f"{spec.value_col}_2"].to_numpy(),
                    )
                except TypeError:
                    # very old scipy versions may have different signatures; fall back to difference vector
                    _stat, p = wilcoxon(
                        (merged[f"{spec.value_col}_1"] - merged[f"{spec.value_col}_2"]).to_numpy()
                    )
            pvals.loc[w1, w2] = p
            pvals.loc[w2, w1] = p

    return pvals, n_common


def _plot_heatmap(matrix: pd.DataFrame, *, out_path: Path, title: str, vmin: float | None = None, vmax: float | None = None) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(max(6, 0.4 * len(matrix)), max(4, 0.35 * len(matrix))))
    sns.heatmap(matrix, cmap="viridis", vmin=vmin, vmax=vmax, square=True)
    plt.title(title)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()


def _plot_workload_boxplot(df: pd.DataFrame, *, spec: PairwiseSpec, out_path: Path, title: str) -> None:
    """Plot the distribution of `spec.value_col` per workload as a boxplot."""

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
    """Analyze one pipeline run directory produced by `pipeline.run_pipeline`."""
    preds_path = run_dir / "predictions_test.csv"
    if not preds_path.exists():
        raise FileNotFoundError(f"Missing {preds_path}")

    df = load_predictions(preds_path)
    workloads = sorted(df[spec.workload_col].unique())

    out_dir = run_dir / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Workload-level aggregates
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

