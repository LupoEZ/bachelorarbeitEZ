"""Ward Spearman clustermap / fixed-order heatmap plotting for RQ notebooks.

Reusable plotting helpers for correlation matrices produced by
``analysis.spearman_workload_correlation``:

- Lesoil-style upper-triangle mask in Ward leaf order (clustermaps)
- Fixed-order heatmaps without dendrogram reorder (RQ2.1 ladder checks)
- Single all-workload heatmaps in ladder order with triangle brackets (RQ2.1)
- Single clustermaps (RQ1.3 save/show) and multi-panel grids (RQ1.2)
- Optional Inter Model×CP corr-matrix CSV export next to RQ1.2 figures
- Horizontal Lesoil-style correlation + p-value summary tables
- Ladder×Scope (``all`` / ``adj``) summary tables for RQ2.1 Spearman heatmaps,
  including a system-wide ``all_workloads`` / ``Scope=all`` row
- Systematic multi-run Ladder×Scope overview CSV builder for RQ2.1

Inputs are in-memory square correlation DataFrames. Linkage can be passed
in (to reuse the same Ward tree as group cuts) or is built via
``analysis.rq1_3_performance_groups.build_ward_linkage``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import FileLink, display
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable
from mpl_toolkits.axes_grid1.inset_locator import inset_axes
from scipy.cluster.hierarchy import cut_tree, dendrogram, leaves_list

from analysis.config_code_scatter_plots import (
    MODEL_CP_GRID_MODEL_ROWS,
    resolve_split_localized_cp,
)
from analysis.workload_display_names import relabel_square_matrix

LabelFormatter = Callable[[str], str]


def _relabel_plot_panels(
    panels: Sequence[Mapping[str, Any]],
    formatter: LabelFormatter | None,
) -> list[dict[str, Any]]:
    """Copy panels and remap matrix index/columns for plot display only."""

    if formatter is None:
        return [dict(panel) for panel in panels]
    relabeled: list[dict[str, Any]] = []
    for panel in panels:
        plot_panel = dict(panel)
        plot_panel["corr_matrix_df"] = relabel_square_matrix(
            panel.get("corr_matrix_df"),
            formatter,
        )
        relabeled.append(plot_panel)
    return relabeled
from analysis.inter_distribution_plots import label_model_cp_violin_grid_2x2
from analysis.rq1_3_performance_groups import build_ward_linkage
from analysis.spearman_workload_correlation import (
    DEFAULT_METRIC_COLUMNS,
    SPEARMAN_PAIR_SCOPE_ADJ,
    SPEARMAN_PAIR_SCOPE_ALL,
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

# Shared colorbar ylabel for all Spearman clustermap / heatmap figures.
SPEARMAN_COLORBAR_LABEL = "Spearman-Rangkorrelation"
SPEARMAN_LABEL_FONTSIZE = 12.0
# Short colorbars (~40% height) on the right of 2×2 grids.
SPEARMAN_CBAR_SHRINK = 0.40
SPEARMAN_CBAR_FRACTION = 0.046
# Heatmap 2×2 pad (distance to right panels is already good).
SPEARMAN_CBAR_PAD_HEATMAP = 0.12
SPEARMAN_CBAR_PAD_HEATMAP_LABELED = 0.22
# Clustermap 2×2: slightly tighter than heatmaps.
SPEARMAN_CBAR_PAD_CLUSTERMAP = 0.08
SPEARMAN_CBAR_PAD_CLUSTERMAP_LABELED = 0.16
# Vertical anchors for fig.colorbar (y in [0, 1], bottom→top).
SPEARMAN_CBAR_ANCHOR_CENTER = (0.0, 0.5)
SPEARMAN_CBAR_PANCHOR_CENTER = (1.0, 0.5)
# Inset colorbar inside the masked triangle (single plots).
SPEARMAN_CBAR_INSET_WIDTH = "4%"
SPEARMAN_CBAR_INSET_HEIGHT = "25%"
# RQ1.3 singles: slightly taller than the 2×2 short-bar baseline.
SPEARMAN_CBAR_INSET_HEIGHT_RQ13 = "45%"
# Larger borderpad moves the inset further left (away from the right spine).
# RQ2.1 single: further left after prior 5.6→9.5 step (double that delta).
SPEARMAN_CBAR_INSET_BORDERPAD_UPPER = 17.3
SPEARMAN_CBAR_INSET_BORDERPAD_CENTER = 2.5
# RQ1.3 single: slightly above true center (~60% axes height).
SPEARMAN_CBAR_INSET_Y_RQ13 = 0.60
# Per-view style scales (fonts + colorbar footprint, unless noted otherwise).
SPEARMAN_STYLE_SCALE_RQ12_ALL_WORKLOADS = 1.10
SPEARMAN_STYLE_SCALE_RQ21_HEATMAP_GRID = 1.05
SPEARMAN_STYLE_SCALE_RQ21_SINGLE = 1.25
# 2×2 clustermap column gap (no dendrogram): tighter than the legacy layout.
SPEARMAN_CLUSTERMAP_2X2_WSPACE = 0.18
# Labeled 2×2 (RQ1.2 selected workloads): extra column gap for longer display names.
SPEARMAN_CLUSTERMAP_2X2_WSPACE_LABELED = 0.80


def _spearman_corr_mappable() -> ScalarMappable:
    """Shared vlag ScalarMappable for Spearman corr in [-1, 1]."""

    sm = ScalarMappable(norm=Normalize(vmin=-1.0, vmax=1.0), cmap="vlag")
    sm.set_array([])
    return sm


def _parse_inset_height_fraction(height: str | float) -> float:
    """Parse inset height like ``'40%'`` or ``0.4`` to an axes fraction."""

    if isinstance(height, (int, float)):
        return float(height)
    text = str(height).strip()
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    return float(text)


def _scale_percent_size(size: str | float, scale: float) -> str:
    """Scale a percent-like inset size (``'4%'`` / ``0.04``) by ``scale``."""

    return f"{_parse_inset_height_fraction(size) * float(scale) * 100.0:.4g}%"


def _style_spearman_colorbar(cbar: Any, *, fontsize: float) -> None:
    """Apply shared label/tick fonts on a Spearman colorbar.

    Uses both ``set_label`` and direct axis label/tick setters because inset
    colorbars sometimes keep the default label size after ``set_label`` alone.
    """

    size = float(fontsize)
    cbar.set_label(SPEARMAN_COLORBAR_LABEL, rotation=90, fontsize=size, labelpad=10)
    cbar.ax.set_ylabel(
        SPEARMAN_COLORBAR_LABEL,
        fontsize=size,
        rotation=90,
        labelpad=10,
    )
    cbar.ax.tick_params(labelsize=size)
    cbar.ax.yaxis.label.set_fontsize(size)
    cbar.ax.yaxis.label.set_size(size)
    cbar.ax.yaxis.get_offset_text().set_size(size)
    plt.setp(cbar.ax.get_yticklabels(), fontsize=size)


def _add_spearman_colorbar_full_height(
    fig: Any,
    cax: Any,
    *,
    fontsize: float = SPEARMAN_LABEL_FONTSIZE,
) -> Any:
    """Attach a full-height colorbar to a dedicated axes (legacy 1×N grids)."""

    cbar = fig.colorbar(_spearman_corr_mappable(), cax=cax)
    _style_spearman_colorbar(cbar, fontsize=fontsize)
    return cbar


def _add_spearman_colorbar_right_short(
    fig: Any,
    axes: Any,
    *,
    shrink: float = SPEARMAN_CBAR_SHRINK,
    fraction: float = SPEARMAN_CBAR_FRACTION,
    pad: float = SPEARMAN_CBAR_PAD_HEATMAP,
    anchor: tuple[float, float] = SPEARMAN_CBAR_ANCHOR_CENTER,
    panchor: tuple[float, float] = SPEARMAN_CBAR_PANCHOR_CENTER,
    fontsize: float = SPEARMAN_LABEL_FONTSIZE,
    style_scale: float = 1.0,
) -> Any:
    """Attach a short right-side colorbar (~40% height × ``style_scale``).

    Default vertical placement is mid-right (``anchor`` / ``panchor`` y=0.5).
    """

    axes_arr = np.atleast_1d(np.asarray(axes, dtype=object)).ravel()
    ax_list = [ax for ax in axes_arr.tolist() if ax is not None]
    if not ax_list:
        raise ValueError("Need at least one axes for the short Spearman colorbar.")
    scale = float(style_scale)
    cbar = fig.colorbar(
        _spearman_corr_mappable(),
        ax=ax_list,
        fraction=float(fraction) * scale,
        pad=float(pad),
        shrink=float(shrink) * scale,
        anchor=tuple(anchor),
        panchor=tuple(panchor),
    )
    _style_spearman_colorbar(cbar, fontsize=float(fontsize) * scale)
    return cbar


def _add_spearman_colorbar_inset_triangle(
    ax: Any,
    *,
    width: str = SPEARMAN_CBAR_INSET_WIDTH,
    height: str = SPEARMAN_CBAR_INSET_HEIGHT,
    loc: str = "upper right",
    borderpad: float = SPEARMAN_CBAR_INSET_BORDERPAD_UPPER,
    y: float | None = None,
    fontsize: float = SPEARMAN_LABEL_FONTSIZE,
    style_scale: float = 1.0,
) -> Any:
    """Place a colorbar inside the masked triangle region.

    If ``y`` is set (axes fraction, bottom→top), the inset is centered on that
    height at the right. Relative ``width``/``height`` then require a 4-tuple
    ``bbox_to_anchor`` (matplotlib), so a horizontal band around ``y`` is used.
    ``style_scale`` grows width/height; pass the final ``fontsize`` absolutely.
    """

    scale = float(style_scale)
    scaled_width = _scale_percent_size(width, scale)
    scaled_height = _scale_percent_size(height, scale)
    inset_kwargs: dict[str, Any] = {
        "width": scaled_width,
        "height": scaled_height,
        "loc": loc,
        "borderpad": float(borderpad),
    }
    if y is not None:
        # Band of inset height around ``y``; fill it vertically (height=100%).
        h_frac = _parse_inset_height_fraction(scaled_height)
        y0 = float(y) - 0.5 * h_frac
        inset_kwargs["bbox_to_anchor"] = (0.0, y0, 1.0, h_frac)
        inset_kwargs["bbox_transform"] = ax.transAxes
        inset_kwargs["height"] = "100%"
        inset_kwargs["loc"] = "center right"
    cax = inset_axes(ax, **inset_kwargs)
    cbar = ax.figure.colorbar(_spearman_corr_mappable(), cax=cax)
    # ``fontsize`` is absolute (caller applies style_scale); geometry uses scale.
    _style_spearman_colorbar(cbar, fontsize=float(fontsize))
    return cbar


def _apply_model_cp_outer_labels(
    fig: Any,
    axes_2x2: np.ndarray,
    *,
    fontsize: float = SPEARMAN_LABEL_FONTSIZE,
) -> None:
    """Apply KLD-style Model×CP row/column labels to a 2×2 Spearman grid."""

    label_model_cp_violin_grid_2x2(
        axes_2x2,
        fig=fig,
        metric_label=None,
        fontsize=float(fontsize),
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


def _metric_label(metric_kind: str) -> str:
    return METRIC_KIND_LABELS.get(metric_kind, metric_kind)


def heatmap_leaf_order_from_ward_links(links) -> list[int]:
    """Return leaf indices in the same top→bottom order as Ward heatmaps.

    Matches ``_draw_ward_heatmap_panel``: dendrogram ``orientation='left'``
    lists leaves bottom→top, then reverse for heatmap row 0 at the top.
    """

    dendro = dendrogram(links, no_plot=True, color_threshold=0)
    return list(reversed(list(dendro["leaves"])))


# Dual-k Ward overlays: smaller k (coarser) black on top; larger k green under.
N_CLUSTERS_OVERLAY_COLOR_SMALLER_K = "black"
N_CLUSTERS_OVERLAY_COLOR_LARGER_K = "#FF8000"
# Legacy alias: (smaller-k color, larger-k color). Prefer ``n_clusters_overlay_specs``.
N_CLUSTERS_OVERLAY_COLORS: tuple[str, str] = (
    N_CLUSTERS_OVERLAY_COLOR_SMALLER_K,
    N_CLUSTERS_OVERLAY_COLOR_LARGER_K,
)
# Relative stroke width vs. caller base linewidth (green finer cut is thicker).
N_CLUSTERS_OVERLAY_LINEWIDTH_SCALE_SMALLER_K = 1.0
N_CLUSTERS_OVERLAY_LINEWIDTH_SCALE_LARGER_K = 2.0


def normalize_n_clusters_list(
    n_clusters: int | Sequence[int],
) -> list[int]:
    """Normalize ``n_clusters`` to a list of 1–2 distinct positive ints.

    Accepts a single int (backward compatible) or a sequence of length 1 or 2.
    Values must be ``>= 1`` and of different size when two are given.
    """

    if isinstance(n_clusters, (bool, np.bool_)):
        raise TypeError(
            f"n_clusters must be int or sequence of ints, got {type(n_clusters)}"
        )
    if isinstance(n_clusters, (int, np.integer)):
        values = [int(n_clusters)]
    elif isinstance(n_clusters, Sequence) and not isinstance(n_clusters, (str, bytes)):
        values = [int(v) for v in n_clusters]
    else:
        raise TypeError(
            f"n_clusters must be int or sequence of ints, got {type(n_clusters)}"
        )
    if not (1 <= len(values) <= 2):
        raise ValueError(
            f"n_clusters must contain 1 or 2 values, got {len(values)}: {values}"
        )
    if any(v < 1 for v in values):
        raise ValueError(f"n_clusters values must be >= 1, got {values}")
    if len(set(values)) != len(values):
        raise ValueError(
            "n_clusters values must be different sizes when two are given, "
            f"got {values}"
        )
    return values


def n_clusters_overlay_specs(
    n_clusters: int | Sequence[int],
) -> list[dict[str, Any]]:
    """Return draw specs ``{k, color, zorder, linewidth_scale}`` for overlays.

    With one ``k``: black. With two: the larger ``k`` (finer cut) is green at
    lower z-order with a thicker stroke; the smaller ``k`` (coarser cut) is
    black at higher z-order so it stays visible on top. Specs are ordered for
    drawing (ascending z-order). ``linewidth_scale`` multiplies the caller's
    base linewidth.
    """

    values = normalize_n_clusters_list(n_clusters)
    if len(values) == 1:
        return [
            {
                "k": values[0],
                "color": N_CLUSTERS_OVERLAY_COLOR_SMALLER_K,
                "zorder": 5,
                "linewidth_scale": N_CLUSTERS_OVERLAY_LINEWIDTH_SCALE_SMALLER_K,
            }
        ]
    k_small, k_large = sorted(values)
    return [
        {
            "k": k_large,
            "color": N_CLUSTERS_OVERLAY_COLOR_LARGER_K,
            "zorder": 3,
            "linewidth_scale": N_CLUSTERS_OVERLAY_LINEWIDTH_SCALE_LARGER_K,
        },
        {
            "k": k_small,
            "color": N_CLUSTERS_OVERLAY_COLOR_SMALLER_K,
            "zorder": 5,
            "linewidth_scale": N_CLUSTERS_OVERLAY_LINEWIDTH_SCALE_SMALLER_K,
        },
    ]


def format_n_clusters_slug(n_clusters: int | Sequence[int]) -> str:
    """Filename slug for one or two k values, e.g. ``k8`` or ``k4_k8``."""

    return "_".join(f"k{k}" for k in normalize_n_clusters_list(n_clusters))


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
    zorder: float = 3,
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
            zorder=zorder,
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
            zorder=zorder,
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


def reorder_corr_matrix(
    corr_matrix_df: pd.DataFrame,
    entity_order: Sequence[Any],
    *,
    include_remainder: bool = True,
) -> pd.DataFrame:
    """Return a square corr matrix reindexed to ``entity_order`` (str labels).

    With ``include_remainder=True`` (default), labels present in the matrix but
    missing from ``entity_order`` are appended sorted at the end so no
    row/column is dropped silently. With ``False``, only labels listed in
    ``entity_order`` are kept (used for ladder-restricted Spearman heatmaps).
    """

    ordered = corr_matrix_df.copy()
    ordered.index = ordered.index.astype(str)
    ordered.columns = ordered.columns.astype(str)
    matrix_labels = set(ordered.index.tolist())
    preferred = [str(label) for label in entity_order if str(label) in matrix_labels]
    if include_remainder:
        remainder = sorted(matrix_labels.difference(preferred))
        final_order = preferred + remainder
    else:
        final_order = preferred
    if len(final_order) < 2:
        raise ValueError(
            f"Need at least 2 entities after reorder, got {len(final_order)}."
        )
    return ordered.loc[final_order, final_order]


def _draw_fixed_order_heatmap_panel(
    fig: Any,
    subplot_spec: Any,
    corr_matrix_df: pd.DataFrame,
    *,
    panel_title: str,
    show_yticklabels: bool = True,
    tick_fontsize: float = SPEARMAN_LABEL_FONTSIZE,
) -> Any:
    """Draw one masked Spearman heatmap in the matrix's existing row/column order.

    No dendrogram and no Ward reorder — intended for ladder checks with a
    fixed ``workload_id`` sequence. With labels, reserve a right gutter inside
    the cell (same idea as the Ward panel's right-side tick space) so names do
    not collide with the next panel or the shared colorbar.
    """

    ordered = corr_matrix_df.copy()
    ordered.index = ordered.index.astype(str)
    ordered.columns = ordered.columns.astype(str)
    mask = np.triu(np.ones(ordered.shape, dtype=bool), k=1)

    if show_yticklabels:
        # Heatmap left, empty gutter right for tick labels (mirrors Ward layout).
        inner = gridspec.GridSpecFromSubplotSpec(
            1,
            2,
            subplot_spec=subplot_spec,
            width_ratios=(1.0, 0.55),
            wspace=0.05,
        )
        ax_heat = fig.add_subplot(inner[0, 0])
        ax_gutter = fig.add_subplot(inner[0, 1])
        ax_gutter.set_axis_off()
    else:
        ax_heat = fig.add_subplot(subplot_spec)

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
        square=True,
    )
    ax_heat.set_xlabel("")
    ax_heat.set_ylabel("")
    if panel_title:
        ax_heat.set_title(panel_title, fontsize=11)
    if show_yticklabels:
        ax_heat.yaxis.tick_right()
        ax_heat.tick_params(axis="y", which="both", length=0, pad=2)
        plt.setp(
            ax_heat.get_yticklabels(),
            rotation=0,
            ha="left",
            fontsize=float(tick_fontsize),
        )
    else:
        ax_heat.tick_params(axis="y", which="both", length=0, labelleft=False)
        ax_heat.set_yticklabels([])
    return ax_heat


def plot_spearman_heatmap_with_group_spans(
    corr_matrix_df: pd.DataFrame,
    *,
    title: str = "",
    group_spans: Sequence[tuple[int, int]] | None = None,
    show_yticklabels: bool = True,
    group_linewidth: float = 4.0,
    draw_group_spans: bool = True,
    style_scale: float = 1.0,
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
) -> Any:
    """Plot one fixed-order Spearman heatmap (Lesoil upper-triangle mask).

    ``corr_matrix_df`` must already be in the desired row/column order.
    Optional ``group_spans`` draw L-brackets on the lower triangle
    (``draw_group_spans=True``), matching RQ1.3 Ward group outlines but for
    fixed ladder blocks. Right-side workload labels get a dedicated gutter.
    The colorbar is inset (~1/4 height) in the masked upper-right triangle.
    """

    if corr_matrix_df.empty or corr_matrix_df.shape[0] < 2:
        raise ValueError(
            f"Need at least 2x2 corr matrix, got shape={corr_matrix_df.shape}."
        )

    ordered = corr_matrix_df.copy()
    ordered.index = ordered.index.astype(str)
    ordered.columns = ordered.columns.astype(str)
    n = int(ordered.shape[0])
    mask = np.triu(np.ones(ordered.shape, dtype=bool), k=1)

    max_label_len = (
        max((len(str(label)) for label in ordered.index), default=0)
        if show_yticklabels
        else 0
    )
    # Optional right gutter for long workload ids (colorbar sits inset in-plot).
    label_gutter_ratio = 0.25
    label_extra = min(4.0, 0.12 * max(max_label_len - 10, 0)) if show_yticklabels else 0.0
    fig_w = max(10.0, 0.24 * n + 5.0 + label_extra)
    fig_h = max(7.0, 0.22 * n + 3.5)
    fig = plt.figure(figsize=(fig_w, fig_h))

    if show_yticklabels:
        outer = gridspec.GridSpec(
            1,
            2,
            figure=fig,
            width_ratios=[1.0, label_gutter_ratio],
            wspace=0.08,
        )
        ax = fig.add_subplot(outer[0, 0])
        ax_gutter = fig.add_subplot(outer[0, 1])
        ax_gutter.set_axis_off()
    else:
        ax = fig.add_subplot(111)

    sns.heatmap(
        ordered,
        ax=ax,
        mask=mask,
        cmap="vlag",
        vmin=-1.0,
        vmax=1.0,
        center=0.0,
        xticklabels=False,
        yticklabels=show_yticklabels,
        cbar=False,
        linewidths=0.0,
        square=True,
    )
    ax.set_xlabel("")
    ax.set_ylabel("")
    if title:
        ax.set_title(title, fontsize=12)
    if show_yticklabels:
        ax.yaxis.tick_right()
        ax.tick_params(axis="y", which="both", length=0, pad=4)
        plt.setp(ax.get_yticklabels(), rotation=0, ha="left")
    else:
        ax.tick_params(axis="y", which="both", length=0, labelleft=False)
        ax.set_yticklabels([])

    if draw_group_spans and group_spans:
        # Same L-brackets as RQ1.3 Ward panels; spans come from ladder order.
        _draw_group_triangle_brackets(
            ax, group_spans, linewidth=group_linewidth
        )
    # Large all-workload figures make a flat 12→15pt bump invisible; scale with
    # figure height, then apply the view ``style_scale`` (e.g. +25% for RQ2.1).
    fig_h_in = float(fig.get_size_inches()[1])
    base_fontsize = max(SPEARMAN_LABEL_FONTSIZE, min(24.0, 1.05 * fig_h_in))
    label_fontsize = base_fontsize * float(style_scale)
    _add_spearman_colorbar_inset_triangle(
        ax,
        # ~30% of the previous 7% inset width; height/fonts unchanged.
        width="2.1%",
        loc="upper right",
        borderpad=SPEARMAN_CBAR_INSET_BORDERPAD_UPPER,
        fontsize=label_fontsize,
        style_scale=style_scale,
    )

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(save_path, dpi=dpi, bbox_inches="tight")
        print(f"gespeichert: {save_path}")
    if show:
        plt.show()
    plt.close(fig)
    return fig


def _normalize_ladder_membership(
    workload_to_ladder: Mapping[str, str | Sequence[str]],
) -> dict[str, tuple[str, ...]]:
    """Normalize ladder membership values to sorted unique tuples."""

    membership: dict[str, tuple[str, ...]] = {}
    for workload_id, ladders in workload_to_ladder.items():
        if isinstance(ladders, str):
            ladder_tuple = (str(ladders),)
        else:
            ladder_tuple = tuple(sorted({str(value) for value in ladders}))
        if not ladder_tuple:
            raise ValueError(f"Empty ladder membership for workload={workload_id!r}.")
        membership[str(workload_id)] = ladder_tuple
    return membership


SPEARMAN_SUMMARY_LADDER_ALL_WORKLOADS = "all_workloads"
_SPEARMAN_LADDER_SUMMARY_DROP_META_COLS = (
    "System",
    "Target",
    "ML-Modell",
    "CP-Method",
)


def build_spearman_ladder_scope_summary_table(
    *,
    corr_matrix_df: pd.DataFrame,
    pvalue_matrix_df: pd.DataFrame,
    workload_to_ladder: Mapping[str, str | Sequence[str]],
    system: str,
    target_col: str,
    model: str,
    cp_method: str,
    metric_label: str = "Inter",
    drop_combo_meta: bool = True,
) -> pd.DataFrame:
    """Build Ladder×Scope (``all``/``adj``) Spearman summary rows for one combo.

    Starts with one system-wide ``Workload-Ladder=all_workloads`` /
    ``Scope=all`` row over the full matrix (KLD-analogue), then two rows per
    ladder. Multi-ladder workloads are included in every member-ladder
    submatrix. Neighbor order within a ladder is sorted ``workload_id``.

    When ``drop_combo_meta`` is True (plot display default), drops ``System`` /
    ``Target`` / ``ML-Modell`` / ``CP-Method`` (already printed in context).
    Set ``False`` for systematic overview CSVs that keep the combo columns.
    """

    membership = _normalize_ladder_membership(workload_to_ladder)
    ordered_corr = corr_matrix_df.copy()
    ordered_corr.index = ordered_corr.index.astype(str)
    ordered_corr.columns = ordered_corr.columns.astype(str)
    ordered_p = pvalue_matrix_df.copy()
    ordered_p.index = ordered_p.index.astype(str)
    ordered_p.columns = ordered_p.columns.astype(str)

    ladders = sorted(
        {
            ladder
            for workload_id in ordered_corr.index.tolist()
            for ladder in membership.get(str(workload_id), ())
        }
    )
    rows: list[dict[str, Any]] = []

    # System-wide full matrix (Scope=all only), analogous to KLD all_workloads.
    if ordered_corr.shape[0] >= 2:
        system_row = build_spearman_summary_row(
            system=system,
            target_col=target_col,
            model=model,
            cp_method=cp_method,
            metric_label=metric_label,
            corr_matrix_df=ordered_corr,
            pvalue_matrix_df=ordered_p,
            scope=SPEARMAN_PAIR_SCOPE_ALL,
        )
        system_row["Workload-Ladder"] = SPEARMAN_SUMMARY_LADDER_ALL_WORKLOADS
        rows.append(system_row)

    for ladder in ladders:
        members = sorted(
            str(workload_id)
            for workload_id in ordered_corr.index.tolist()
            if ladder in membership.get(str(workload_id), ())
        )
        if len(members) < 2:
            print(
                f"Ueberspringe Spearman-Ladder-Summary | {system} | {target_col} | "
                f"{model} | {cp_method} | {ladder}: <2 Workloads in Matrix."
            )
            continue
        ladder_corr = ordered_corr.loc[members, members]
        ladder_p = ordered_p.loc[members, members]
        for scope in (SPEARMAN_PAIR_SCOPE_ALL, SPEARMAN_PAIR_SCOPE_ADJ):
            row = build_spearman_summary_row(
                system=system,
                target_col=target_col,
                model=model,
                cp_method=cp_method,
                metric_label=metric_label,
                corr_matrix_df=ladder_corr,
                pvalue_matrix_df=ladder_p,
                scope=scope,
            )
            row["Workload-Ladder"] = ladder
            rows.append(row)

    table_df = build_spearman_summary_table(rows)
    if table_df.empty:
        return table_df

    if drop_combo_meta:
        drop_meta = [
            col
            for col in _SPEARMAN_LADDER_SUMMARY_DROP_META_COLS
            if col in table_df.columns
        ]
        if drop_meta:
            table_df = table_df.drop(columns=drop_meta)
        preferred = ["Metrik", "Workload-Ladder", "Scope"]
    else:
        preferred = [
            "System",
            "Target",
            "ML-Modell",
            "CP-Method",
            "Metrik",
            "Workload-Ladder",
            "Scope",
        ]

    ordered_cols = [c for c in preferred if c in table_df.columns]
    remaining = [c for c in table_df.columns if c not in ordered_cols]
    scope_order = {SPEARMAN_PAIR_SCOPE_ALL: 0, SPEARMAN_PAIR_SCOPE_ADJ: 1}
    table_df = table_df.assign(
        _ladder_order=table_df["Workload-Ladder"].map(
            lambda value: 0 if str(value) == SPEARMAN_SUMMARY_LADDER_ALL_WORKLOADS else 1
        ),
        _scope_order=table_df["Scope"].map(scope_order).fillna(99),
    )
    sort_cols = (
        ["System", "Target", "ML-Modell", "CP-Method", "_ladder_order", "Workload-Ladder", "_scope_order"]
        if not drop_combo_meta
        and all(col in table_df.columns for col in ("System", "Target", "ML-Modell", "CP-Method"))
        else ["_ladder_order", "Workload-Ladder", "_scope_order"]
    )
    table_df = (
        table_df.sort_values(sort_cols)
        .drop(columns=["_ladder_order", "_scope_order"])
        .loc[:, ordered_cols + remaining]
        .reset_index(drop=True)
    )
    return table_df


def summarize_spearman_matrices_by_ladder(
    *,
    spearman_output_dir: Path,
    workload_to_ladder_by_system: Mapping[str, Mapping[str, str | Sequence[str]]],
    systems: Sequence[str] | None = None,
    runs_summary_df: pd.DataFrame | None = None,
    save_path: Path | None = None,
) -> pd.DataFrame:
    """Build systematic Inter Spearman Ladder×Scope summary from RQ1.3 matrices.

    Loads persisted ``all_workloads`` / uncertainty corr+pvalue matrices under
    ``spearman_output_dir`` (same artifacts as RQ1.3). One block per
    ``system × target × model × cp``: ``all_workloads`` / ``Scope=all`` plus
    per-ladder ``Scope=all`` / ``Scope=adj``.

    If ``runs_summary_df`` is given, only those ``run_key`` values are used
    (filtered to ``systems``). Otherwise all uncertainty/all_workloads rows
    from ``scope_summary.csv`` are used.
    """

    from analysis.uncertainty_ladder_overlap import (
        ALL_WORKLOADS_SCOPE,
        UNCERTAINTY_METRIC_KIND,
        ensure_rq1_3_spearman_artifacts_available,
        load_saved_corr_matrix,
        load_saved_pvalue_matrix,
    )

    spearman_output_dir = Path(spearman_output_dir)
    ensure_rq1_3_spearman_artifacts_available(spearman_output_dir)
    matrices_dir = spearman_output_dir / "matrices"
    scope_summary_df = pd.read_csv(spearman_output_dir / "scope_summary.csv")

    jobs_df = scope_summary_df.loc[
        (scope_summary_df["metric_kind"].astype(str) == UNCERTAINTY_METRIC_KIND)
        & (scope_summary_df["scope_key"].astype(str) == ALL_WORKLOADS_SCOPE)
    ].copy()
    if systems is not None:
        allowed = {str(system) for system in systems}
        jobs_df = jobs_df.loc[jobs_df["system"].astype(str).isin(allowed)].copy()
    if runs_summary_df is not None:
        allowed_keys = set(runs_summary_df["run_key"].astype(str).tolist())
        jobs_df = jobs_df.loc[jobs_df["run_key"].astype(str).isin(allowed_keys)].copy()
    if jobs_df.empty:
        raise ValueError(
            "No persisted RQ1.3 uncertainty/all_workloads Spearman jobs found "
            f"for systems={None if systems is None else sorted(systems)}."
        )

    jobs_df = jobs_df.sort_values(
        ["system", "target_col", "model", "cp_method"]
    ).reset_index(drop=True)

    frames: list[pd.DataFrame] = []
    for row in jobs_df.itertuples(index=False):
        system = str(row.system)
        run_key = str(row.run_key)
        if system not in workload_to_ladder_by_system:
            raise ValueError(
                f"No workload→ladder map provided for system '{system}'."
            )
        try:
            corr_matrix_df = load_saved_corr_matrix(
                matrices_dir=matrices_dir,
                run_key=run_key,
                scope_key=ALL_WORKLOADS_SCOPE,
                metric_kind=UNCERTAINTY_METRIC_KIND,
                allow_nan=False,
            )
            pvalue_matrix_df = load_saved_pvalue_matrix(
                matrices_dir=matrices_dir,
                run_key=run_key,
                scope_key=ALL_WORKLOADS_SCOPE,
                metric_kind=UNCERTAINTY_METRIC_KIND,
                allow_nan=True,
            )
        except (FileNotFoundError, ValueError) as exc:
            print(
                f"Ueberspringe Spearman-Summary | {system} | {row.target_col} | "
                f"{row.model} | {row.cp_method}: {exc}"
            )
            continue

        if corr_matrix_df.shape[0] < 2:
            print(
                f"Ueberspringe Spearman-Summary | {system} | {row.target_col} | "
                f"{row.model} | {row.cp_method}: Matrix zu klein."
            )
            continue

        # Align p-value matrix to corr labels (persisted shapes should match).
        pvalue_matrix_df = pvalue_matrix_df.reindex(
            index=corr_matrix_df.index.astype(str),
            columns=corr_matrix_df.columns.astype(str),
        )
        combo_summary_df = build_spearman_ladder_scope_summary_table(
            corr_matrix_df=corr_matrix_df,
            pvalue_matrix_df=pvalue_matrix_df,
            workload_to_ladder=workload_to_ladder_by_system[system],
            system=system,
            target_col=str(row.target_col),
            model=str(row.model),
            cp_method=str(row.cp_method),
            metric_label=_metric_label("uncertainty"),
            drop_combo_meta=False,
        )
        if not combo_summary_df.empty:
            frames.append(combo_summary_df)

    summary_df = (
        pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    )
    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        summary_df.to_csv(save_path, index=False)
    return summary_df


def _draw_ward_heatmap_panel(
    fig: Any,
    subplot_spec: Any,
    corr_matrix_df: pd.DataFrame,
    *,
    panel_title: str,
    links=None,
    show_yticklabels: bool = True,
    show_dendrogram: bool = True,
    n_clusters: int | Sequence[int] | None = None,
) -> Any:
    """Draw one Ward-ordered masked heatmap; optional dendrogram on the left.

    With ``show_dendrogram=True`` (default), a left dendrogram mirrors the
    historical clustermap layout (RQ1.3 single plots). With ``False``, only the
    heatmap is drawn, still in the same Ward leaf order (RQ1.2 Model×CP grids).

    If ``n_clusters`` is set (int or sequence of 1–2 ints), L-brackets mark
    each Ward group on the lower-triangle heatmap. With two cuts, the larger
    ``k`` is green with a thicker stroke (under) and the smaller ``k`` is
    black (on top).
    """

    if links is None:
        links = build_ward_linkage(corr_matrix_df)

    if show_dendrogram:
        # Dendrogram left of the heatmap; workload names (if shown) sit on the
        # right so they do not cover the clustering branches.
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
        # Dendrogram leaves are bottom→top for orientation='left'; heatmap
        # row 0 is top.
        leaf_order = list(reversed(dendro["leaves"]))
    else:
        ax_heat = fig.add_subplot(subplot_spec)
        leaf_order = heatmap_leaf_order_from_ward_links(links)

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
        square=True,
    )
    if n_clusters is not None:
        # Larger k (green, thicker) under; smaller k (black) on top.
        bracket_base_linewidth = 1.0
        for spec in n_clusters_overlay_specs(n_clusters):
            spans = group_spans_in_leaf_order(
                links,
                n_clusters=int(spec["k"]),
                leaf_order=leaf_order,
            )
            _draw_group_triangle_brackets(
                ax_heat,
                spans,
                color=str(spec["color"]),
                linewidth=bracket_base_linewidth
                * float(spec.get("linewidth_scale", 1.0)),
                zorder=float(spec["zorder"]),
            )
    ax_heat.set_xlabel("")
    ax_heat.set_ylabel("")
    if panel_title:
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
    show_dendrogram: bool = True,
    model_cp_outer_labels: bool = False,
    style_scale: float = 1.0,
    n_clusters: int | Sequence[int] | None = None,
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
) -> Any:
    """Plot a grid of Ward Spearman heatmaps with one shared colorbar.

    Each ``panels`` entry needs ``corr_matrix_df`` and optional ``panel_title``.
    Optional ``links`` reuses a precomputed Ward tree. Optional ``n_clusters``
    (int or 1–2 distinct ints; per panel or as grid default) draws solid
    L-brackets per Ward group on the lower triangle (larger ``k`` green,
    thicker, under; smaller ``k`` black on top); omit to leave plots unchanged
    (e.g. RQ1.2). Empty / missing panels leave the cell blank. Per panel:
    optional dendrogram left (``show_dendrogram``); workload names (if
    ``show_yticklabels``) on the right of the heatmap. X-ticklabels are always
    hidden. Without labels, cells are more compact (for large all_workloads
    matrices).

    With ``model_cp_outer_labels=True`` (2×2 only), per-panel titles are
    suppressed and KLD-style Model×CP row/column labels are drawn instead.
    Prefer ``show_dendrogram=False`` in that mode so left row labels clear the
    panels.

    Colorbar: 2×2 uses a short (~40%) mid-right bar; 1×1 insets into the
    masked upper triangle; other shapes keep a full-height right bar.
    """

    if nrows < 1 or ncols < 1:
        raise ValueError(f"Invalid grid shape: nrows={nrows}, ncols={ncols}")
    if len(panels) > nrows * ncols:
        raise ValueError(
            f"Need at most {nrows * ncols} panels, got {len(panels)}"
        )
    if model_cp_outer_labels and (nrows, ncols) != (2, 2):
        raise ValueError(
            "model_cp_outer_labels requires a 2x2 grid, "
            f"got nrows={nrows}, ncols={ncols}"
        )

    if context:
        print(f"Spearman-Clustermaps | {context}")

    is_2x2 = (nrows, ncols) == (2, 2)
    is_single = (nrows, ncols) == (1, 1)
    use_full_height_cbar = not is_2x2 and not is_single

    max_n = 0
    for panel in panels:
        corr_matrix_df = panel.get("corr_matrix_df")
        if corr_matrix_df is not None and not corr_matrix_df.empty:
            max_n = max(max_n, int(corr_matrix_df.shape[0]))

    if show_yticklabels:
        # Wide cells + large wspace: right-side labels must clear the next panel
        # (esp. when the next cell still draws a dendrogram).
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
        # Extra left pad when Model×CP row labels sit outside the axes.
        fig_w_pad = 1.6 if model_cp_outer_labels else 1.0
        wspace = 0.35
        hspace = 0.45 if model_cp_outer_labels else 0.35
        cbar_ratio = 0.04
    if is_2x2:
        # No dendrogram in Model×CP grids: tighten the middle column gap.
        wspace = (
            SPEARMAN_CLUSTERMAP_2X2_WSPACE_LABELED
            if show_yticklabels
            else SPEARMAN_CLUSTERMAP_2X2_WSPACE
        )

    fig = plt.figure(figsize=(cell_w * ncols + fig_w_pad, cell_h * nrows))
    if use_full_height_cbar:
        outer = gridspec.GridSpec(
            nrows,
            ncols + 1,
            figure=fig,
            width_ratios=[1.0] * ncols + [cbar_ratio],
            wspace=wspace,
            hspace=hspace,
        )
    else:
        outer = gridspec.GridSpec(
            nrows,
            ncols,
            figure=fig,
            width_ratios=[1.0] * ncols,
            wspace=wspace,
            hspace=hspace,
        )

    collect_axes = model_cp_outer_labels or is_2x2 or is_single
    axes_grid: np.ndarray | None = (
        np.empty((nrows, ncols), dtype=object) if collect_axes else None
    )
    heat_axes: list[Any] = []
    for idx, panel in enumerate(panels):
        row = idx // ncols
        col = idx % ncols
        corr_matrix_df = panel["corr_matrix_df"]
        panel_title = (
            ""
            if model_cp_outer_labels
            else str(panel.get("panel_title", ""))
        )
        if corr_matrix_df is None or corr_matrix_df.empty:
            if axes_grid is not None:
                ax_empty = fig.add_subplot(outer[row, col])
                ax_empty.set_axis_off()
                axes_grid[row, col] = ax_empty
            continue
        panel_n_clusters = panel.get("n_clusters", n_clusters)
        ax_heat = _draw_ward_heatmap_panel(
            fig,
            outer[row, col],
            corr_matrix_df,
            panel_title=panel_title,
            links=panel.get("links"),
            show_yticklabels=show_yticklabels,
            show_dendrogram=show_dendrogram,
            n_clusters=panel_n_clusters,
        )
        heat_axes.append(ax_heat)
        if axes_grid is not None:
            axes_grid[row, col] = ax_heat

    label_fontsize = SPEARMAN_LABEL_FONTSIZE * float(style_scale)
    if model_cp_outer_labels and axes_grid is not None:
        _apply_model_cp_outer_labels(fig, axes_grid, fontsize=label_fontsize)

    if is_2x2:
        if heat_axes:
            _add_spearman_colorbar_right_short(
                fig,
                heat_axes,
                pad=(
                    SPEARMAN_CBAR_PAD_CLUSTERMAP_LABELED
                    if show_yticklabels
                    else SPEARMAN_CBAR_PAD_CLUSTERMAP
                ),
                fontsize=SPEARMAN_LABEL_FONTSIZE,
                style_scale=style_scale,
            )
    elif is_single:
        if heat_axes:
            # Slightly above center (~60%); height a bit above the 2×2 baseline.
            _add_spearman_colorbar_inset_triangle(
                heat_axes[0],
                height=SPEARMAN_CBAR_INSET_HEIGHT_RQ13,
                loc="center right",
                borderpad=SPEARMAN_CBAR_INSET_BORDERPAD_CENTER,
                y=SPEARMAN_CBAR_INSET_Y_RQ13,
                fontsize=SPEARMAN_LABEL_FONTSIZE,
                style_scale=1.0,
            )
    else:
        cax = fig.add_subplot(outer[:, -1])
        _add_spearman_colorbar_full_height(fig, cax, fontsize=label_fontsize)

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(save_path, dpi=dpi, bbox_inches="tight")
        print(f"gespeichert: {save_path}")

    if show:
        plt.show()
    plt.close(fig)
    return fig


def plot_spearman_heatmap_grid(
    panels: Sequence[Mapping[str, Any]],
    *,
    nrows: int,
    ncols: int,
    context: str | None = None,
    show_yticklabels: bool = True,
    model_cp_outer_labels: bool = False,
    style_scale: float = 1.0,
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
) -> Any:
    """Plot a grid of Spearman heatmaps in fixed matrix order (no Ward reorder).

    Each ``panels`` entry needs ``corr_matrix_df`` and optional ``panel_title``.
    Matrices should already be reindexed to the desired entity order. Empty /
    missing panels leave the cell blank. X-ticklabels always hidden.

    With ``model_cp_outer_labels=True`` (2×2 only), per-panel titles are
    suppressed and KLD-style Model×CP row/column labels are drawn instead.

    Colorbar: 2×2 uses a short (~40%) mid-right bar; 1×1 insets into the
    masked upper triangle; other shapes keep a full-height right bar.
    """

    if nrows < 1 or ncols < 1:
        raise ValueError(f"Invalid grid shape: nrows={nrows}, ncols={ncols}")
    if len(panels) > nrows * ncols:
        raise ValueError(
            f"Need at most {nrows * ncols} panels, got {len(panels)}"
        )
    if model_cp_outer_labels and (nrows, ncols) != (2, 2):
        raise ValueError(
            "model_cp_outer_labels requires a 2x2 grid, "
            f"got nrows={nrows}, ncols={ncols}"
        )

    if context:
        print(f"Spearman-Heatmaps (feste Reihenfolge) | {context}")

    is_2x2 = (nrows, ncols) == (2, 2)
    is_single = (nrows, ncols) == (1, 1)
    use_full_height_cbar = not is_2x2 and not is_single

    max_n = 0
    max_label_len = 0
    for panel in panels:
        corr_matrix_df = panel.get("corr_matrix_df")
        if corr_matrix_df is not None and not corr_matrix_df.empty:
            max_n = max(max_n, int(corr_matrix_df.shape[0]))
            if show_yticklabels:
                max_label_len = max(
                    max_label_len,
                    max((len(str(label)) for label in corr_matrix_df.index), default=0),
                )

    if show_yticklabels:
        # Match labeled Ward-grid footprint; grow slightly with long workload ids.
        label_extra = min(2.5, 0.08 * max(max_label_len - 12, 0))
        cell_w = 6.0 + label_extra
        cell_h = 3.8
        fig_w_pad = 2.8
        # Gutters inside panels hold labels; keep moderate outer gaps.
        wspace = 0.45
        hspace = 0.45
        cbar_ratio = 0.08
        cbar_gap_ratio = 0.12
    else:
        cell_w = min(5.5, max(3.6, 0.035 * max_n + 3.2))
        cell_h = cell_w
        fig_w_pad = 1.6 if model_cp_outer_labels else 1.0
        wspace = 0.35
        hspace = 0.45 if model_cp_outer_labels else 0.35
        cbar_ratio = 0.04
        cbar_gap_ratio = 0.0

    if use_full_height_cbar:
        # Optional spacer column before the colorbar so right-panel labels clear it.
        n_outer_cols = ncols + (2 if show_yticklabels else 1)
        width_ratios = [1.0] * ncols
        if show_yticklabels:
            width_ratios.extend([cbar_gap_ratio, cbar_ratio])
        else:
            width_ratios.append(cbar_ratio)
    else:
        n_outer_cols = ncols
        width_ratios = [1.0] * ncols

    fig = plt.figure(
        figsize=(
            cell_w * ncols
            + fig_w_pad
            + (1.2 if show_yticklabels and use_full_height_cbar else 0.0),
            cell_h * nrows,
        )
    )
    outer = gridspec.GridSpec(
        nrows,
        n_outer_cols,
        figure=fig,
        width_ratios=width_ratios,
        wspace=wspace,
        hspace=hspace,
    )

    collect_axes = model_cp_outer_labels or is_2x2 or is_single
    axes_grid: np.ndarray | None = (
        np.empty((nrows, ncols), dtype=object) if collect_axes else None
    )
    heat_axes: list[Any] = []
    for idx, panel in enumerate(panels):
        row = idx // ncols
        col = idx % ncols
        corr_matrix_df = panel["corr_matrix_df"]
        panel_title = (
            ""
            if model_cp_outer_labels
            else str(panel.get("panel_title", ""))
        )
        if corr_matrix_df is None or corr_matrix_df.empty:
            if axes_grid is not None:
                ax_empty = fig.add_subplot(outer[row, col])
                ax_empty.set_axis_off()
                axes_grid[row, col] = ax_empty
            continue
        ax_heat = _draw_fixed_order_heatmap_panel(
            fig,
            outer[row, col],
            corr_matrix_df,
            panel_title=panel_title,
            show_yticklabels=show_yticklabels,
            tick_fontsize=SPEARMAN_LABEL_FONTSIZE * float(style_scale),
        )
        heat_axes.append(ax_heat)
        if axes_grid is not None:
            axes_grid[row, col] = ax_heat

    label_fontsize = SPEARMAN_LABEL_FONTSIZE * float(style_scale)
    if model_cp_outer_labels and axes_grid is not None:
        _apply_model_cp_outer_labels(fig, axes_grid, fontsize=label_fontsize)

    if is_2x2:
        if heat_axes:
            # Keep middle wspace and current pad; center the short colorbar.
            _add_spearman_colorbar_right_short(
                fig,
                heat_axes,
                pad=(
                    SPEARMAN_CBAR_PAD_HEATMAP_LABELED
                    if show_yticklabels
                    else SPEARMAN_CBAR_PAD_HEATMAP
                ),
                fontsize=SPEARMAN_LABEL_FONTSIZE,
                style_scale=style_scale,
            )
    elif is_single:
        if heat_axes:
            _add_spearman_colorbar_inset_triangle(
                heat_axes[0],
                loc="upper right",
                borderpad=SPEARMAN_CBAR_INSET_BORDERPAD_UPPER,
                fontsize=label_fontsize,
                style_scale=style_scale,
            )
    else:
        cax = fig.add_subplot(outer[:, -1])
        _add_spearman_colorbar_full_height(fig, cax, fontsize=label_fontsize)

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
    title: str = "",
    links=None,
    axis_label: str = "workload_id",
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
) -> Any:
    """Plot one Ward Spearman clustermap; optionally save to ``save_path``.

    Kept for RQ1.3 single-figure exports (optional title + axis labels via
    ``sns.clustermap``). Colorbar is inset (~1/4 height) in the masked
    upper-right triangle.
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
        # Disable the default full-height colorbar; inset replaces it below.
        cbar_pos=None,
    )
    if title:
        cg.ax_heatmap.set_title(title)
    cg.ax_heatmap.set_xlabel(axis_label)
    cg.ax_heatmap.set_ylabel(axis_label)
    plt.setp(cg.ax_heatmap.get_xticklabels(), rotation=60, ha="right")
    plt.setp(cg.ax_heatmap.get_yticklabels(), rotation=0)
    _add_spearman_colorbar_inset_triangle(
        cg.ax_heatmap,
        height=SPEARMAN_CBAR_INSET_HEIGHT_RQ13,
        loc="center right",
        borderpad=SPEARMAN_CBAR_INSET_BORDERPAD_CENTER,
        y=SPEARMAN_CBAR_INSET_Y_RQ13,
    )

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


