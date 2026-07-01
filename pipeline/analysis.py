"""Post-run analysis for metric artefacts.

This module implements step 6 of the thesis workflow. It analyzes a single run
directory after step 5 has already produced sample-level metric artefacts.
It reads `metrics_per_sample.csv` and derives:
- workload-level descriptive summaries of an existing metric column
- optional diagnostic plots (violin plot per workload)

Inputs:
- `<run_dir>/metrics_per_sample.csv` with at least:
  - `workload_id` (workload identifier)
  - one or more numeric metric columns already computed in step 5 (e.g. `APE`, `Inter`, `Inter_y_true`)

Outputs (written under the same run directory):
- `<run_dir>/analysis/workload_aggregate_<value_col>.csv`
- `<run_dir>/figures/<value_col>_violinplot.png` (optional)
- `<run_dir>/figures/Inter_y_true_heatmap.png` (optional)
- `<run_dir>/figures/Inter_y_true_clustermap_*.png` (optional)
- `<run_dir>/analysis/analysis_summary.json`

This module is designed for non-interactive, headless runs (matplotlib backend "Agg").
For the German implementation overview, see:
`BachelorarbeitEZ/docs/implementierung/evaluation-and-plots.md`.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any

import gc

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import mean_absolute_percentage_error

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
        value_cols: Optional list of already-computed metric columns to analyze.
            If set, it takes precedence over `value_col`.
        workload_col: Column name that identifies workloads.
        plot_chunk_size: If the number of workloads is large, generate multiple plots in chunks of this size.
    """

    value_col: str = "Inter"
    value_cols: list[str] | None = None
    workload_col: str = "workload_id"
    plot_chunk_size: int = 20


def _metrics_to_analyze(spec: AnalysisSpec) -> list[str]:
    if spec.value_cols is not None:
        return list(spec.value_cols)
    return [spec.value_col]


def _filter_below_percentile(df: pd.DataFrame, value_col: str, percentile: float = 99.0) -> pd.DataFrame:
    """Return rows whose `value_col` is at or below the given percentile threshold."""

    values = df[value_col].dropna()
    if values.empty:
        return df.iloc[0:0]
    threshold = float(values.quantile(percentile / 100.0))
    return df[df[value_col] <= threshold]


def load_metrics_per_sample(path: Path) -> pd.DataFrame:
    """Load the per-test-sample metric artefact produced by step 5.

    Args:
        path: Path to `metrics_per_sample.csv`.

    Returns:
        The metrics dataframe.
    """

    return pd.read_csv(path)


def _plot_workload_violinplot(df: pd.DataFrame, *, spec: AnalysisSpec, out_path: Path, title: str) -> None:
    """Plot the distribution of `spec.value_col` per workload as a violin plot.

    Args:
        df: Sample-level metrics dataframe, must contain `spec.workload_col` and `spec.value_col`.
        spec: Analysis configuration (columns).
        out_path: Target image path (directories are created if needed).
        title: Plot title.
    """

    out_path.parent.mkdir(parents=True, exist_ok=True)
    n_w = int(df[spec.workload_col].nunique())
    plt.figure(figsize=(max(8, 0.4 * n_w), 4))
    sns.violinplot(
        data=df,
        x=spec.workload_col,
        y=spec.value_col,
        cut=0,
        inner="box",
        fill=True,
    )
    plt.xticks(rotation=30, ha="right")
    plt.title(title)
    plt.tight_layout()
    plt.savefig(_path_for_savefig(out_path), dpi=200)
    plt.close()


