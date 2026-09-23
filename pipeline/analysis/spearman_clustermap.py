"""Ward Spearman clustermap plotting shared by RQ notebooks.

Reusable plotting helpers for correlation matrices produced by
``analysis.spearman_workload_correlation``:

- Lesoil-style upper-triangle mask in Ward leaf order
- Generic ``sns.clustermap`` rendering (optional save + show)
- Thin RQ1.3 wrappers for performance / uncertainty figure paths
- Lesoil RQ1-style off-diagonal correlation distribution summaries

Inputs are in-memory square correlation DataFrames. Linkage can be passed
in (to reuse the same Ward tree as group cuts) or is built via
``analysis.rq1_3_performance_groups.build_ward_linkage``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import display
from scipy.cluster.hierarchy import leaves_list

from analysis.rq1_3_performance_groups import build_ward_linkage
from analysis.spearman_workload_correlation import (
    DEFAULT_METRIC_COLUMNS,
    build_entity_metric_df,
    compute_spearman_pairwise_and_matrices,
    drop_incomplete_corr_entities,
    pct_spearman_p_above_threshold,
    slugify_path_part,
    summarize_spearman_corr_distribution,
)


def build_leaf_order_triangle_mask(
    corr_matrix_df: pd.DataFrame,
    links=None,
) -> np.ndarray:
    """Build Lesoil-style upper-triangle mask in Ward leaf order."""

    if links is None:
        links = build_ward_linkage(corr_matrix_df)
    leaf_order = leaves_list(links)
    n_workloads = len(leaf_order)
    clustermap_mask = np.zeros((n_workloads, n_workloads), dtype=bool)

    for i in range(n_workloads):
        for j in range(n_workloads):
            if i < j:
                clustermap_mask[leaf_order[i], leaf_order[j]] = True

    return clustermap_mask


def plot_spearman_clustermap(
    corr_matrix_df: pd.DataFrame,
    *,
    title: str,
    links=None,
    axis_label: str = "workload_id",
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
) -> Any:
    """Plot one Ward Spearman clustermap; optionally save to ``save_path``."""

    if links is None:
        links = build_ward_linkage(corr_matrix_df)
    clustermap_mask = build_leaf_order_triangle_mask(corr_matrix_df, links=links)
    fig_width = max(7.0, 0.55 * corr_matrix_df.shape[1])
    fig_height = max(6.0, 0.55 * corr_matrix_df.shape[0])

    cg = sns.clustermap(
        corr_matrix_df,
        method="ward",
        mask=clustermap_mask,
        cmap="vlag",
        vmin=-1.0,
        vmax=1.0,
        center=0.0,
        annot=False,
        linewidths=0.0,
        figsize=(fig_width, fig_height),
        xticklabels=True,
        yticklabels=True,
    )
    cg.ax_heatmap.set_title(title)
    cg.ax_heatmap.set_xlabel(axis_label)
    cg.ax_heatmap.set_ylabel(axis_label)
    plt.setp(cg.ax_heatmap.get_xticklabels(), rotation=60, ha="right")
    plt.setp(cg.ax_heatmap.get_yticklabels(), rotation=0)

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        cg.savefig(save_path, dpi=dpi, bbox_inches="tight")

    if show:
        plt.show()
    plt.close(cg.fig)
    return cg


def display_spearman_offdiag_summary(
    *,
    corr_matrix_df: pd.DataFrame,
    pvalue_matrix_df: pd.DataFrame,
    label: str,
    context: str,
    p_threshold: float = 0.05,
) -> None:
    """Show Lesoil-style off-diagonal Spearman distribution + bad-p share."""

    corr_summary = summarize_spearman_corr_distribution(corr_matrix_df)
    pct_bad_p = pct_spearman_p_above_threshold(
        pvalue_matrix_df,
        threshold=p_threshold,
    )
    print(f"Spearman-Korrelationsverteilung ({label}, Off-Diagonal) | {context}")
    display(corr_summary.to_frame(name="value"))
    print(f"Anteil p-Werte > {p_threshold:.2f} (bad p): {pct_bad_p:.4f}")


def plot_performance_clustermap(
    *,
    system: str,
    target_col: str,
    scope_key: str,
    corr_matrix_df: pd.DataFrame,
    save_dir: Path,
    links=None,
    show: bool = True,
) -> Path:
    """Plot and save one performance Spearman clustermap (RQ1.3 layout)."""

    save_dir = Path(save_dir)
    figure_path = (
        save_dir
        / (
            f"{slugify_path_part(system)}__{slugify_path_part(target_col)}__"
            f"{slugify_path_part(scope_key)}__performance_clustermap.png"
        )
    )
    plot_spearman_clustermap(
        corr_matrix_df,
        title=(
            f"Spearman-Clustermap (Performance / Ward)\n"
            f"{system} | {target_col} | {scope_key}"
        ),
        links=links,
        axis_label="workload_id",
        save_path=figure_path,
        show=show,
    )
    return figure_path


def plot_uncertainty_clustermap(
    *,
    run_key: str,
    scope_key: str,
    corr_matrix_df: pd.DataFrame,
    save_dir: Path,
    links=None,
    show: bool = True,
) -> Path:
    """Plot and save one uncertainty Spearman clustermap (RQ1.3 layout)."""

    save_dir = Path(save_dir)
    figure_path = (
        save_dir
        / f"{slugify_path_part(run_key)}__{slugify_path_part(scope_key)}__uncertainty_clustermap.png"
    )
    plot_spearman_clustermap(
        corr_matrix_df,
        title=f"Spearman-Clustermap (Uncertainty / Ward)\n{run_key} | {scope_key}",
        links=links,
        axis_label="workload_id",
        save_path=figure_path,
        show=show,
    )
    return figure_path


def show_spearman_clustermaps_for_plot(
    *,
    sample_df: pd.DataFrame,
    run_info: dict[str, Any],
    run_key: str,
    system: str,
    target_col: str,
    model: str,
    cp_method: str,
    group_col: str,
    aggregate: bool,
    scope_key: str,
    analysis_scope: str,
    analysis_scope_value: str,
    selected_entities: list[str] | None = None,
) -> None:
    """Compute and display performance + uncertainty Spearman clustermaps for one plot.

    Entity definition follows the companion line plot: optional aggregation by
    ``group_col`` (ladder means) or raw ``workload_id`` rows / selected subset.
    After each clustermap, prints Lesoil-style off-diagonal correlation
    distribution stats (mean/std/min/Q1/Q2/Q3/max) and the share of p > 0.05.
    """

    for metric_kind, metric_col in DEFAULT_METRIC_COLUMNS.items():
        entity_metric_df = build_entity_metric_df(
            sample_df,
            group_col=group_col,
            metric_col=metric_col,
            aggregate=aggregate,
            selected_entities=selected_entities,
        )
        if entity_metric_df.empty:
            print(f"Ueberspringe Spearman ({metric_kind}): leerer Entity-Frame.")
            continue

        _, corr_matrix_df, pvalue_matrix_df = compute_spearman_pairwise_and_matrices(
            entity_metric_df,
            system=system,
            run_info=run_info,
            run_key=run_key,
            scope_key=scope_key,
            analysis_scope=analysis_scope,
            analysis_scope_value=analysis_scope_value,
            metric_kind=metric_kind,
            metric_col=metric_col,
        )
        corr_matrix_df, excluded = drop_incomplete_corr_entities(corr_matrix_df)
        if excluded:
            print(
                f"Hinweis Spearman ({metric_kind}): "
                f"{len(excluded)} Entities wegen NaN ausgeschlossen: {excluded}"
            )
            kept = [str(e) for e in corr_matrix_df.index.astype(str)]
            if kept:
                pvalue_matrix_df = pvalue_matrix_df.loc[kept, kept].copy()
            else:
                pvalue_matrix_df = pd.DataFrame()
        if corr_matrix_df.shape[0] < 2:
            print(
                f"Ueberspringe Spearman-Clustermap ({metric_kind}): "
                f"weniger als 2 Entities (shape={corr_matrix_df.shape})."
            )
            continue

        label = "Performance" if metric_kind == "performance" else "Uncertainty"
        plot_spearman_clustermap(
            corr_matrix_df,
            title=(
                f"Spearman-Clustermap ({label} / Ward)\n"
                f"{system} | {target_col} | {model} | {cp_method} | {scope_key}"
            ),
            axis_label=group_col,
            save_path=None,
            show=True,
        )

        display_spearman_offdiag_summary(
            corr_matrix_df=corr_matrix_df,
            pvalue_matrix_df=pvalue_matrix_df,
            label=label,
            context=f"{system} | {target_col} | {model} | {cp_method} | {scope_key}",
        )
