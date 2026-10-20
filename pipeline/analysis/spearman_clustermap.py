"""Ward Spearman clustermap plotting shared by RQ notebooks.

Reusable plotting helpers for correlation matrices produced by
``analysis.spearman_workload_correlation``:

- Lesoil-style upper-triangle mask in Ward leaf order
- Single clustermaps (RQ1.3 save/show) and multi-panel grids (RQ1.2)
- Horizontal Lesoil-style correlation + p-value summary tables

Inputs are in-memory square correlation DataFrames. Linkage can be passed
in (to reuse the same Ward tree as group cuts) or is built via
``analysis.rq1_3_performance_groups.build_ward_linkage``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import display
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable
from scipy.cluster.hierarchy import cut_tree, dendrogram, leaves_list

from analysis.config_code_scatter_plots import (
    MODEL_CP_GRID_MODEL_ROWS,
    resolve_split_localized_cp,
)
from analysis.rq1_3_performance_groups import build_ward_linkage
from analysis.spearman_workload_correlation import (
    DEFAULT_METRIC_COLUMNS,
    build_entity_metric_df,
    build_spearman_summary_row,
    build_spearman_summary_table,
    compute_spearman_pairwise_and_matrices,
    drop_incomplete_corr_entities,
    drop_nan_corr_entities_diagonal_first,
    slugify_path_part,
)

METRIC_KIND_LABELS: dict[str, str] = {
    "performance": "Performance",
    "uncertainty": "Inter",
}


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


def _metric_label(metric_kind: str) -> str:
    return METRIC_KIND_LABELS.get(metric_kind, metric_kind)


def heatmap_leaf_order_from_ward_links(links) -> list[int]:
    """Return leaf indices in the same top→bottom order as Ward heatmaps.

    Matches ``_draw_ward_heatmap_panel``: dendrogram ``orientation='left'``
    lists leaves bottom→top, then reverse for heatmap row 0 at the top.
    """

    dendro = dendrogram(links, no_plot=True, color_threshold=0)
    return list(reversed(list(dendro["leaves"])))


def group_spans_in_leaf_order(
    links,
    *,
    n_clusters: int,
    leaf_order: Sequence[int],
) -> list[tuple[int, int]]:
    """Return contiguous ``[start, end)`` spans per Ward group in leaf order.

    ``leaf_order`` must match the plotted row/column order (heatmap row 0 =
    top). Spans are half-open index ranges into that order.
    """

    n_clusters = int(n_clusters)
    n_leaves = len(leaf_order)
    if n_clusters < 1:
        raise ValueError(f"n_clusters must be >= 1, got {n_clusters}")
    if n_clusters > n_leaves:
        raise ValueError(
            f"n_clusters={n_clusters} exceeds n_leaves={n_leaves}"
        )
    if n_leaves < 1:
        return []

    labels = cut_tree(links, n_clusters=n_clusters).reshape(-1)
    ordered_labels = [int(labels[i]) for i in leaf_order]
    spans: list[tuple[int, int]] = []
    start = 0
    for i in range(1, n_leaves):
        if ordered_labels[i] != ordered_labels[start]:
            spans.append((start, i))
            start = i
    spans.append((start, n_leaves))
    return spans


def _pixel_offsets_in_data(ax: Any, *, pixels: float = 1.0) -> tuple[float, float]:
    """Return ``(|dx|, |dy|)`` data units corresponding to ``pixels`` screen px."""

    inv = ax.transData.inverted()
    origin_disp = ax.transData.transform((0.0, 0.0))
    dx = abs(
        inv.transform((origin_disp[0] + pixels, origin_disp[1]))[0]
        - inv.transform(origin_disp)[0]
    )
    dy = abs(
        inv.transform((origin_disp[0], origin_disp[1] + pixels))[1]
        - inv.transform(origin_disp)[1]
    )
    return float(dx), float(dy)


def _draw_group_triangle_brackets(
    ax: Any,
    spans: Sequence[tuple[int, int]],
    *,
    color: str = "black",
    linestyle: str = "-",
    linewidth: float = 1.0,
) -> None:
    """Draw solid L-brackets for each group on the lower-triangle heatmap.

    Seaborn heatmaps place cell ``i`` in ``[i, i+1]`` (center ``i+0.5``), with
    ``xlim=(0, n)``. For a group occupying leaf indices ``[s, e)`` (first
    workload X at ``s``, last Y at ``e-1``):

    - vertical: left edge of X (``x=s``), from top of X (``y=s``) down to
      bottom of Y (``y=e``)
    - horizontal: bottom edge of Y (``y=e``), from right of Y (``x=e``) left to
      left of X (``x=s``)

    Lines that lie on the map's left edge (``s=0``) or bottom edge (``e=n``)
    are inset by ~1 screen pixel so they stay visible inside the axes.
    Together with the diagonal this outlines one lower-triangle per group.
    """

    x_max = float(max(ax.get_xlim()))
    y_max = float(max(ax.get_ylim()))
    n_edge = max(x_max, y_max)
    dx_px, dy_px = _pixel_offsets_in_data(ax, pixels=1.0)

    for start, end in spans:
        if end <= start:
            continue
        # Cell edges in seaborn coordinates: cell i covers [i, i+1].
        left = float(start)  # left edge of X
        top = float(start)  # top edge of X
        right = float(end)  # right edge of Y
        bottom = float(end)  # bottom edge of Y
        # Inset only map-border segments so a 1px stroke stays inside the axes.
        if start == 0:
            left += dx_px
        if float(end) == n_edge or abs(float(end) - n_edge) < 1e-9:
            # ylim is (n, 0); smaller y is visually higher.
            bottom -= dy_px
        # Vertical: diagonal corner of X -> lower-left corner of the block
        ax.plot(
            [left, left],
            [top, bottom],
            color=color,
            linestyle=linestyle,
            linewidth=linewidth,
            solid_capstyle="butt",
            zorder=3,
            clip_on=True,
        )
        # Horizontal: diagonal corner of Y -> lower-left corner of the block
        ax.plot(
            [right, left],
            [bottom, bottom],
            color=color,
            linestyle=linestyle,
            linewidth=linewidth,
            solid_capstyle="butt",
            zorder=3,
            clip_on=True,
        )


def _compute_filtered_spearman_matrices(
    sample_df: pd.DataFrame,
    *,
    system: str,
    run_info: dict[str, Any],
    run_key: str,
    scope_key: str,
    analysis_scope: str,
    analysis_scope_value: str,
    metric_kind: str,
    metric_col: str,
    group_col: str,
    aggregate: bool,
    selected_entities: list[str] | None,
    drop_nan_mode: str,
) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """Return filtered (corr, pvalue) matrices, or None if not plotable."""

    entity_metric_df = build_entity_metric_df(
        sample_df,
        group_col=group_col,
        metric_col=metric_col,
        aggregate=aggregate,
        selected_entities=selected_entities,
    )
    if entity_metric_df.empty:
        print(f"Ueberspringe Spearman ({metric_kind}): leerer Entity-Frame.")
        return None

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

    if drop_nan_mode == "diagonal_first":
        corr_matrix_df, excluded = drop_nan_corr_entities_diagonal_first(corr_matrix_df)
    else:
        corr_matrix_df, excluded = drop_incomplete_corr_entities(corr_matrix_df)

    if excluded:
        print(
            f"Hinweis Spearman ({metric_kind}): "
            f"{len(excluded)} Entities wegen NaN ausgeschlossen: {excluded}"
        )
        kept = [str(e) for e in corr_matrix_df.index.astype(str)]
        if kept:
            pvalue_matrix_df = pvalue_matrix_df.copy()
            pvalue_matrix_df.index = pvalue_matrix_df.index.astype(str)
            pvalue_matrix_df.columns = pvalue_matrix_df.columns.astype(str)
            pvalue_matrix_df = pvalue_matrix_df.loc[kept, kept]
        else:
            pvalue_matrix_df = pd.DataFrame()

    if corr_matrix_df.shape[0] < 2:
        print(
            f"Ueberspringe Spearman-Clustermap ({metric_kind}): "
            f"weniger als 2 Entities (shape={corr_matrix_df.shape})."
        )
        return None
    return corr_matrix_df, pvalue_matrix_df


def _draw_ward_heatmap_panel(
    fig: Any,
    subplot_spec: Any,
    corr_matrix_df: pd.DataFrame,
    *,
    panel_title: str,
    links=None,
    show_yticklabels: bool = True,
    n_clusters: int | None = None,
) -> Any:
    """Draw one Ward dendrogram (left) + masked heatmap; labels optional on right.

    If ``n_clusters`` is set, solid black L-brackets mark each Ward group on
    the lower-triangle heatmap (vertical from the diagonal down, horizontal
    from the diagonal left, each spanning the group size).
    """

    if links is None:
        links = build_ward_linkage(corr_matrix_df)

    # Dendrogram left of the heatmap; workload names (if shown) sit on the right
    # so they do not cover the clustering branches.
    dend_ratio = 0.22 if show_yticklabels else 0.14
    inner = gridspec.GridSpecFromSubplotSpec(
        1,
        2,
        subplot_spec=subplot_spec,
        width_ratios=(dend_ratio, 1.0),
        wspace=0.08 if show_yticklabels else 0.04,
    )
    ax_dend = fig.add_subplot(inner[0, 0])
    ax_heat = fig.add_subplot(inner[0, 1])

    dendro = dendrogram(
        links,
        ax=ax_dend,
        orientation="left",
        no_labels=True,
        color_threshold=0,
        above_threshold_color="0.3",
    )
    ax_dend.set_axis_off()

    # Dendrogram leaves are bottom→top for orientation='left'; heatmap row 0 is top.
    leaf_order = list(reversed(dendro["leaves"]))
    labels = [str(x) for x in corr_matrix_df.index.astype(str)]
    ordered_labels = [labels[i] for i in leaf_order]
    ordered = corr_matrix_df.copy()
    ordered.index = ordered.index.astype(str)
    ordered.columns = ordered.columns.astype(str)
    ordered = ordered.loc[ordered_labels, ordered_labels]
    mask = np.triu(np.ones(ordered.shape, dtype=bool), k=1)

    sns.heatmap(
        ordered,
        ax=ax_heat,
        mask=mask,
        cmap="vlag",
        vmin=-1.0,
        vmax=1.0,
        center=0.0,
        xticklabels=False,
        yticklabels=show_yticklabels,
        cbar=False,
        linewidths=0.0,
    )
    if n_clusters is not None:
        spans = group_spans_in_leaf_order(
            links,
            n_clusters=int(n_clusters),
            leaf_order=leaf_order,
        )
        _draw_group_triangle_brackets(ax_heat, spans)
    ax_heat.set_xlabel("")
    ax_heat.set_ylabel("")
    ax_heat.set_title(panel_title, fontsize=11)
    if show_yticklabels:
        ax_heat.yaxis.tick_right()
        ax_heat.tick_params(axis="y", which="both", length=0, pad=2)
        plt.setp(ax_heat.get_yticklabels(), rotation=0, ha="left")
    else:
        ax_heat.tick_params(axis="y", which="both", length=0, labelleft=False)
        ax_heat.set_yticklabels([])
    return ax_heat


def plot_spearman_clustermap_grid(
    panels: Sequence[Mapping[str, Any]],
    *,
    nrows: int,
    ncols: int,
    context: str | None = None,
    show_yticklabels: bool = True,
    n_clusters: int | None = None,
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
) -> Any:
    """Plot a grid of Ward Spearman heatmaps with one shared colorbar.

    Each ``panels`` entry needs ``corr_matrix_df`` and ``panel_title``.
    Optional ``links`` reuses a precomputed Ward tree. Optional ``n_clusters``
    (per panel or as grid default) draws solid L-brackets per Ward group on
    the lower triangle; omit to leave plots unchanged (e.g. RQ1.2). Empty /
    missing panels leave the cell blank. Per panel: dendrogram left; workload
    names (if ``show_yticklabels``) on the right of the heatmap. X-ticklabels
    are always hidden. Without labels, cells are more compact (for large
    all_workloads matrices).
    """

    if nrows < 1 or ncols < 1:
        raise ValueError(f"Invalid grid shape: nrows={nrows}, ncols={ncols}")
    if len(panels) > nrows * ncols:
        raise ValueError(
            f"Need at most {nrows * ncols} panels, got {len(panels)}"
        )

    if context:
        print(f"Spearman-Clustermaps | {context}")

    max_n = 0
    for panel in panels:
        corr_matrix_df = panel.get("corr_matrix_df")
        if corr_matrix_df is not None and not corr_matrix_df.empty:
            max_n = max(max_n, int(corr_matrix_df.shape[0]))

    if show_yticklabels:
        # Wide cells + large wspace: right-side labels must clear the next dendrogram.
        cell_w = 6.0
        cell_h = 3.8
        fig_w_pad = 2.4
        wspace = 1.05
        hspace = 0.45
        cbar_ratio = 0.05
    else:
        # Compact unlabeled layout; grow slightly with matrix size.
        cell_w = min(5.5, max(3.6, 0.035 * max_n + 3.2))
        cell_h = cell_w
        fig_w_pad = 1.0
        wspace = 0.35
        hspace = 0.35
        cbar_ratio = 0.04

    fig = plt.figure(figsize=(cell_w * ncols + fig_w_pad, cell_h * nrows))
    outer = gridspec.GridSpec(
        nrows,
        ncols + 1,
        figure=fig,
        width_ratios=[1.0] * ncols + [cbar_ratio],
        wspace=wspace,
        hspace=hspace,
    )

    for idx, panel in enumerate(panels):
        row = idx // ncols
        col = idx % ncols
        corr_matrix_df = panel["corr_matrix_df"]
        if corr_matrix_df is None or corr_matrix_df.empty:
            continue
        panel_n_clusters = panel.get("n_clusters", n_clusters)
        _draw_ward_heatmap_panel(
            fig,
            outer[row, col],
            corr_matrix_df,
            panel_title=str(panel.get("panel_title", "")),
            links=panel.get("links"),
            show_yticklabels=show_yticklabels,
            n_clusters=(
                None if panel_n_clusters is None else int(panel_n_clusters)
            ),
        )

    cax = fig.add_subplot(outer[:, -1])
    sm = ScalarMappable(norm=Normalize(vmin=-1.0, vmax=1.0), cmap="vlag")
    sm.set_array([])
    fig.colorbar(sm, cax=cax)
    cax.set_ylabel("Spearman corr", rotation=90)

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(save_path, dpi=dpi, bbox_inches="tight")
        print(f"gespeichert: {save_path}")

    if show:
        plt.show()
    plt.close(fig)
    return fig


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
    """Plot one Ward Spearman clustermap; optionally save to ``save_path``.

    Kept for RQ1.3 single-figure exports (full title + axis labels via
    ``sns.clustermap``).
    """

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
        print(f"gespeichert: {save_path}")

    if show:
        plt.show()
    plt.close(cg.fig)
    return cg


def display_spearman_summary_table(
    rows: list[dict[str, Any]],
    *,
    context: str | None = None,
) -> pd.DataFrame:
    """Build and display one horizontal Spearman summary table."""

    table_df = build_spearman_summary_table(rows)
    if context:
        print(f"Spearman-Summary | {context}")
    display(table_df)
    return table_df


def display_spearman_offdiag_summary(
    *,
    corr_matrix_df: pd.DataFrame,
    pvalue_matrix_df: pd.DataFrame,
    label: str,
    context: str,
    system: str = "",
    target_col: str = "",
    model: str = "",
    cp_method: str = "",
) -> pd.DataFrame:
    """Show one-row horizontal Spearman summary (compat wrapper)."""

    row = build_spearman_summary_row(
        system=system,
        target_col=target_col,
        model=model,
        cp_method=cp_method,
        metric_label=label,
        corr_matrix_df=corr_matrix_df,
        pvalue_matrix_df=pvalue_matrix_df,
    )
    return display_spearman_summary_table([row], context=context)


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
    save_path: Path | None = None,
) -> pd.DataFrame | None:
    """Show Performance|Inter Spearman pair (1x2) plus a 2-row summary table.

    If ``save_path`` is set, the grid PNG is written and the path is printed.
    """

    context = f"{system} | {target_col} | {model} | {cp_method} | {scope_key}"
    panels: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []

    for metric_kind, metric_col in DEFAULT_METRIC_COLUMNS.items():
        result = _compute_filtered_spearman_matrices(
            sample_df,
            system=system,
            run_info=run_info,
            run_key=run_key,
            scope_key=scope_key,
            analysis_scope=analysis_scope,
            analysis_scope_value=analysis_scope_value,
            metric_kind=metric_kind,
            metric_col=metric_col,
            group_col=group_col,
            aggregate=aggregate,
            selected_entities=selected_entities,
            drop_nan_mode="incomplete",
        )
        if result is None:
            continue
        corr_matrix_df, pvalue_matrix_df = result
        label = _metric_label(metric_kind)
        panels.append(
            {
                "corr_matrix_df": corr_matrix_df,
                "panel_title": label,
            }
        )
        summary_rows.append(
            build_spearman_summary_row(
                system=system,
                target_col=target_col,
                model=model,
                cp_method=cp_method,
                metric_label=label,
                corr_matrix_df=corr_matrix_df,
                pvalue_matrix_df=pvalue_matrix_df,
            )
        )

    if not panels:
        print(f"Ueberspringe Spearman-Grid: keine plotbaren Matrizen | {context}")
        return None

    plot_spearman_clustermap_grid(
        panels,
        nrows=1,
        ncols=len(panels),
        context=context,
        save_path=save_path,
        show=True,
    )
    return display_spearman_summary_table(summary_rows, context=context)


def show_spearman_model_cp_grid_from_matrices(
    jobs: Sequence[Mapping[str, Any]],
    *,
    system: str,
    target_col: str,
    metric_label: str = "Inter",
    scope_key: str = "all_workloads",
    show_yticklabels: bool = False,
    save_path: Path | None = None,
    model_rows: Sequence[tuple[str, str]] | None = None,
) -> pd.DataFrame | None:
    """Show a 2x2 Model×CP Spearman grid from precomputed corr/pvalue matrices.

    ``jobs`` entries need ``corr_matrix_df``, ``pvalue_matrix_df``, ``model``,
    ``cp_method``. Panel order matches Lasso/RF × CV+/Split. Useful for large
    all_workloads matrices (typically ``show_yticklabels=False``).
    """

    if not jobs:
        print(
            f"Ueberspringe Model×CP-Spearman-Grid: keine Jobs | "
            f"{system} | {target_col}"
        )
        return None

    rows = list(model_rows or MODEL_CP_GRID_MODEL_ROWS)
    split_method = resolve_split_localized_cp([job["cp_method"] for job in jobs])
    cp_cols = [
        ("cv_plus", "CV+"),
        (split_method, "Split-Localized"),
    ]
    job_by_key = {(str(j["model"]), str(j["cp_method"])): j for j in jobs}

    panels: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    context = f"{system} | {target_col} | {metric_label} | Model×CP | {scope_key}"

    for model_key, model_label in rows:
        for cp_key, cp_label in cp_cols:
            job = job_by_key.get((model_key, cp_key))
            panel_title = f"{model_label} | {cp_label}"
            if job is None:
                panels.append(
                    {"corr_matrix_df": pd.DataFrame(), "panel_title": panel_title}
                )
                continue

            corr_matrix_df = job["corr_matrix_df"]
            pvalue_matrix_df = job["pvalue_matrix_df"]
            if corr_matrix_df is None or corr_matrix_df.empty or corr_matrix_df.shape[0] < 2:
                panels.append(
                    {"corr_matrix_df": pd.DataFrame(), "panel_title": panel_title}
                )
                continue

            n_entities = int(corr_matrix_df.shape[0])
            panels.append(
                {
                    "corr_matrix_df": corr_matrix_df,
                    "panel_title": f"{panel_title} (n={n_entities})",
                }
            )
            summary_rows.append(
                build_spearman_summary_row(
                    system=system,
                    target_col=target_col,
                    model=str(job["model"]),
                    cp_method=str(job["cp_method"]),
                    metric_label=metric_label,
                    corr_matrix_df=corr_matrix_df,
                    pvalue_matrix_df=pvalue_matrix_df,
                )
            )

    plotable = [p for p in panels if not p["corr_matrix_df"].empty]
    if not plotable:
        print(f"Ueberspringe Model×CP-Spearman-Grid: keine Matrizen | {context}")
        return None

    plot_spearman_clustermap_grid(
        panels,
        nrows=2,
        ncols=2,
        context=context,
        show_yticklabels=show_yticklabels,
        save_path=save_path,
        show=True,
    )
    if not summary_rows:
        return None
    return display_spearman_summary_table(summary_rows, context=context)


def show_spearman_uncertainty_model_cp_grid(
    jobs: Sequence[Mapping[str, Any]],
    *,
    system: str,
    target_col: str,
    group_col: str,
    aggregate: bool,
    scope_key: str,
    analysis_scope: str,
    analysis_scope_value: str,
    selected_entities: list[str] | None = None,
    model_rows: Sequence[tuple[str, str]] | None = None,
    show_yticklabels: bool = True,
    save_path: Path | None = None,
) -> pd.DataFrame | None:
    """Show 2x2 Inter Spearman clustermaps (Model×CP) plus a 4-row summary table.

    ``jobs`` entries need ``sample_df``, ``run_info``, ``run_key``, ``model``,
    ``cp_method``. Panel order matches the Model×CP Inter line-plot grid.
    If ``save_path`` is set, the grid PNG is written and the path is printed.
    """

    if not jobs:
        print(
            f"Ueberspringe Inter Model×CP-Spearman-Grid: keine Jobs | "
            f"{system} | {target_col}"
        )
        return None

    metric_kind = "uncertainty"
    metric_col = DEFAULT_METRIC_COLUMNS[metric_kind]
    matrix_jobs: list[dict[str, Any]] = []

    for job in jobs:
        result = _compute_filtered_spearman_matrices(
            job["sample_df"],
            system=system,
            run_info=job["run_info"],
            run_key=str(job["run_key"]),
            scope_key=scope_key,
            analysis_scope=analysis_scope,
            analysis_scope_value=analysis_scope_value,
            metric_kind=metric_kind,
            metric_col=metric_col,
            group_col=group_col,
            aggregate=aggregate,
            selected_entities=(
                list(job["selected_entities"])
                if job.get("selected_entities") is not None
                else selected_entities
            ),
            drop_nan_mode="diagonal_first",
        )
        if result is None:
            continue
        corr_matrix_df, pvalue_matrix_df = result
        matrix_jobs.append(
            {
                "corr_matrix_df": corr_matrix_df,
                "pvalue_matrix_df": pvalue_matrix_df,
                "model": job["model"],
                "cp_method": job["cp_method"],
            }
        )

    return show_spearman_model_cp_grid_from_matrices(
        matrix_jobs,
        system=system,
        target_col=target_col,
        metric_label=_metric_label(metric_kind),
        scope_key=scope_key,
        show_yticklabels=show_yticklabels,
        save_path=save_path,
        model_rows=model_rows,
    )