def _plot_workload_violinplots_chunked(
    df: pd.DataFrame,
    *,
    spec: AnalysisSpec,
    out_dir: Path,
    title_prefix: str,
    filename_stem: str | None = None,
    filename_suffix: str = "",
) -> list[str]:
    """Generate one or multiple violin plots, chunked by workload to keep plots readable."""

    out_dir.mkdir(parents=True, exist_ok=True)
    workloads = sorted(df[spec.workload_col].unique())
    if not workloads:
        return []

    chunk_size = int(spec.plot_chunk_size)
    if chunk_size <= 0:
        raise ValueError("plot_chunk_size must be positive")

    stem = filename_stem if filename_stem is not None else spec.value_col
    n_parts = int(np.ceil(len(workloads) / chunk_size))
    out_paths: list[str] = []
    for part_idx in range(n_parts):
        start = part_idx * chunk_size
        end = min((part_idx + 1) * chunk_size, len(workloads))
        w_chunk = workloads[start:end]
        df_chunk = df[df[spec.workload_col].isin(w_chunk)]

        if n_parts == 1:
            filename = f"{stem}_violinplot{filename_suffix}.png"
            title = f"{title_prefix} – {spec.value_col}"
        else:
            filename = f"{stem}_violinplot{filename_suffix}_part{part_idx + 1:02d}of{n_parts:02d}.png"
            title = f"{title_prefix} – {spec.value_col} (part {part_idx + 1}/{n_parts})"

        out_path = out_dir / filename
        _plot_workload_violinplot(df_chunk, spec=spec, out_path=out_path, title=title)
        out_paths.append(str(out_path))
    return out_paths


def _plot_inter_y_true_heatmap(df: pd.DataFrame, *, out_path: Path) -> str | None:
    """Plot a workload-by-configuration heatmap for `Inter_y_true`.

    Rows represent workloads and columns represent configuration ids. Cell values
    are the sample-level `Inter_y_true` metric.
    """

    required = {"workload_id", "config_id", "Inter_y_true"}
    if not required.issubset(df.columns):
        return None

    df_heat = df[["workload_id", "config_id", "Inter_y_true"]].dropna()
    if df_heat.empty:
        return None

    heatmap_df = (
        df_heat.pivot_table(
            index="workload_id",
            columns="config_id",
            values="Inter_y_true",
            aggfunc="mean",
        )
        .sort_index(axis=0)
        .sort_index(axis=1)
    )
    if heatmap_df.empty:
        return None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    n_workloads, n_configs = heatmap_df.shape
    fig_width = max(16.0, 0.03 * n_configs)
    fig_height = max(4.0, 0.6 * n_workloads)

    plt.figure(figsize=(fig_width, fig_height))
    sns.heatmap(
        heatmap_df,
        cmap="viridis",
        cbar=True,
        robust=True,
        xticklabels=False,
        yticklabels=True,
        square=False,
        linewidths=0.0,
    )
    plt.title("Heatmap: workload x config_id (Inter_y_true)")
    plt.xlabel("config_id")
    plt.ylabel("workload_id")
    plt.tight_layout()
    plt.savefig(_path_for_savefig(out_path), dpi=200)
    plt.close()
    return str(out_path)


def _plot_inter_y_true_clustermap(
    df: pd.DataFrame,
    *,
    out_path: Path,
    cluster_mode: str,
    metric: str,
    method: str,
) -> str | None:
    """Plot a workload-by-configuration clustermap for `Inter_y_true`.

    The clustering mode controls which axes are clustered:
    - `c`: only configuration columns
    - `w`: only workloads
    - `cw`: both workloads and configuration columns
    """

    required = {"workload_id", "config_id", "Inter_y_true"}
    if not required.issubset(df.columns):
        return None

    df_heat = df[["workload_id", "config_id", "Inter_y_true"]].dropna()
    if df_heat.empty:
        return None

    heatmap_df = (
        df_heat.pivot_table(
            index="workload_id",
            columns="config_id",
            values="Inter_y_true",
            aggfunc="mean",
        )
        .sort_index(axis=0)
        .sort_index(axis=1)
    )
    if heatmap_df.empty:
        return None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    n_workloads, n_configs = heatmap_df.shape
    fig_width = max(16.0, 0.03 * n_configs)
    fig_height = max(4.0, 0.6 * n_workloads)
    if cluster_mode == "c":
        row_cluster = False
        col_cluster = True
    elif cluster_mode == "w":
        row_cluster = True
        col_cluster = False
    elif cluster_mode == "cw":
        row_cluster = True
        col_cluster = True
    else:
        raise ValueError(f"Unsupported cluster_mode: {cluster_mode}")

    cg = sns.clustermap(
        heatmap_df,
        cmap="viridis",
        cbar=True,
        robust=True,
        xticklabels=False,
        yticklabels=True,
        row_cluster=row_cluster,
        col_cluster=col_cluster,
        metric=metric,
        method=method,
        linewidths=0.0,
        figsize=(fig_width, fig_height),
    )
    cg.ax_heatmap.set_title(
        f"Clustermap: workload x config_id (Inter_y_true)\ncluster={cluster_mode}, metric={metric}, method={method}"
    )
    cg.ax_heatmap.set_xlabel("config_id")
    cg.ax_heatmap.set_ylabel("workload_id")
    cg.savefig(_path_for_savefig(out_path), dpi=200)
    plt.close(cg.fig)
    return str(out_path)