def derive_inter_spearman_corr_csv_path(
    figure_save_path: Path,
    *,
    model: str,
    cp_method: str,
) -> Path:
    """Map a Model×CP Inter grid PNG path to one corr-matrix CSV path.

    Expects ``.../rq1_2_spearman/figures/<scope>/<stem>__uncertainty_model_cp_grid.png``
    and returns
    ``.../rq1_2_spearman/matrices/<scope>/<stem>__{model}__{cp}__uncertainty_corr_matrix.csv``.
    """

    figure_save_path = Path(figure_save_path)
    scope_dir = figure_save_path.parent
    if scope_dir.parent.name != "figures":
        raise ValueError(
            "Expected Inter Spearman figure under .../figures/<scope>/, got: "
            f"{figure_save_path}"
        )

    matrices_dir = scope_dir.parent.parent / "matrices" / scope_dir.name
    grid_suffix = "__uncertainty_model_cp_grid.png"
    stem_name = figure_save_path.name
    if stem_name.endswith(grid_suffix):
        base = stem_name[: -len(grid_suffix)]
    else:
        base = figure_save_path.stem

    csv_name = (
        f"{base}__{slugify_path_part(str(model))}"
        f"__{slugify_path_part(str(cp_method))}"
        f"__uncertainty_corr_matrix.csv"
    )
    return matrices_dir / csv_name