def _aggregate_metric(df: pd.DataFrame, *, workload_col: str, metric: str) -> pd.DataFrame:
    """Aggregate one analysis metric to workload level.

    For `APE`, the workload-level mean is computed explicitly with
    `mean_absolute_percentage_error(...)`.
    The remaining descriptive statistics still summarize the sample-level
    percentage-error distribution that underlies this mean.
    """

    df_metric = df[[workload_col, metric]].dropna()
    agg = (
        df_metric.groupby(workload_col)[metric]
        .agg(["count", "mean", "median", "std", "min", "max"])
        .reset_index()
        .rename(columns={workload_col: "workload_id"})
    )

    if metric == "APE":
        mape_exact = (
            df.groupby(workload_col)[["y_true", "y_pred"]]
            .apply(
                lambda g: mean_absolute_percentage_error(
                    g["y_true"].to_numpy(dtype=float),
                    g["y_pred"].to_numpy(dtype=float),
                )
            )
            .reset_index(name="mean")
            .rename(columns={workload_col: "workload_id"})
        )
        agg = agg.drop(columns=["mean"]).merge(mape_exact, on="workload_id", how="left")
        agg = agg[["workload_id", "count", "mean", "median", "std", "min", "max"]]

    return agg


def analyze_run_dir(
    *,
    run_dir: Path,
    spec: AnalysisSpec = AnalysisSpec(),
) -> dict[str, Any]:
    """Analyze one pipeline run directory produced by the workflow.

    This function reads `<run_dir>/metrics_per_sample.csv` and writes analysis artefacts under
    `<run_dir>/analysis/`. It also writes an `analysis_summary.json` that enumerates the
    produced artefacts and basic context (workloads, value column).

    Args:
        run_dir: Directory containing `metrics_per_sample.csv` from a single pipeline run.
        spec: Analysis configuration (columns and plot guards).

    Returns:
        A dictionary with paths to generated artefacts (CSV/PNG/JSON) and basic metadata.

    Raises:
        FileNotFoundError: If `<run_dir>/metrics_per_sample.csv` does not exist.
    """
    metrics_path = run_dir / "metrics_per_sample.csv"
    if not metrics_path.exists():
        raise FileNotFoundError(f"Missing {metrics_path}")

    df = load_metrics_per_sample(metrics_path)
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

    heatmap_path = _plot_inter_y_true_heatmap(
        df,
        out_path=run_dir / "figures" / "Inter_y_true_heatmap.png",
    )
    if heatmap_path is not None:
        result["artifacts"]["Inter_y_true_heatmap"] = {
            "heatmap_png": heatmap_path,
        }

    clustermap_specs = [
        ("c", "euclidean", "ward", "Inter_y_true_clustermap_c_e_w.png"),
        ("c", "cityblock", "average", "Inter_y_true_clustermap_c_cb_a.png"),
        ("w", "euclidean", "ward", "Inter_y_true_clustermap_w_e_w.png"),
        ("w", "cityblock", "average", "Inter_y_true_clustermap_w_cb_a.png"),
        ("cw", "euclidean", "ward", "Inter_y_true_clustermap_cw_e_w.png"),
        ("cw", "cityblock", "average", "Inter_y_true_clustermap_cw_cb_a.png"),
    ]
    clustermap_paths: list[dict[str, str]] = []
    for cluster_mode, metric_name, method_name, filename in clustermap_specs:
        clustermap_path = _plot_inter_y_true_clustermap(
            df,
            out_path=run_dir / "figures" / filename,
            cluster_mode=cluster_mode,
            metric=metric_name,
            method=method_name,
        )
        if clustermap_path is not None:
            clustermap_paths.append(
                {
                    "cluster_mode": cluster_mode,
                    "metric": metric_name,
                    "method": method_name,
                    "heatmap_png": clustermap_path,
                }
            )
    if clustermap_paths:
        result["artifacts"]["Inter_y_true_clustermaps"] = clustermap_paths

    for metric in metrics:
        if metric not in df.columns:
            raise KeyError(
                f"Metric '{metric}' not found in metrics dataframe. "
                f"Available columns: {sorted(df.columns)}"
            )

        # Coverage is a bounded/binary indicator at sample-level.
        # Aggregates are typically more meaningful than a violin plot.
        aggregate_only = metric == "covered"

        # Create a temporary spec for this metric to re-use plot helpers.
        spec_m = AnalysisSpec(
            value_col=metric,
            value_cols=None,
            workload_col=spec.workload_col,
            plot_chunk_size=spec.plot_chunk_size,
        )

        # Reduce working set for this metric to keep memory bounded.
        df_metric = df[[spec_m.workload_col, spec_m.value_col]].dropna()

        # Workload-level aggregates (per metric)
        agg = _aggregate_metric(df, workload_col=spec_m.workload_col, metric=spec_m.value_col)
        agg_path = out_dir / f"workload_aggregate_{metric}.csv"
        agg.to_csv(agg_path, index=False)

        metric_result: dict[str, Any] = {
            "aggregate_csv": str(agg_path),
        }

        # Violin plots: chunked to keep readability (stored in `run_dir/figures`).
        if not aggregate_only and not df_metric.empty:
            violinplot_paths = _plot_workload_violinplots_chunked(
                df_metric,
                spec=spec_m,
                out_dir=run_dir / "figures",
                title_prefix="Violin plot per workload",
            )

            if metric == "Inter":
                df_inter_99 = _filter_below_percentile(df_metric, "Inter", percentile=99.0)
                if not df_inter_99.empty:
                    violinplot_paths.extend(
                        _plot_workload_violinplots_chunked(
                            df_inter_99,
                            spec=spec_m,
                            out_dir=run_dir / "figures",
                            title_prefix="Violin plot per workload (<= 99th percentile)",
                            filename_suffix="_99",
                        )
                    )

                if "Inter_y_true" in df.columns:
                    spec_inter_y_true = AnalysisSpec(
                        value_col="Inter_y_true",
                        value_cols=None,
                        workload_col=spec.workload_col,
                        plot_chunk_size=spec.plot_chunk_size,
                    )
                    df_inter_y_true = df[[spec.workload_col, "Inter_y_true"]].dropna()
                    if not df_inter_y_true.empty:
                        violinplot_paths.extend(
                            _plot_workload_violinplots_chunked(
                                df_inter_y_true,
                                spec=spec_inter_y_true,
                                out_dir=run_dir / "figures",
                                title_prefix="Violin plot per workload (normalized by y_true)",
                                filename_stem="Inter",
                                filename_suffix="_y_true",
                            )
                        )

            metric_result["violinplot_pngs"] = violinplot_paths

        result["artifacts"][metric] = metric_result

        # Proactively free memory (important for long notebook runs / limited-RAM VMs).
        del df_metric
        gc.collect()

    summary_path = out_dir / "analysis_summary.json"
    write_json(summary_path, result)
    result["summary_json"] = str(summary_path)
    return result