def save_inter_spearman_corr_matrix_csv(
    corr_matrix_df: pd.DataFrame,
    *,
    figure_save_path: Path,
    model: str,
    cp_method: str,
) -> Path:
    """Persist one Inter Spearman corr matrix used by a 2x2 grid subplot."""

    csv_path = derive_inter_spearman_corr_csv_path(
        figure_save_path,
        model=model,
        cp_method=cp_method,
    )
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    corr_matrix_df.to_csv(csv_path)
    return csv_path


def display_inter_spearman_matrix_csv_links(
    csv_slots: Sequence[tuple[str, Path | None]],
    *,
    context: str | None = None,
) -> None:
    """Show the four Model×CP Inter corr CSV locations under a 2x2 grid."""

    if context:
        print(f"Inter Spearman Matrix-CSVs | {context}")
    for panel_label, csv_path in csv_slots:
        if csv_path is None:
            print(f"  {panel_label}: (keine Matrix)")
            continue
        print(f"  {panel_label}:")
        display(FileLink(str(csv_path)))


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
        title="",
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
        title="",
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
    entity_label_formatter: LabelFormatter | None = None,
) -> pd.DataFrame | None:
    """Show Performance|Inter Spearman pair (1x2) plus a 2-row summary table.

    If ``save_path`` is set, the grid PNG is written and the path is printed.
    Optional ``entity_label_formatter`` remaps tick labels on the plot only.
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
        _relabel_plot_panels(panels, entity_label_formatter),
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
    style_scale: float | None = None,
    save_path: Path | None = None,
    model_rows: Sequence[tuple[str, str]] | None = None,
    entity_label_formatter: LabelFormatter | None = None,
) -> pd.DataFrame | None:
    """Show a 2x2 Model×CP Spearman grid from precomputed corr/pvalue matrices.

    ``jobs`` entries need ``corr_matrix_df``, ``pvalue_matrix_df``, ``model``,
    ``cp_method``. Panel order matches Lasso/RF × CV+/Split. Useful for large
    all_workloads matrices (typically ``show_yticklabels=False``). Panels keep
    Ward leaf order but omit dendrograms (RQ1.2); RQ1.3 single plots keep the
    tree via ``plot_spearman_clustermap_grid`` defaults.

    If ``save_path`` points to an RQ1.2 figure under ``.../figures/<scope>/``,
    each Inter subplot matrix is also written as CSV under
    ``.../matrices/<scope>/`` and the four CSV locations are shown below the grid.

    Optional ``entity_label_formatter`` remaps tick labels on the plot only.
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
    # One slot per 2x2 subplot (same order as panels); None if missing/empty.
    csv_slots: list[tuple[str, Path | None]] = []
    context = f"{system} | {target_col} | {metric_label} | Model×CP | {scope_key}"

    for model_key, model_label in rows:
        for cp_key, cp_label in cp_cols:
            job = job_by_key.get((model_key, cp_key))
            slot_label = f"{model_label} | {cp_label}"
            if job is None:
                panels.append({"corr_matrix_df": pd.DataFrame(), "panel_title": ""})
                csv_slots.append((slot_label, None))
                continue

            corr_matrix_df = job["corr_matrix_df"]
            pvalue_matrix_df = job["pvalue_matrix_df"]
            if corr_matrix_df is None or corr_matrix_df.empty or corr_matrix_df.shape[0] < 2:
                panels.append({"corr_matrix_df": pd.DataFrame(), "panel_title": ""})
                csv_slots.append((slot_label, None))
                continue

            panels.append(
                {
                    "corr_matrix_df": corr_matrix_df,
                    "panel_title": "",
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

            csv_path: Path | None = None
            if save_path is not None:
                csv_path = save_inter_spearman_corr_matrix_csv(
                    corr_matrix_df,
                    figure_save_path=save_path,
                    model=str(job["model"]),
                    cp_method=str(job["cp_method"]),
                )
            csv_slots.append((slot_label, csv_path))

    plotable = [p for p in panels if not p["corr_matrix_df"].empty]
    if not plotable:
        print(f"Ueberspringe Model×CP-Spearman-Grid: keine Matrizen | {context}")
        return None

    resolved_style_scale = (
        float(style_scale)
        if style_scale is not None
        else (
            SPEARMAN_STYLE_SCALE_RQ12_ALL_WORKLOADS
            if str(scope_key) == "all_workloads"
            else 1.0
        )
    )
    plot_spearman_clustermap_grid(
        _relabel_plot_panels(panels, entity_label_formatter),
        nrows=2,
        ncols=2,
        context=context,
        show_yticklabels=show_yticklabels,
        show_dendrogram=False,
        model_cp_outer_labels=True,
        style_scale=resolved_style_scale,
        save_path=save_path,
        show=True,
    )
    if save_path is not None:
        display_inter_spearman_matrix_csv_links(csv_slots, context=context)
    if not summary_rows:
        return None
    return display_spearman_summary_table(summary_rows, context=context)


def show_spearman_model_cp_heatmap_grid_from_matrices(
    jobs: Sequence[Mapping[str, Any]],
    *,
    system: str,
    target_col: str,
    entity_order: Sequence[Any],
    metric_label: str = "Inter",
    scope_key: str = "all_workloads",
    show_yticklabels: bool = True,
    style_scale: float = SPEARMAN_STYLE_SCALE_RQ21_HEATMAP_GRID,
    save_path: Path | None = None,
    model_rows: Sequence[tuple[str, str]] | None = None,
    entity_label_formatter: LabelFormatter | None = None,
) -> pd.DataFrame | None:
    """Show a 2x2 Model×CP Spearman heatmap grid with fixed ``entity_order``.

    Same job schema as ``show_spearman_model_cp_grid_from_matrices``, but panels
    are reindexed to ``entity_order`` and drawn without Ward dendrogram reorder.

    The summary table has two rows per Model×CP: ``Scope=all`` (full upper
    triangle) then ``Scope=adj`` (consecutive neighbors in ``entity_order``).

    Optional ``entity_label_formatter`` remaps tick labels on the plot only.
    """

    if not jobs:
        print(
            f"Ueberspringe Model×CP-Spearman-Heatmap-Grid: keine Jobs | "
            f"{system} | {target_col}"
        )
        return None
    if not entity_order:
        raise ValueError("entity_order must be non-empty for fixed-order heatmaps.")

    rows = list(model_rows or MODEL_CP_GRID_MODEL_ROWS)
    split_method = resolve_split_localized_cp([job["cp_method"] for job in jobs])
    cp_cols = [
        ("cv_plus", "CV+"),
        (split_method, "Split-Localized"),
    ]
    job_by_key = {(str(j["model"]), str(j["cp_method"])): j for j in jobs}

    panels: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    context = (
        f"{system} | {target_col} | {metric_label} | Model×CP | {scope_key} | "
        "feste Reihenfolge | Scope all/adj"
    )

    for model_key, model_label in rows:
        for cp_key, cp_label in cp_cols:
            job = job_by_key.get((model_key, cp_key))
            if job is None:
                panels.append({"corr_matrix_df": pd.DataFrame(), "panel_title": ""})
                continue

            corr_matrix_df = job["corr_matrix_df"]
            pvalue_matrix_df = job["pvalue_matrix_df"]
            if (
                corr_matrix_df is None
                or corr_matrix_df.empty
                or corr_matrix_df.shape[0] < 2
            ):
                panels.append({"corr_matrix_df": pd.DataFrame(), "panel_title": ""})
                continue

            # Keep only entity_order (ladder workloads); do not append the rest.
            ordered_corr = reorder_corr_matrix(
                corr_matrix_df,
                entity_order,
                include_remainder=False,
            )
            ordered_p = reorder_corr_matrix(
                pvalue_matrix_df,
                ordered_corr.index.tolist(),
                include_remainder=False,
            )
            panels.append(
                {
                    "corr_matrix_df": ordered_corr,
                    "panel_title": "",
                }
            )
            for scope in (SPEARMAN_PAIR_SCOPE_ALL, SPEARMAN_PAIR_SCOPE_ADJ):
                summary_rows.append(
                    build_spearman_summary_row(
                        system=system,
                        target_col=target_col,
                        model=str(job["model"]),
                        cp_method=str(job["cp_method"]),
                        metric_label=metric_label,
                        corr_matrix_df=ordered_corr,
                        pvalue_matrix_df=ordered_p,
                        scope=scope,
                    )
                )

    plotable = [p for p in panels if not p["corr_matrix_df"].empty]
    if not plotable:
        print(
            f"Ueberspringe Model×CP-Spearman-Heatmap-Grid: keine Matrizen | {context}"
        )
        return None

    plot_spearman_heatmap_grid(
        _relabel_plot_panels(panels, entity_label_formatter),
        nrows=2,
        ncols=2,
        context=context,
        show_yticklabels=show_yticklabels,
        model_cp_outer_labels=True,
        style_scale=style_scale,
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
    entity_label_formatter: LabelFormatter | None = None,
) -> pd.DataFrame | None:
    """Show 2x2 Inter Spearman clustermaps (Model×CP) plus a 4-row summary table.

    ``jobs`` entries need ``sample_df``, ``run_info``, ``run_key``, ``model``,
    ``cp_method``. Panel order matches the Model×CP Inter line-plot grid.
    If ``save_path`` is set, the grid PNG is written, each subplot corr matrix
    is persisted as CSV under the sibling ``matrices/<scope>/`` directory, and
    the four CSV locations are shown below the grid.

    Optional ``entity_label_formatter`` remaps tick labels on the plot only.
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
        entity_label_formatter=entity_label_formatter,
    )


def show_spearman_uncertainty_model_cp_heatmap_grid(
    jobs: Sequence[Mapping[str, Any]],
    *,
    system: str,
    target_col: str,
    group_col: str,
    aggregate: bool,
    scope_key: str,
    analysis_scope: str,
    analysis_scope_value: str,
    entity_order: Sequence[Any],
    selected_entities: list[str] | None = None,
    model_rows: Sequence[tuple[str, str]] | None = None,
    show_yticklabels: bool = True,
    save_path: Path | None = None,
) -> pd.DataFrame | None:
    """Show 2x2 Inter Spearman heatmaps (Model×CP) with fixed ``entity_order``.

    Same job computation as ``show_spearman_uncertainty_model_cp_grid``, but
    draws fixed-order heatmaps (no Ward reorder) for ladder checks (RQ2.1).
    """

    if not jobs:
        print(
            f"Ueberspringe Inter Model×CP-Spearman-Heatmap-Grid: keine Jobs | "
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

    return show_spearman_model_cp_heatmap_grid_from_matrices(
        matrix_jobs,
        system=system,
        target_col=target_col,
        entity_order=entity_order,
        metric_label=_metric_label(metric_kind),
        scope_key=scope_key,
        show_yticklabels=show_yticklabels,
        style_scale=SPEARMAN_STYLE_SCALE_RQ21_HEATMAP_GRID,
        save_path=save_path,
        model_rows=model_rows,
    )


def show_spearman_uncertainty_heatmap_all_ladders(
    *,
    run_key: str,
    system: str,
    target_col: str,
    model: str,
    cp_method: str,
    workload_to_ladder: Mapping[str, str | Sequence[str]],
    spearman_output_dir: Path,
    show_yticklabels: bool = False,
    style_scale: float = SPEARMAN_STYLE_SCALE_RQ21_SINGLE,
    group_linewidth: float = 4.0,
    save_path: Path | None = None,
) -> pd.DataFrame | None:
    """One all-workload Inter Spearman heatmap in ladder order + summary table.

    Loads the persisted RQ1.3 ``all_workloads`` / uncertainty matrices, reorders
    by ``order_workloads_by_ladder``, draws ladder L-brackets on the visible
    (lower) triangle, and displays a Ladder×Scope (``all``/``adj``) summary.
    """

    from analysis.uncertainty_ladder_overlap import (
        ALL_WORKLOADS_SCOPE,
        UNCERTAINTY_METRIC_KIND,
        ensure_rq1_3_spearman_artifacts_available,
        load_saved_corr_matrix,
        load_saved_pvalue_matrix,
    )
    from analysis.workload_kld import order_workloads_by_ladder

    metric_kind = "uncertainty"
    model_label_by_key = {key: label for key, label in MODEL_CP_GRID_MODEL_ROWS}
    model_label = model_label_by_key.get(str(model), str(model))
    cp_label = (
        "CV+"
        if str(cp_method) == "cv_plus"
        else (
            "Split-Localized"
            if str(cp_method) == "split_localized"
            or str(cp_method).startswith("split_localized_")
            else str(cp_method)
        )
    )
    panel_label = f"{model_label} | {cp_label}"
    context = (
        f"{system} | {target_col} | {_metric_label(metric_kind)} | "
        f"{panel_label} | all_workloads | ladder spans"
    )

    spearman_output_dir = Path(spearman_output_dir)
    ensure_rq1_3_spearman_artifacts_available(spearman_output_dir)
    matrices_dir = spearman_output_dir / "matrices"
    try:
        corr_matrix_df = load_saved_corr_matrix(
            matrices_dir=matrices_dir,
            run_key=str(run_key),
            scope_key=ALL_WORKLOADS_SCOPE,
            metric_kind=UNCERTAINTY_METRIC_KIND,
            allow_nan=False,
        )
        pvalue_matrix_df = load_saved_pvalue_matrix(
            matrices_dir=matrices_dir,
            run_key=str(run_key),
            scope_key=ALL_WORKLOADS_SCOPE,
            metric_kind=UNCERTAINTY_METRIC_KIND,
            allow_nan=True,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Ueberspringe Spearman-Heatmap | {context}: {exc}")
        return None

    if corr_matrix_df.shape[0] < 2:
        print(f"Ueberspringe Spearman-Heatmap | {context}: Matrix zu klein.")
        return None

    pvalue_matrix_df = pvalue_matrix_df.reindex(
        index=corr_matrix_df.index.astype(str),
        columns=corr_matrix_df.columns.astype(str),
    )
    workloads = [str(w) for w in corr_matrix_df.index.astype(str).tolist()]
    try:
        ordered_workloads, group_spans, span_labels = order_workloads_by_ladder(
            workloads, dict(workload_to_ladder)
        )
    except ValueError as exc:
        print(f"Ueberspringe Spearman-Heatmap | {context}: {exc}")
        return None

    ordered_corr = reorder_corr_matrix(corr_matrix_df, ordered_workloads)
    ordered_p = reorder_corr_matrix(pvalue_matrix_df, ordered_corr.index.tolist())
    span_text = ", ".join(
        f"{label}[{start}:{end})"
        for (start, end), label in zip(group_spans, span_labels)
    )
    print(f"Spearman-Heatmap | {context} | n={ordered_corr.shape[0]}")
    print(f"Ladder-Spans: {span_text}")
    plot_spearman_heatmap_with_group_spans(
        ordered_corr,
        title="",
        group_spans=group_spans,
        show_yticklabels=show_yticklabels,
        group_linewidth=group_linewidth,
        draw_group_spans=True,
        style_scale=style_scale,
        save_path=save_path,
        show=True,
    )

    summary_df = build_spearman_ladder_scope_summary_table(
        corr_matrix_df=ordered_corr,
        pvalue_matrix_df=ordered_p,
        workload_to_ladder=workload_to_ladder,
        system=system,
        target_col=target_col,
        model=str(model),
        cp_method=str(cp_method),
        metric_label=_metric_label(metric_kind),
    )
    print(
        f"Spearman-Summary | all_workloads + Ladder×Scope (all/adj) | {context}"
    )
    display(summary_df)
    return summary_df
