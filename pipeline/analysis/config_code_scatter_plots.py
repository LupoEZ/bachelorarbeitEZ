"""Performance/Inter plots vs configuration order (rank and Mixed-Radix).

Shared by RQ notebooks that compare configuration effects on Performance
and interval width (``Inter``). Supports:

- Scatter + rolling-mean guide vs Mixed-Radix ``config_code`` / observed-dense rank
- 2x2 comparison grids: ``config_rank`` (left) vs Mixed-Radix (right)
- Stacked model × CP panels for Inter vs Mixed-Radix (shared x; thesis layout:
  no title, PIW + Modell|CP at fixed axes gaps, axes-anchored legend,
  palette deep, Mixed-Radix x-label)
- RQ2.1: per ladder Inter model×CP grids immediately followed by a ladder-local
  Inter Spearman 2×2 heatmap grid (Scope ``all``/``adj``); separately, per
  Model×CP one all-workload Inter Spearman heatmap (ladder-ordered + rectangles)
  with Ladder×Scope table

Modes for Mixed-Radix data prep:

- **ladder_aggregate**: mean ``y_true`` / ``Inter`` per
  ``analysis_workload_ladder`` × ``config_id`` (RQ1.2-style)
- **per_ladder**: one figure per ladder, hue = ``workload_id`` (RQ2.1-style)
- **selected_workloads**: no aggregation; filter to an explicit workload list
  (RQ1.2 random-workload style)

Inputs are in-memory run dicts / summary frames plus a
``config_id`` → ``config_code`` lookup from ``analysis.config_mixed_radix``.
Plotting is shown via Matplotlib; optional ``save_path`` writes figures
(format from suffix, typically PNG for RQ2.1).
Orchestration (paths, naming) stays in the notebook.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from IPython.display import display

LabelFormatter = Callable[[str], str]
_PLOT_HUE_LABEL_COL = "_plot_hue_label"


def _with_plot_hue_labels(
    df: pd.DataFrame,
    *,
    hue_col: str,
    formatter: LabelFormatter | None,
) -> tuple[pd.DataFrame, str]:
    """Return a plot frame and hue column; remap only when formatter is set."""

    if formatter is None:
        return df, hue_col
    plot_df = df.copy()
    plot_df[_PLOT_HUE_LABEL_COL] = [
        formatter(str(value)) for value in plot_df[hue_col].tolist()
    ]
    return plot_df, _PLOT_HUE_LABEL_COL


def _map_hue_order(
    hue_order: Sequence[Any],
    *,
    formatter: LabelFormatter | None,
) -> list[Any]:
    """Map hue order values with an optional display-name formatter."""

    if formatter is None:
        return list(hue_order)
    return [formatter(str(value)) for value in hue_order]

LADDER_SYSTEMS = frozenset({"postgresql", "xz"})
PlotXAxisMode = Literal["config_code", "observed_dense"]

# Shared default across RQ2.3 / planned RQ1.2 / RQ2.1 callers.
DEFAULT_SMOOTH_WINDOW_BY_SYSTEM: dict[str, int] = {
    "jump3r": 25,
    "batik": 25,
    "dconvert": 50,
    "postgresql": 10,
    "xz": 50,
}

# Default selection used by RQ1.2 random-workload plots (encoded variant).
DEFAULT_SELECTED_WORKLOADS_BY_SYSTEM: dict[str, tuple[str, ...]] = {
    "jump3r": (
        "beethoven.wav",
        "dual-channel.wav",
        "helix.wav",
        "single-channel.wav",
        "speech.wav",
        "sweep.wav",
    ),
    "batik": (
        "corona",
        "cranium",
        "cubus",
        "flame",
        "france",
        "frisco",
        "jelly",
        "karte",
        "mandelbrot",
        "strawberry",
        "village",
    ),
    "dconvert": (
        "jpeg-large",
        "jpeg-medium",
        "jpeg-small",
        "png-large",
        "png-medium",
        "png-small",
        "psd-large",
        "psd-medium",
        "psd-small",
        "svg-large",
        "svg-medium",
        "svg-small",
    ),
    "postgresql": (
        "smallbank_weights_balance_mix09",
        "tpcc_scalefactor_sf16",
        "tpcc_weights_delivery_mix14",
        "ycsb_terminals_t28",
        "voter_terminals_t16",
        "smallbank_scalefactor_sf04",
        "ycsb_weights_deleterecord_mix19",
    ),
    "xz": (
        "can_lodo_artificl",
        "ew8_p090",
        "sil_loco_swart",
        "sil_lofo_samba",
    ),
}

_PLOT_COMBINATION_COLS = ["system", "target_col", "cp_method", "model"]


def attach_config_code(
    sample_df: pd.DataFrame,
    lookup_df: pd.DataFrame,
    *,
    system_name: str = "",
) -> pd.DataFrame:
    """Left-join ``config_code`` onto sample rows by string ``config_id``."""

    working = sample_df.copy()
    working["config_id"] = working["config_id"].astype(str)
    merged = working.merge(lookup_df, on="config_id", how="left", validate="many_to_one")
    missing = int(merged["config_code"].isna().sum())
    if missing:
        preview = (
            merged.loc[merged["config_code"].isna(), "config_id"]
            .drop_duplicates()
            .head(10)
            .tolist()
        )
        label = system_name or "system"
        raise ValueError(
            f"{label}: {missing} rows without config_code "
            f"(example config_ids: {preview})"
        )
    return merged


def build_observed_config_order_lookup(
    *frames: pd.DataFrame,
    system_name: str = "",
) -> pd.DataFrame:
    """Build dense x-axis positions for observed configs ordered by ``config_code``."""

    observed_parts: list[pd.DataFrame] = []
    for df in frames:
        required_cols = {"config_id", "config_code"}
        missing_cols = sorted(required_cols.difference(df.columns))
        if missing_cols:
            label = system_name or "system"
            raise ValueError(
                f"{label}: missing columns for observed config order: {missing_cols}"
            )
        observed_parts.append(df.loc[:, ["config_id", "config_code"]].copy())

    observed_df = pd.concat(observed_parts, ignore_index=True)
    observed_df["config_id"] = observed_df["config_id"].astype(str)
    observed_df = observed_df.dropna(subset=["config_code"]).drop_duplicates(
        subset=["config_id"]
    )
    observed_df = observed_df.sort_values(["config_code", "config_id"]).reset_index(
        drop=True
    )
    observed_df["observed_config_rank"] = range(len(observed_df))
    return observed_df


def attach_observed_config_rank(
    df: pd.DataFrame,
    observed_lookup_df: pd.DataFrame,
    *,
    system_name: str = "",
) -> pd.DataFrame:
    """Attach dense x positions for observed configs onto a plot dataframe."""

    working = df.copy()
    working["config_id"] = working["config_id"].astype(str)
    merged = working.merge(
        observed_lookup_df.loc[:, ["config_id", "observed_config_rank"]],
        on="config_id",
        how="left",
        validate="many_to_one",
    )
    missing = int(merged["observed_config_rank"].isna().sum())
    if missing:
        preview = (
            merged.loc[merged["observed_config_rank"].isna(), "config_id"]
            .drop_duplicates()
            .head(10)
            .tolist()
        )
        label = system_name or "system"
        raise ValueError(
            f"{label}: {missing} rows without observed_config_rank "
            f"(example config_ids: {preview})"
        )
    return merged


def prepare_plot_x_axis(
    performance_df: pd.DataFrame,
    inter_df: pd.DataFrame,
    *,
    x_axis_mode: PlotXAxisMode,
    system_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame, str, str]:
    """Attach the selected x-axis representation to both plot dataframes."""

    if x_axis_mode == "config_code":
        return (
            performance_df,
            inter_df,
            "config_code",
            "config_code (Mixed-Radix, LSB = erste CSV-Stelle)",
        )

    if x_axis_mode == "observed_dense":
        observed_lookup_df = build_observed_config_order_lookup(
            performance_df,
            inter_df,
            system_name=system_name,
        )
        return (
            attach_observed_config_rank(
                performance_df, observed_lookup_df, system_name=system_name
            ),
            attach_observed_config_rank(
                inter_df, observed_lookup_df, system_name=system_name
            ),
            "observed_config_rank",
            "beobachtete Konfigurationen in Mixed-Radix-Reihenfolge (ohne Luecken)",
        )

    raise ValueError(f"Unknown x_axis_mode: {x_axis_mode}")


def add_rolling_mean(
    df: pd.DataFrame,
    *,
    group_col: str,
    value_col: str,
    out_col: str,
    window: int,
    x_col: str = "config_code",
) -> pd.DataFrame:
    """Add a centered rolling mean per group along ascending ``x_col``."""

    result_df = df.sort_values([group_col, x_col]).copy()
    result_df[out_col] = (
        result_df.groupby(group_col, sort=False)[value_col]
        .transform(lambda s: s.rolling(window=window, min_periods=1, center=True).mean())
    )
    return result_df


LOG_SCALE_PERFORMANCE_SYSTEMS = frozenset({"jump3r", "batik", "dconvert", "xz"})

# Relative padding around smooth-based y-limits (linear or log space).
SMOOTH_YLIM_PAD_FRACTION = 0.05

# Model × CP panel order: stacked top → bottom (model major, then CP).
MODEL_CP_GRID_MODEL_ROWS: tuple[tuple[str, str], ...] = (
    ("lasso_regression", "Lasso-Regression"),
    ("random_forest", "Random Forest"),
)

# Thesis styling for Inter Mixed-Radix Model×CP grids (1×N stack).
INTER_MODEL_CP_FIG_WIDTH: float = 14.0
INTER_MODEL_CP_PANEL_HEIGHT: float = 3.2
INTER_MODEL_CP_FONTSIZE: float = 12.0
INTER_MODEL_CP_METRIC_LABEL: str = "PIW"
MIXED_RADIX_X_LABEL: str = "Mixed-Radix-Konfigurations-Ordnung"
# Same hue palette as Inter violin/KDE grids (inter_distribution_plots).
WORKLOAD_HUE_PALETTE: str = "deep"
# Left labels in axes coordinates (independent of y-tick label width).
# Spine at x=0; equal gap spine→PIW and PIW→Modell|CP (label centers).
INTER_MODEL_CP_LABEL_GAP: float = 0.06
INTER_MODEL_CP_PIW_LABEL_X: float = -INTER_MODEL_CP_LABEL_GAP
INTER_MODEL_CP_MODEL_LABEL_X: float = -2.0 * INTER_MODEL_CP_LABEL_GAP
# Legend: left edge anchored just right of the top axes (axes fraction).
INTER_MODEL_CP_LEGEND_ANCHOR: tuple[float, float] = (1.02, 1.0)
# Dark axes frame (spines); grid lines stay light gray in the panel drawers.
INTER_MODEL_CP_SPINE_COLOR: str = "black"
INTER_MODEL_CP_SPINE_LINEWIDTH: float = 1.0
# Fixed figure margins: room for left labels + right single-column legend.
INTER_MODEL_CP_SUBPLOTS_ADJUST: dict[str, float] = {
    "left": 0.18,
    "right": 0.78,
    "top": 0.98,
    "bottom": 0.06,
    "hspace": 0.08,
}


def resolve_split_localized_cp(cp_methods: Sequence[Any]) -> str:
    """Pick the split-localized CP method key (unique or most frequent label)."""

    split_methods = sorted(
        {
            str(method)
            for method in cp_methods
            if str(method) == "split_localized"
            or str(method).startswith("split_localized_")
        }
    )
    if not split_methods:
        raise ValueError("No split_localized* cp_method found")
    if len(split_methods) == 1:
        return split_methods[0]
    # Deterministic fallback when multiple variants appear in a summary table.
    return split_methods[-1]


def ylim_from_smooth_values(
    *series: pd.Series,
    pad_fraction: float = SMOOTH_YLIM_PAD_FRACTION,
    log_scale: bool = False,
) -> tuple[float, float] | None:
    """Compute y-limits from smooth-series values plus padding (ignore raw outliers)."""

    parts = [s.dropna() for s in series if s is not None and len(s)]
    if not parts:
        return None
    values = pd.concat(parts, ignore_index=True)
    if values.empty:
        return None

    if log_scale:
        values = values[values > 0]
        if values.empty:
            return None
        y_min = float(values.min())
        y_max = float(values.max())
        if y_min == y_max:
            return (y_min / (1.0 + pad_fraction), y_max * (1.0 + pad_fraction))
        log_min = math.log(y_min)
        log_max = math.log(y_max)
        span = log_max - log_min
        return (
            float(math.exp(log_min - pad_fraction * span)),
            float(math.exp(log_max + pad_fraction * span)),
        )

    y_min = float(values.min())
    y_max = float(values.max())
    if y_min == y_max:
        delta = abs(y_min) * pad_fraction if y_min != 0 else pad_fraction
        return (y_min - delta, y_max + delta)
    span = y_max - y_min
    return (y_min - pad_fraction * span, y_max + pad_fraction * span)


def apply_ylim_from_smooth(
    axes: Sequence[Any],
    dataframes: Sequence[pd.DataFrame],
    *,
    y_smooth_col: str,
    pad_fraction: float = SMOOTH_YLIM_PAD_FRACTION,
    log_scale: bool = False,
) -> None:
    """Set shared y-limits on ``axes`` from the union of smooth columns."""

    series = [
        df[y_smooth_col]
        for df in dataframes
        if y_smooth_col in df.columns and not df[y_smooth_col].isna().all()
    ]
    limits = ylim_from_smooth_values(
        *series, pad_fraction=pad_fraction, log_scale=log_scale
    )
    if limits is None:
        return
    for ax in axes:
        ax.set_ylim(*limits)


def draw_line_smooth_panel(
    ax: Any,
    df: pd.DataFrame,
    *,
    x_col: str,
    y_col: str,
    y_smooth_col: str,
    hue_col: str,
    hue_order: Sequence[Any],
    collect_legend: bool = False,
    palette: str = WORKLOAD_HUE_PALETTE,
) -> None:
    """Draw raw (transparent) + smoothed line series onto ``ax``."""

    hue_order_list = list(hue_order)
    sns.lineplot(
        data=df,
        x=x_col,
        y=y_col,
        hue=hue_col,
        hue_order=hue_order_list,
        palette=palette,
        linewidth=0.8,
        alpha=0.25,
        legend=False,
        ax=ax,
    )
    sns.lineplot(
        data=df,
        x=x_col,
        y=y_smooth_col,
        hue=hue_col,
        hue_order=hue_order_list,
        palette=palette,
        linewidth=2.0,
        legend=collect_legend,
        ax=ax,
    )
    ax.grid(True, axis="y", alpha=0.3)


def draw_scatter_smooth_panel(
    ax: Any,
    df: pd.DataFrame,
    *,
    x_col: str,
    y_col: str,
    y_smooth_col: str,
    hue_col: str,
    hue_order: Sequence[Any],
    collect_legend: bool = False,
    palette: str = WORKLOAD_HUE_PALETTE,
) -> None:
    """Draw scatter points + smoothed guide line onto ``ax``."""

    hue_order_list = list(hue_order)
    sns.scatterplot(
        data=df,
        x=x_col,
        y=y_col,
        hue=hue_col,
        hue_order=hue_order_list,
        palette=palette,
        s=16,
        alpha=0.25,
        legend=False,
        ax=ax,
    )
    sns.lineplot(
        data=df,
        x=x_col,
        y=y_smooth_col,
        hue=hue_col,
        hue_order=hue_order_list,
        palette=palette,
        linewidth=2.0,
        legend=collect_legend,
        ax=ax,
    )
    ax.grid(True, axis="y", alpha=0.3)


def _show_figure_with_shared_legend(
    fig: Any,
    *,
    legend_ax: Any,
    legend_title: str,
    n_groups: int,
    title: str | None,
    axes_to_clear: Sequence[Any],
    save_path: Path | str | None = None,
    dpi: int = 200,
    fontsize: float | None = None,
    legend_ncol: int | None = None,
    legend_bbox_to_anchor: tuple[float, float] = (1.02, 0.98),
    legend_loc: str = "upper left",
    legend_bbox_transform: Any | None = None,
    use_tight_layout: bool = True,
    tight_layout_rect: Sequence[float] | None = (0.0, 0.0, 0.88, 0.96),
    subplots_adjust: Mapping[str, float] | None = None,
    bbox_inches: str | None = "tight",
) -> None:
    """Attach one shared legend, optionally save, then display the figure.

    Defaults preserve the older rank/encoded comparison layout. Thesis Inter
    Model×CP grids pass fixed margins, ``fontsize``, ``legend_ncol=1``, no
    title, axes-anchored legend, and ``bbox_inches=None`` so exported PNGs keep
    a stable canvas and a constant plot↔legend gap.
    """

    handles, labels = legend_ax.get_legend_handles_labels()
    for ax in axes_to_clear:
        if ax.legend_ is not None:
            ax.legend_.remove()

    ncol = (
        int(legend_ncol)
        if legend_ncol is not None
        else (1 if n_groups <= 12 else 2)
    )
    legend_kwargs: dict[str, Any] = {
        "title": legend_title,
        "bbox_to_anchor": legend_bbox_to_anchor,
        "loc": legend_loc,
        "ncol": ncol,
        "borderaxespad": 0.0,
    }
    if legend_bbox_transform is not None:
        legend_kwargs["bbox_transform"] = legend_bbox_transform
    if fontsize is not None:
        legend_kwargs["fontsize"] = float(fontsize)
        legend_kwargs["title_fontsize"] = float(fontsize)
    fig.legend(handles, labels, **legend_kwargs)

    if title:
        if fontsize is not None:
            fig.suptitle(title, fontsize=float(fontsize))
        else:
            fig.suptitle(title)

    if subplots_adjust is not None:
        fig.subplots_adjust(**dict(subplots_adjust))
    elif use_tight_layout:
        plt.tight_layout(rect=list(tight_layout_rect or (0.0, 0.0, 0.88, 0.96)))

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_kwargs: dict[str, Any] = {"dpi": dpi}
        if bbox_inches is not None:
            save_kwargs["bbox_inches"] = bbox_inches
        fig.savefig(save_path, **save_kwargs)
        print(f"gespeichert: {save_path}")
    plt.show()


def _label_inter_model_cp_stack_panel(
    ax: Any,
    model_cp_label: str,
    *,
    fontsize: float,
    piw_x: float = INTER_MODEL_CP_PIW_LABEL_X,
    model_x: float = INTER_MODEL_CP_MODEL_LABEL_X,
) -> None:
    """Place ``PIW`` and ``Modell | CP`` left of ``ax`` with equal axes gaps.

    Both labels use the same ``ax.text`` placement (axes coordinates), so
    spine→PIW and PIW→Modell|CP center gaps match and stay independent of
    y-tick widths. The native y-label is cleared.
    """

    ax.set_ylabel("")
    text_kwargs: dict[str, Any] = {
        "transform": ax.transAxes,
        "rotation": 90,
        "va": "center",
        "ha": "center",
        "fontsize": float(fontsize),
        "clip_on": False,
    }
    ax.text(float(piw_x), 0.5, INTER_MODEL_CP_METRIC_LABEL, **text_kwargs)
    ax.text(float(model_x), 0.5, model_cp_label, **text_kwargs)


def _style_inter_model_cp_axes_frame(ax: Any) -> None:
    """Use a dark coordinate-system border; leave inner grid lines unchanged."""

    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color(INTER_MODEL_CP_SPINE_COLOR)
        spine.set_linewidth(INTER_MODEL_CP_SPINE_LINEWIDTH)
    ax.tick_params(colors=INTER_MODEL_CP_SPINE_COLOR)


def attach_config_rank_by_reference_performance(
    performance_df: pd.DataFrame,
    inter_df: pd.DataFrame,
    *,
    group_col: str,
) -> tuple[pd.DataFrame, pd.DataFrame, list[Any], str]:
    """Order configs by ascending performance of the alphabetically first group."""

    group_values = sorted(performance_df[group_col].dropna().unique().tolist())
    if not group_values:
        raise ValueError("No valid groups for config_rank ordering.")

    reference_group = group_values[0]
    reference_df = (
        performance_df.loc[
            performance_df[group_col] == reference_group,
            ["config_id", "y_value"],
        ]
        .drop_duplicates(subset=["config_id"])
        .sort_values(["y_value", "config_id"])
        .reset_index(drop=True)
    )
    config_order = reference_df["config_id"].tolist()
    remaining_configs = sorted(
        set(performance_df["config_id"].unique()).difference(config_order)
    )
    config_order.extend(remaining_configs)
    config_rank = {config_id: rank for rank, config_id in enumerate(config_order)}

    performance_ranked = performance_df.copy()
    performance_ranked["config_rank"] = performance_ranked["config_id"].map(config_rank)
    performance_ranked = performance_ranked.sort_values([group_col, "config_rank"])

    inter_ranked = inter_df.copy()
    inter_ranked["config_rank"] = inter_ranked["config_id"].map(config_rank)
    inter_ranked = inter_ranked.sort_values([group_col, "config_rank"])
    return performance_ranked, inter_ranked, group_values, reference_group


def filter_excluded_analysis_ladders(
    sample_df: pd.DataFrame,
    *,
    excluded_ladders: frozenset[str] | set[str] | Sequence[str],
    run_key: str = "",
) -> pd.DataFrame:
    """Drop rows whose ``analysis_workload_ladder`` is in ``excluded_ladders``."""

    excluded = frozenset(excluded_ladders)
    if not excluded:
        return sample_df
    if "analysis_workload_ladder" not in sample_df.columns:
        raise ValueError(
            f"{run_key or 'sample'}: cannot exclude ladders without "
            "analysis_workload_ladder column"
        )
    n_before = len(sample_df)
    filtered = sample_df[
        ~sample_df["analysis_workload_ladder"].isin(excluded)
    ].copy()
    label = run_key or "sample"
    print(
        f"{label}: schliesse Ladders aus {sorted(excluded)} "
        f"({n_before} -> {len(filtered)} Zeilen)"
    )
    return filtered


def plot_scatter_performance_inter(
    *,
    performance_df: pd.DataFrame,
    inter_df: pd.DataFrame,
    hue_col: str,
    hue_order: Sequence[Any],
    system_name: str,
    performance_label: str,
    inter_label: str,
    legend_title: str,
    title: str,
    smooth_window: int,
    x_col: str,
    x_label: str,
) -> None:
    """Render dual-axis scatter + rolling-mean lines vs Mixed-Radix x."""

    hue_order_list = list(hue_order)
    performance_df = add_rolling_mean(
        performance_df,
        group_col=hue_col,
        value_col="y_value",
        out_col="y_value_smooth",
        window=smooth_window,
        x_col=x_col,
    )
    inter_df = add_rolling_mean(
        inter_df,
        group_col=hue_col,
        value_col="inter_value",
        out_col="inter_value_smooth",
        window=smooth_window,
        x_col=x_col,
    )

    fig, (ax_top, ax_bottom) = plt.subplots(2, 1, sharex=True, figsize=(14, 12))
    draw_scatter_smooth_panel(
        ax_top,
        performance_df,
        x_col=x_col,
        y_col="y_value",
        y_smooth_col="y_value_smooth",
        hue_col=hue_col,
        hue_order=hue_order_list,
        collect_legend=True,
    )
    draw_scatter_smooth_panel(
        ax_bottom,
        inter_df,
        x_col=x_col,
        y_col="inter_value",
        y_smooth_col="inter_value_smooth",
        hue_col=hue_col,
        hue_order=hue_order_list,
        collect_legend=False,
    )
    use_log = system_name in LOG_SCALE_PERFORMANCE_SYSTEMS
    if use_log:
        ax_top.set_yscale("log")
    apply_ylim_from_smooth(
        [ax_top],
        [performance_df],
        y_smooth_col="y_value_smooth",
        log_scale=use_log,
    )
    apply_ylim_from_smooth(
        [ax_bottom],
        [inter_df],
        y_smooth_col="inter_value_smooth",
        log_scale=False,
    )
    ax_top.set_ylabel(performance_label)
    ax_top.set_xlabel("")
    ax_bottom.set_xlabel(x_label)
    ax_bottom.set_ylabel(inter_label)
    _show_figure_with_shared_legend(
        fig,
        legend_ax=ax_top,
        legend_title=legend_title,
        n_groups=len(hue_order_list),
        title=title,
        axes_to_clear=(ax_top, ax_bottom),
    )


def plot_rank_and_encoded_comparison_grid(
    *,
    rank_performance_df: pd.DataFrame,
    rank_inter_df: pd.DataFrame,
    encoded_performance_df: pd.DataFrame,
    encoded_inter_df: pd.DataFrame,
    hue_col: str,
    hue_order: Sequence[Any],
    system_name: str,
    performance_label: str,
    inter_label: str,
    legend_title: str,
    title: str,
    rank_x_label: str,
    encoded_x_col: str,
    encoded_x_label: str,
    rank_smooth_window: int,
    encoded_smooth_window: int,
    rank_x_col: str = "config_rank",
    save_path: Path | str | None = None,
    dpi: int = 200,
    hue_label_formatter: LabelFormatter | None = None,
) -> None:
    """Render a 2x2 Performance/Inter grid: config_rank | Mixed-Radix.

    Layout:
        top-left / top-right: Performance
        bottom-left / bottom-right: Inter
        left column: ``config_rank`` lineplots (raw + smooth)
        right column: Mixed-Radix scatter + smooth (``encoded_x_col``)

    Rows share a y-axis; each column shares its x-axis. One figure legend.
    Y-limits follow the smooth curves (plus padding), not raw/scatter outliers.
    If ``save_path`` is set, write the figure (suffix decides format) and print
    the path before showing.

    Optional ``hue_label_formatter`` remaps legend/hue labels only.
    """

    rank_performance_df, plot_hue_col = _with_plot_hue_labels(
        rank_performance_df,
        hue_col=hue_col,
        formatter=hue_label_formatter,
    )
    rank_inter_df, _ = _with_plot_hue_labels(
        rank_inter_df,
        hue_col=hue_col,
        formatter=hue_label_formatter,
    )
    encoded_performance_df, _ = _with_plot_hue_labels(
        encoded_performance_df,
        hue_col=hue_col,
        formatter=hue_label_formatter,
    )
    encoded_inter_df, _ = _with_plot_hue_labels(
        encoded_inter_df,
        hue_col=hue_col,
        formatter=hue_label_formatter,
    )
    hue_order_list = _map_hue_order(
        hue_order,
        formatter=hue_label_formatter,
    )
    rank_performance_df = add_rolling_mean(
        rank_performance_df,
        group_col=plot_hue_col,
        value_col="y_value",
        out_col="y_value_smooth",
        window=rank_smooth_window,
        x_col=rank_x_col,
    )
    rank_inter_df = add_rolling_mean(
        rank_inter_df,
        group_col=plot_hue_col,
        value_col="inter_value",
        out_col="inter_value_smooth",
        window=rank_smooth_window,
        x_col=rank_x_col,
    )
    encoded_performance_df = add_rolling_mean(
        encoded_performance_df,
        group_col=plot_hue_col,
        value_col="y_value",
        out_col="y_value_smooth",
        window=encoded_smooth_window,
        x_col=encoded_x_col,
    )
    encoded_inter_df = add_rolling_mean(
        encoded_inter_df,
        group_col=plot_hue_col,
        value_col="inter_value",
        out_col="inter_value_smooth",
        window=encoded_smooth_window,
        x_col=encoded_x_col,
    )

    fig, axes = plt.subplots(
        2,
        2,
        sharex="col",
        sharey="row",
        figsize=(18, 12),
        constrained_layout=False,
    )
    ax_perf_rank, ax_perf_enc = axes[0]
    ax_inter_rank, ax_inter_enc = axes[1]

    draw_line_smooth_panel(
        ax_perf_rank,
        rank_performance_df,
        x_col=rank_x_col,
        y_col="y_value",
        y_smooth_col="y_value_smooth",
        hue_col=plot_hue_col,
        hue_order=hue_order_list,
        collect_legend=True,
    )
    draw_line_smooth_panel(
        ax_inter_rank,
        rank_inter_df,
        x_col=rank_x_col,
        y_col="inter_value",
        y_smooth_col="inter_value_smooth",
        hue_col=plot_hue_col,
        hue_order=hue_order_list,
        collect_legend=False,
    )
    draw_scatter_smooth_panel(
        ax_perf_enc,
        encoded_performance_df,
        x_col=encoded_x_col,
        y_col="y_value",
        y_smooth_col="y_value_smooth",
        hue_col=plot_hue_col,
        hue_order=hue_order_list,
        collect_legend=False,
    )
    draw_scatter_smooth_panel(
        ax_inter_enc,
        encoded_inter_df,
        x_col=encoded_x_col,
        y_col="inter_value",
        y_smooth_col="inter_value_smooth",
        hue_col=plot_hue_col,
        hue_order=hue_order_list,
        collect_legend=False,
    )

    use_log = system_name in LOG_SCALE_PERFORMANCE_SYSTEMS
    if use_log:
        ax_perf_rank.set_yscale("log")
    apply_ylim_from_smooth(
        [ax_perf_rank, ax_perf_enc],
        [rank_performance_df, encoded_performance_df],
        y_smooth_col="y_value_smooth",
        log_scale=use_log,
    )
    apply_ylim_from_smooth(
        [ax_inter_rank, ax_inter_enc],
        [rank_inter_df, encoded_inter_df],
        y_smooth_col="inter_value_smooth",
        log_scale=False,
    )

    ax_perf_rank.set_title("config_rank")
    ax_perf_enc.set_title("Mixed-Radix (beobachtete Configs)")
    ax_perf_rank.set_ylabel(performance_label)
    ax_perf_enc.set_ylabel("")
    ax_inter_rank.set_ylabel(inter_label)
    ax_inter_enc.set_ylabel("")
    ax_perf_rank.set_xlabel("")
    ax_perf_enc.set_xlabel("")
    ax_inter_rank.set_xlabel(rank_x_label)
    ax_inter_enc.set_xlabel(encoded_x_label)

    _show_figure_with_shared_legend(
        fig,
        legend_ax=ax_perf_rank,
        legend_title=legend_title,
        n_groups=len(hue_order_list),
        title=title,
        axes_to_clear=(ax_perf_rank, ax_perf_enc, ax_inter_rank, ax_inter_enc),
        save_path=save_path,
        dpi=dpi,
    )


def plot_encoded_inter_model_cp_grid(
    *,
    panel_by_model_cp: Mapping[tuple[str, str], pd.DataFrame],
    hue_col: str,
    hue_order: Sequence[Any],
    x_col: str,
    x_label: str,
    inter_label: str,
    legend_title: str,
    title: str,
    smooth_window: int,
    model_rows: Sequence[tuple[str, str]] | None = None,
    cp_cols: Sequence[tuple[str, str]] | None = None,
    save_path: Path | str | None = None,
    dpi: int = 200,
    hue_label_formatter: LabelFormatter | None = None,
) -> None:
    """Render Inter vs Mixed-Radix for all model × CP combinations (stacked).

    Layout (top → bottom):
        Lasso × CV+, Lasso × Split-Localized, RF × CV+, RF × Split-Localized

    Thesis styling (stable canvas):
    - no figure title (``title`` is ignored for display)
    - x-label fixed to ``MIXED_RADIX_X_LABEL`` (``x_label`` ignored for display)
    - y-side: ``PIW`` and ``Modell | CP`` at fixed axes-fraction offsets
    - shared fontsize; single-column legend anchored to the top axes
      (``loc='upper left'``) so the plot↔legend gap stays constant
    - hue palette ``deep`` (same as Inter violin/KDE)
    - figsize width fixed; height scales with the number of available panels

    ``inter_label`` is kept for call-site compatibility; the drawn metric label
    is always ``INTER_MODEL_CP_METRIC_LABEL`` (``PIW``).

    Optional ``hue_label_formatter`` remaps legend/hue labels only.
    """

    _ = (x_label, inter_label, title)  # API compat; thesis labels are fixed below

    rows = list(model_rows or MODEL_CP_GRID_MODEL_ROWS)
    if cp_cols is None:
        split_method = resolve_split_localized_cp(
            [cp_method for _, cp_method in panel_by_model_cp]
        )
        cp_cols = [
            ("cv_plus", "CV+"),
            (split_method, "Split-Localized"),
        ]
    else:
        cp_cols = list(cp_cols)

    panel_specs: list[tuple[str, str, str, str]] = []
    for model_key, model_label in rows:
        for cp_key, cp_label in cp_cols:
            if (model_key, cp_key) in panel_by_model_cp:
                panel_specs.append((model_key, cp_key, model_label, cp_label))

    if not panel_specs:
        print("Kein Inter Model×CP-Panel verfuegbar — Plot uebersprungen.")
        return

    remapped_panels: dict[tuple[str, str], pd.DataFrame] = {}
    plot_hue_col = hue_col
    for panel_key, panel_df in panel_by_model_cp.items():
        remapped_df, plot_hue_col = _with_plot_hue_labels(
            panel_df,
            hue_col=hue_col,
            formatter=hue_label_formatter,
        )
        remapped_panels[panel_key] = remapped_df
    hue_order_list = _map_hue_order(
        hue_order,
        formatter=hue_label_formatter,
    )
    n_panels = len(panel_specs)
    fontsize = INTER_MODEL_CP_FONTSIZE
    fig, axes = plt.subplots(
        n_panels,
        1,
        sharex=True,
        sharey=True,
        figsize=(
            INTER_MODEL_CP_FIG_WIDTH,
            INTER_MODEL_CP_PANEL_HEIGHT * n_panels,
        ),
        constrained_layout=False,
    )
    if n_panels == 1:
        axes = [axes]

    legend_ax = axes[0]
    prepared_frames: list[pd.DataFrame] = []
    for ax, (model_key, cp_key, model_label, cp_label) in zip(axes, panel_specs):
        panel_key = (model_key, cp_key)
        panel_df = add_rolling_mean(
            remapped_panels[panel_key],
            group_col=plot_hue_col,
            value_col="inter_value",
            out_col="inter_value_smooth",
            window=smooth_window,
            x_col=x_col,
        )
        prepared_frames.append(panel_df)
        draw_scatter_smooth_panel(
            ax,
            panel_df,
            x_col=x_col,
            y_col="inter_value",
            y_smooth_col="inter_value_smooth",
            hue_col=plot_hue_col,
            hue_order=hue_order_list,
            collect_legend=(ax is legend_ax),
            palette=WORKLOAD_HUE_PALETTE,
        )
        _label_inter_model_cp_stack_panel(
            ax,
            f"{model_label} | {cp_label}",
            fontsize=fontsize,
        )
        ax.set_xlabel("")

    axes[-1].set_xlabel(MIXED_RADIX_X_LABEL, fontsize=fontsize)
    apply_ylim_from_smooth(
        list(axes),
        prepared_frames,
        y_smooth_col="inter_value_smooth",
        log_scale=False,
    )
    # No x-padding: curves start/end at the first/last observed config rank.
    x_min = min(float(frame[x_col].min()) for frame in prepared_frames)
    x_max = max(float(frame[x_col].max()) for frame in prepared_frames)
    for ax in axes:
        ax.margins(x=0.0)
        ax.set_xlim(x_min, x_max)
        ax.tick_params(axis="both", labelsize=fontsize)
        _style_inter_model_cp_axes_frame(ax)

    _show_figure_with_shared_legend(
        fig,
        legend_ax=legend_ax,
        legend_title=legend_title,
        n_groups=len(hue_order_list),
        title=None,
        axes_to_clear=list(axes),
        save_path=save_path,
        dpi=dpi,
        fontsize=fontsize,
        legend_ncol=1,
        legend_bbox_to_anchor=INTER_MODEL_CP_LEGEND_ANCHOR,
        legend_loc="upper left",
        legend_bbox_transform=axes[0].transAxes,
        use_tight_layout=False,
        subplots_adjust=INTER_MODEL_CP_SUBPLOTS_ADJUST,
        bbox_inches=None,
    )


def build_encoded_ladder_aggregate_plot_frames(
    sample_df: pd.DataFrame,
    *,
    lookup_df: pd.DataFrame,
    system_name: str,
    x_axis_mode: PlotXAxisMode = "observed_dense",
    run_key: str = "",
) -> tuple[pd.DataFrame, pd.DataFrame, str, str, list[Any]] | None:
    """Build ladder-aggregate Performance/Inter frames for Mixed-Radix plots."""

    labeled = attach_config_code(sample_df, lookup_df, system_name=system_name)
    required_cols = {
        "config_id",
        "config_code",
        "analysis_workload_ladder",
        "y_true",
        "Inter",
    }
    missing_cols = sorted(required_cols.difference(labeled.columns))
    if missing_cols:
        label = run_key or system_name
        raise ValueError(f"{label}: missing columns: {missing_cols}")

    performance_df = (
        labeled.groupby(["analysis_workload_ladder", "config_id"], dropna=False)
        .agg(y_value=("y_true", "mean"), config_code=("config_code", "first"))
        .reset_index()
        .dropna(subset=["analysis_workload_ladder", "y_value", "config_code"])
    )
    inter_df = (
        labeled.groupby(["analysis_workload_ladder", "config_id"], dropna=False)
        .agg(inter_value=("Inter", "mean"), config_code=("config_code", "first"))
        .reset_index()
        .dropna(subset=["analysis_workload_ladder", "inter_value", "config_code"])
    )
    if performance_df.empty or inter_df.empty:
        if run_key:
            print(f"Skipping empty run: {run_key}")
        return None

    performance_df, inter_df, x_col, x_label = prepare_plot_x_axis(
        performance_df,
        inter_df,
        x_axis_mode=x_axis_mode,
        system_name=system_name,
    )
    hue_order = sorted(
        performance_df["analysis_workload_ladder"].dropna().unique().tolist()
    )
    return performance_df, inter_df, x_col, x_label, hue_order


def build_encoded_selected_workload_plot_frames(
    sample_df: pd.DataFrame,
    *,
    lookup_df: pd.DataFrame,
    system_name: str,
    selected_workloads: Sequence[str],
    x_axis_mode: PlotXAxisMode = "observed_dense",
    run_key: str = "",
) -> tuple[pd.DataFrame, pd.DataFrame, str, str, list[Any]] | None:
    """Build selected-workload Performance/Inter frames for Mixed-Radix plots."""

    workloads = list(selected_workloads)
    if not workloads:
        raise ValueError(f"selected_workloads for system={system_name} is empty.")

    labeled = attach_config_code(sample_df, lookup_df, system_name=system_name)
    required_cols = {"config_id", "config_code", "workload_id", "y_true", "Inter"}
    missing_cols = sorted(required_cols.difference(labeled.columns))
    if missing_cols:
        label = run_key or system_name
        raise ValueError(f"{label}: missing columns: {missing_cols}")

    filtered_df = labeled[labeled["workload_id"].isin(workloads)].copy()
    if filtered_df.empty:
        if run_key:
            print(f"Skipping run without selected workloads: {run_key}")
        return None

    found_workloads = sorted(filtered_df["workload_id"].dropna().unique().tolist())
    missing_workloads = sorted(set(workloads).difference(found_workloads))
    if missing_workloads:
        label = run_key or system_name
        print(
            f"Warning {label}: missing workloads "
            f"({len(missing_workloads)}): {missing_workloads}"
        )

    performance_df = (
        filtered_df[["workload_id", "config_id", "config_code", "y_true"]]
        .rename(columns={"y_true": "y_value"})
        .dropna(subset=["workload_id", "y_value", "config_code"])
    )
    inter_df = (
        filtered_df[["workload_id", "config_id", "config_code", "Inter"]]
        .rename(columns={"Inter": "inter_value"})
        .dropna(subset=["workload_id", "inter_value", "config_code"])
    )
    if performance_df.empty or inter_df.empty:
        if run_key:
            print(f"Skipping empty run: {run_key}")
        return None

    performance_df, inter_df, x_col, x_label = prepare_plot_x_axis(
        performance_df,
        inter_df,
        x_axis_mode=x_axis_mode,
        system_name=system_name,
    )
    return performance_df, inter_df, x_col, x_label, found_workloads


def _resolve_smooth_window(
    system_name: str,
    smooth_window_by_system: Mapping[str, int] | None,
) -> int:
    windows = smooth_window_by_system or DEFAULT_SMOOTH_WINDOW_BY_SYSTEM
    return int(windows.get(system_name, 1))


def _system_run_combinations(
    system_name: str,
    runs_summary_df: pd.DataFrame,
) -> pd.DataFrame:
    system_runs_df = runs_summary_df.loc[
        runs_summary_df["system"] == system_name,
        ["system", "target_col", "model", "cp_method", "run_key"],
    ].copy()
    if system_runs_df.empty:
        raise ValueError(f"No runs for system={system_name} in runs_summary_df.")
    return system_runs_df.sort_values(_PLOT_COMBINATION_COLS).reset_index(drop=True)


def _lookup_for_system(
    system_name: str,
    config_code_lookup_by_system: Mapping[str, pd.DataFrame],
) -> pd.DataFrame:
    if system_name not in config_code_lookup_by_system:
        raise KeyError(
            f"No config_code lookup for system={system_name}. "
            f"Known: {sorted(config_code_lookup_by_system)}"
        )
    return config_code_lookup_by_system[system_name]


def plot_encoded_ladder_aggregate_for_sample(
    sample_df: pd.DataFrame,
    *,
    lookup_df: pd.DataFrame,
    system_name: str,
    target_col: str,
    model: str,
    cp_method: str,
    smooth_window: int,
    x_axis_mode: PlotXAxisMode = "observed_dense",
    run_key: str = "",
) -> bool:
    """Plot one ladder-aggregate encoded scatter for a single run sample frame.

    Returns:
        ``True`` if a figure was shown, ``False`` if the run was skipped as empty.
    """

    frames = build_encoded_ladder_aggregate_plot_frames(
        sample_df,
        lookup_df=lookup_df,
        system_name=system_name,
        x_axis_mode=x_axis_mode,
        run_key=run_key,
    )
    if frames is None:
        return False

    performance_df, inter_df, x_col, x_label, hue_order = frames
    print()
    print(
        f"Encoded Scatter (Ladder-Agg): {system_name} | {target_col} | "
        f"{cp_method} | {model}"
    )
    print(f"Anzahl Workload-Ladders: {len(hue_order)}")

    plot_scatter_performance_inter(
        performance_df=performance_df,
        inter_df=inter_df,
        hue_col="analysis_workload_ladder",
        hue_order=hue_order,
        system_name=system_name,
        performance_label=f"Mean {target_col}",
        inter_label="Mean Inter",
        legend_title="Workload-Ladder",
        title=(
            f"Mittlerer {target_col}-Wert und Inter | Mixed-Radix | "
            f"{system_name} | {target_col} | {cp_method} | {model}\n"
            f"x = {x_col} | Aggregation: analysis_workload_ladder × config_id | "
            f"Rolling Mean (Fenster={smooth_window})"
        ),
        smooth_window=smooth_window,
        x_col=x_col,
        x_label=x_label,
    )
    return True


def run_encoded_ladder_aggregate_graphs(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    runs_summary_df: pd.DataFrame,
    config_code_lookup_by_system: Mapping[str, pd.DataFrame],
    smooth_window_by_system: Mapping[str, int] | None = None,
    x_axis_mode: PlotXAxisMode = "observed_dense",
) -> None:
    """Scatter + smooth: mean Performance/Inter per ladder × config_id."""

    if system_name not in LADDER_SYSTEMS:
        raise ValueError(
            f"Ladder aggregation only for {sorted(LADDER_SYSTEMS)}, not {system_name}."
        )

    lookup_df = _lookup_for_system(system_name, config_code_lookup_by_system)
    combinations_df = _system_run_combinations(system_name, runs_summary_df)
    smooth_window = _resolve_smooth_window(system_name, smooth_window_by_system)

    print(f"Ladder-Aggregation | {system_name}: {len(combinations_df)} Runs")
    print(f"Rolling-Mean-Fenster: {smooth_window}")
    display(combinations_df[_PLOT_COMBINATION_COLS])

    for combination in combinations_df.itertuples(index=False):
        plot_encoded_ladder_aggregate_for_sample(
            runs[combination.run_key]["data"]["metrics_per_sample_df"],
            lookup_df=lookup_df,
            system_name=system_name,
            target_col=combination.target_col,
            model=combination.model,
            cp_method=combination.cp_method,
            smooth_window=smooth_window,
            x_axis_mode=x_axis_mode,
            run_key=combination.run_key,
        )


def run_encoded_per_ladder_graphs(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    runs_summary_df: pd.DataFrame,
    config_code_lookup_by_system: Mapping[str, pd.DataFrame],
    smooth_window_by_system: Mapping[str, int] | None = None,
    x_axis_mode: PlotXAxisMode = "observed_dense",
) -> None:
    """Scatter + smooth: one plot per ``analysis_workload_ladder``, hue = workload."""

    if system_name not in LADDER_SYSTEMS:
        raise ValueError(
            f"Per-ladder plots only for {sorted(LADDER_SYSTEMS)}, not {system_name}."
        )

    lookup_df = _lookup_for_system(system_name, config_code_lookup_by_system)
    smooth_window = _resolve_smooth_window(system_name, smooth_window_by_system)

    combination_rows: list[dict[str, object]] = []
    for run_row in _system_run_combinations(system_name, runs_summary_df).itertuples(
        index=False
    ):
        sample_df = runs[run_row.run_key]["data"]["metrics_per_sample_df"]
        required_cols = {
            "config_id",
            "workload_id",
            "analysis_workload_ladder",
            "y_true",
            "Inter",
        }
        missing_cols = sorted(required_cols.difference(sample_df.columns))
        if missing_cols:
            raise ValueError(f"{run_row.run_key}: missing columns: {missing_cols}")

        for ladder in sorted(
            sample_df["analysis_workload_ladder"].dropna().unique().tolist()
        ):
            combination_rows.append(
                {
                    "system": run_row.system,
                    "analysis_workload_ladder": ladder,
                    "target_col": run_row.target_col,
                    "cp_method": run_row.cp_method,
                    "model": run_row.model,
                    "run_key": run_row.run_key,
                }
            )

    combinations_df = (
        pd.DataFrame(combination_rows)
        .sort_values(
            ["system", "analysis_workload_ladder", "target_col", "cp_method", "model"]
        )
        .reset_index(drop=True)
    )
    if combinations_df.empty:
        raise ValueError(
            f"No plot combinations for system={system_name} "
            "(analysis_workload_ladder empty?)."
        )

    print(f"Pro Ladder | {system_name}: {len(combinations_df)} Plots")
    print(f"Rolling-Mean-Fenster: {smooth_window}")
    display(
        combinations_df[
            [
                "system",
                "analysis_workload_ladder",
                "target_col",
                "cp_method",
                "model",
            ]
        ]
    )

    for combination in combinations_df.itertuples(index=False):
        sample_df = attach_config_code(
            runs[combination.run_key]["data"]["metrics_per_sample_df"],
            lookup_df,
            system_name=system_name,
        )
        ladder_df = sample_df.loc[
            sample_df["analysis_workload_ladder"]
            == combination.analysis_workload_ladder
        ].copy()

        performance_df = (
            ladder_df[["workload_id", "config_id", "config_code", "y_true"]]
            .rename(columns={"y_true": "y_value"})
            .dropna(subset=["workload_id", "y_value", "config_code"])
        )
        inter_df = (
            ladder_df[["workload_id", "config_id", "config_code", "Inter"]]
            .rename(columns={"Inter": "inter_value"})
            .dropna(subset=["workload_id", "inter_value", "config_code"])
        )
        if performance_df.empty or inter_df.empty:
            print(
                f"Skipping empty combination: {combination.system} | "
                f"{combination.analysis_workload_ladder} | {combination.target_col} | "
                f"{combination.cp_method} | {combination.model}"
            )
            continue

        performance_df, inter_df, x_col, x_label = prepare_plot_x_axis(
            performance_df,
            inter_df,
            x_axis_mode=x_axis_mode,
            system_name=combination.system,
        )

        hue_order = sorted(performance_df["workload_id"].dropna().unique().tolist())
        print()
        print(
            f"Kombination: {combination.system} | "
            f"{combination.analysis_workload_ladder} | "
            f"{combination.target_col} | {combination.cp_method} | "
            f"{combination.model}"
        )
        print(f"Anzahl Workloads: {len(hue_order)}")

        plot_scatter_performance_inter(
            performance_df=performance_df,
            inter_df=inter_df,
            hue_col="workload_id",
            hue_order=hue_order,
            system_name=system_name,
            performance_label=combination.target_col,
            inter_label="Inter",
            legend_title="Workload-ID",
            title=(
                f"{combination.target_col}-Wert und Inter | Mixed-Radix | "
                f"{combination.system} | {combination.analysis_workload_ladder} | "
                f"{combination.target_col} | {combination.cp_method} | "
                f"{combination.model}\n"
                f"x = {x_col} | eine Farbe pro workload_id | "
                f"Rolling Mean (Fenster={smooth_window})"
            ),
            smooth_window=smooth_window,
            x_col=x_col,
            x_label=x_label,
        )


def plot_encoded_selected_workloads_for_sample(
    sample_df: pd.DataFrame,
    *,
    lookup_df: pd.DataFrame,
    system_name: str,
    target_col: str,
    model: str,
    cp_method: str,
    selected_workloads: Sequence[str],
    smooth_window: int,
    x_axis_mode: PlotXAxisMode = "observed_dense",
    run_key: str = "",
) -> bool:
    """Plot one selected-workload encoded scatter for a single run sample frame.

    Returns:
        ``True`` if a figure was shown, ``False`` if the run was skipped.
    """

    frames = build_encoded_selected_workload_plot_frames(
        sample_df,
        lookup_df=lookup_df,
        system_name=system_name,
        selected_workloads=selected_workloads,
        x_axis_mode=x_axis_mode,
        run_key=run_key,
    )
    if frames is None:
        return False

    performance_df, inter_df, x_col, x_label, found_workloads = frames
    print()
    print(
        f"Encoded Scatter (Selected): {system_name} | {target_col} | "
        f"{cp_method} | {model}"
    )
    print(f"Anzahl Workloads: {len(found_workloads)}")

    plot_scatter_performance_inter(
        performance_df=performance_df,
        inter_df=inter_df,
        hue_col="workload_id",
        hue_order=found_workloads,
        system_name=system_name,
        performance_label=target_col,
        inter_label="Inter",
        legend_title="Workload-ID",
        title=(
            f"{target_col}-Wert und Inter | Mixed-Radix | "
            f"{system_name} | {target_col} | {cp_method} | {model}\n"
            f"x = {x_col} | selected workloads | "
            f"Rolling Mean (Fenster={smooth_window})"
        ),
        smooth_window=smooth_window,
        x_col=x_col,
        x_label=x_label,
    )
    return True


def run_encoded_selected_workload_graphs(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    runs_summary_df: pd.DataFrame,
    config_code_lookup_by_system: Mapping[str, pd.DataFrame],
    selected_workloads: Sequence[str] | None = None,
    selected_workloads_by_system: Mapping[str, Sequence[str]] | None = None,
    smooth_window_by_system: Mapping[str, int] | None = None,
    x_axis_mode: PlotXAxisMode = "observed_dense",
) -> None:
    """Scatter + smooth for an explicit workload list (no aggregation).

    Intended for RQ1.2 random-workload views. Workloads default to
    ``DEFAULT_SELECTED_WORKLOADS_BY_SYSTEM`` when neither ``selected_workloads``
    nor ``selected_workloads_by_system`` is provided.
    """

    if selected_workloads is not None:
        workloads = list(selected_workloads)
    else:
        by_system = selected_workloads_by_system or DEFAULT_SELECTED_WORKLOADS_BY_SYSTEM
        if system_name not in by_system:
            raise KeyError(
                f"No selected workloads for system={system_name}. "
                f"Known: {sorted(by_system)}"
            )
        workloads = list(by_system[system_name])

    if not workloads:
        raise ValueError(f"selected_workloads for system={system_name} is empty.")

    lookup_df = _lookup_for_system(system_name, config_code_lookup_by_system)
    combinations_df = _system_run_combinations(system_name, runs_summary_df)
    smooth_window = _resolve_smooth_window(system_name, smooth_window_by_system)

    print(f"Selected workloads | {system_name}: {len(combinations_df)} Runs")
    print(f"Rolling-Mean-Fenster: {smooth_window}")
    print(f"Workloads ({len(workloads)}): {workloads}")
    display(combinations_df[_PLOT_COMBINATION_COLS])

    for combination in combinations_df.itertuples(index=False):
        plot_encoded_selected_workloads_for_sample(
            runs[combination.run_key]["data"]["metrics_per_sample_df"],
            lookup_df=lookup_df,
            system_name=system_name,
            target_col=combination.target_col,
            model=combination.model,
            cp_method=combination.cp_method,
            selected_workloads=workloads,
            smooth_window=smooth_window,
            x_axis_mode=x_axis_mode,
            run_key=combination.run_key,
        )


def _ladders_for_system_runs(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    runs_summary_df: pd.DataFrame,
) -> list[str]:
    """Collect sorted unique ``analysis_workload_ladder`` values for a system."""

    ladders: set[str] = set()
    for run_row in _system_run_combinations(system_name, runs_summary_df).itertuples(
        index=False
    ):
        sample_df = runs[run_row.run_key]["data"]["metrics_per_sample_df"]
        if "analysis_workload_ladder" not in sample_df.columns:
            raise ValueError(
                f"{run_row.run_key}: missing column analysis_workload_ladder."
            )
        ladders.update(
            str(value)
            for value in sample_df["analysis_workload_ladder"].dropna().unique().tolist()
        )
    return sorted(ladders)


def _workload_to_ladder_from_sample_dfs(
    sample_dfs: Sequence[pd.DataFrame],
    *,
    system_name: str,
) -> dict[str, tuple[str, ...]]:
    """Build ``{workload_id: (ladder, ...)}`` from one system's sample frames."""

    if not sample_dfs:
        raise ValueError(f"No sample frames for system={system_name}.")

    ladder_map: dict[str, set[str]] = {}
    for sample_df in sample_dfs:
        required = {"workload_id", "analysis_workload_ladder"}
        missing = sorted(required.difference(sample_df.columns))
        if missing:
            raise ValueError(
                f"{system_name}: sample_df missing columns: {missing}"
            )
        pairs = (
            sample_df[["workload_id", "analysis_workload_ladder"]]
            .dropna()
            .astype(str)
            .drop_duplicates()
        )
        for row in pairs.itertuples(index=False):
            ladder_map.setdefault(str(row.workload_id), set()).add(
                str(row.analysis_workload_ladder)
            )
    if not ladder_map:
        raise ValueError(
            f"{system_name}: no analysis_workload_ladder membership found."
        )
    return {
        workload_id: tuple(sorted(ladders))
        for workload_id, ladders in sorted(ladder_map.items())
    }


def _prepare_rq21_ladder_plot_context(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    runs_summary_df: pd.DataFrame,
    config_code_lookup_by_system: Mapping[str, pd.DataFrame],
    smooth_window_by_system: Mapping[str, int] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, int, list[str], dict[str, tuple[str, ...]]]:
    """Shared setup for RQ2.1 Inter/Spearman ladder orchestration."""

    if system_name not in LADDER_SYSTEMS:
        raise ValueError(
            f"Per-ladder Inter/Spearman grids only for {sorted(LADDER_SYSTEMS)}, "
            f"not {system_name}."
        )

    lookup_df = _lookup_for_system(system_name, config_code_lookup_by_system)
    combinations_df = _system_run_combinations(system_name, runs_summary_df)
    smooth_window = _resolve_smooth_window(system_name, smooth_window_by_system)
    ladders = _ladders_for_system_runs(
        system_name, runs=runs, runs_summary_df=runs_summary_df
    )
    if not ladders:
        raise ValueError(
            f"No analysis_workload_ladder values for system={system_name}."
        )

    sample_dfs = [
        runs[str(run_key)]["data"]["metrics_per_sample_df"]
        for run_key in combinations_df["run_key"].astype(str).tolist()
    ]
    workload_to_ladder = _workload_to_ladder_from_sample_dfs(
        sample_dfs, system_name=system_name
    )
    return lookup_df, combinations_df, smooth_window, ladders, workload_to_ladder


def run_inter_config_and_ladder_spearman_for_system(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    runs_summary_df: pd.DataFrame,
    config_code_lookup_by_system: Mapping[str, pd.DataFrame],
    spearman_output_dir: Path,
    smooth_window_by_system: Mapping[str, int] | None = None,
    x_axis_mode: PlotXAxisMode = "observed_dense",
    inter_config_figure_dir: Path | str | None = None,
    spearman_figure_dir: Path | str | None = None,
    workload_label_formatter: LabelFormatter | None = None,
) -> None:
    """RQ2.1: per ladder Inter 1×4 grid, then ladder-local Spearman 2×2 + table.

    For each ``target × ladder``:
    1) 1×4 Inter Mixed-Radix grid (hue = ``workload_id``) from sample data
    2) 2×2 Inter Spearman heatmaps from persisted RQ1.3 ``all_workloads``
       matrices, restricted to that ladder's workloads (fixed order) plus
       Spearman summary with ``Scope=all`` / ``Scope=adj``

    Optional ``inter_config_figure_dir`` / ``spearman_figure_dir`` write PNGs
    (and Spearman summary CSVs next to the heatmaps).
    Optional ``workload_label_formatter`` remaps plot labels only (legends /
    heatmap tick labels), not summary tables.
    """

    from analysis.spearman_clustermap import (
        reorder_corr_matrix,
        show_spearman_model_cp_heatmap_grid_from_matrices,
    )
    from analysis.spearman_workload_correlation import slugify_path_part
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
    inter_out = (
        Path(inter_config_figure_dir) if inter_config_figure_dir is not None else None
    )
    spearman_out = (
        Path(spearman_figure_dir) if spearman_figure_dir is not None else None
    )
    if inter_out is not None:
        inter_out.mkdir(parents=True, exist_ok=True)
    if spearman_out is not None:
        spearman_out.mkdir(parents=True, exist_ok=True)

    lookup_df, combinations_df, smooth_window, ladders, _workload_to_ladder = (
        _prepare_rq21_ladder_plot_context(
            system_name,
            runs=runs,
            runs_summary_df=runs_summary_df,
            config_code_lookup_by_system=config_code_lookup_by_system,
            smooth_window_by_system=smooth_window_by_system,
        )
    )

    print(
        f"Inter + Ladder-Spearman (pro Ladder) | {system_name}: "
        f"{len(combinations_df)} Runs | {len(ladders)} Ladders"
    )
    print(f"Rolling-Mean-Fenster: {smooth_window}")
    print(f"x_axis_mode: {x_axis_mode}")
    print(f"Ladders: {ladders}")
    print(f"Spearman-Artefakte: {spearman_output_dir}")

    for target_col, target_combos in combinations_df.groupby("target_col", sort=True):
        target_col = str(target_col)

        for ladder in ladders:
            print(f"\n=== Inter | {system_name} | {target_col} | {ladder} ===")
            inter_panels: dict[tuple[str, str], pd.DataFrame] = {}
            spearman_matrix_jobs: list[dict[str, Any]] = []
            hue_order: list[Any] | None = None
            x_col: str | None = None
            x_label: str | None = None

            for combination in target_combos.itertuples(index=False):
                run_info = runs[combination.run_key]
                sample_df = run_info["data"]["metrics_per_sample_df"]
                ladder_mask = sample_df["analysis_workload_ladder"] == ladder
                ladder_sample_df = sample_df.loc[ladder_mask].copy()
                if ladder_sample_df.empty:
                    print(
                        f"Ueberspringe leere Ladder-Slice: {combination.run_key} | "
                        f"{ladder}"
                    )
                    continue

                workloads = sorted(
                    ladder_sample_df["workload_id"].dropna().astype(str).unique().tolist()
                )
                frames = build_encoded_selected_workload_plot_frames(
                    ladder_sample_df,
                    lookup_df=lookup_df,
                    system_name=system_name,
                    selected_workloads=workloads,
                    x_axis_mode=x_axis_mode,
                    run_key=combination.run_key,
                )
                if frames is None:
                    continue

                (
                    _performance_df,
                    encoded_inter_df,
                    encoded_x_col,
                    encoded_x_label,
                    found_workloads,
                ) = frames

                inter_panels[(combination.model, combination.cp_method)] = (
                    encoded_inter_df
                )
                hue_order = found_workloads
                x_col = encoded_x_col
                x_label = encoded_x_label

                try:
                    corr_matrix_df = load_saved_corr_matrix(
                        matrices_dir=matrices_dir,
                        run_key=str(combination.run_key),
                        scope_key=ALL_WORKLOADS_SCOPE,
                        metric_kind=UNCERTAINTY_METRIC_KIND,
                        allow_nan=False,
                    )
                    pvalue_matrix_df = load_saved_pvalue_matrix(
                        matrices_dir=matrices_dir,
                        run_key=str(combination.run_key),
                        scope_key=ALL_WORKLOADS_SCOPE,
                        metric_kind=UNCERTAINTY_METRIC_KIND,
                        allow_nan=True,
                    )
                except (FileNotFoundError, ValueError) as exc:
                    print(
                        f"Ueberspringe Spearman-Matrix | {combination.run_key}: {exc}"
                    )
                    continue

                ladder_entities = [
                    str(workload_id)
                    for workload_id in found_workloads
                    if str(workload_id) in set(corr_matrix_df.index.astype(str))
                ]
                if len(ladder_entities) < 2:
                    print(
                        f"Ueberspringe Spearman-Teilmatrix | {combination.run_key} | "
                        f"{ladder}: <2 Workloads in persistierter Matrix."
                    )
                    continue

                ladder_corr = reorder_corr_matrix(
                    corr_matrix_df,
                    ladder_entities,
                    include_remainder=False,
                )
                ladder_p = reorder_corr_matrix(
                    pvalue_matrix_df,
                    ladder_corr.index.tolist(),
                    include_remainder=False,
                )
                spearman_matrix_jobs.append(
                    {
                        "corr_matrix_df": ladder_corr,
                        "pvalue_matrix_df": ladder_p,
                        "model": str(combination.model),
                        "cp_method": str(combination.cp_method),
                    }
                )

            if not inter_panels:
                print(
                    f"Kein Inter Model×CP-Grid fuer "
                    f"{system_name} | {target_col} | {ladder}"
                )
                continue

            entity_order = [str(w) for w in (hue_order or [])]
            print(
                f"Kombination: {system_name} | {target_col} | {ladder} | "
                f"Anzahl Workloads: {len(entity_order)}"
            )
            inter_save_path = None
            if inter_out is not None:
                inter_save_path = inter_out / (
                    "inter_config_"
                    f"{slugify_path_part(system_name)}_"
                    f"{slugify_path_part(target_col)}_"
                    f"{slugify_path_part(str(ladder))}.png"
                )
            plot_encoded_inter_model_cp_grid(
                panel_by_model_cp=inter_panels,
                hue_col="workload_id",
                hue_order=hue_order or [],
                x_col=x_col or "observed_config_rank",
                x_label=x_label
                or (
                    "beobachtete Konfigurationen in Mixed-Radix-Reihenfolge "
                    "(ohne Luecken)"
                ),
                inter_label="Inter",
                legend_title="Workload-ID",
                title=(
                    f"Inter | Mixed-Radix | Model × CP | "
                    f"{system_name} | {target_col} | {ladder}\n"
                    f"untereinander: Lasso/CV+, Lasso/Split, RF/CV+, RF/Split | "
                    f"Rolling Mean (Fenster={smooth_window})"
                ),
                smooth_window=smooth_window,
                save_path=inter_save_path,
                hue_label_formatter=workload_label_formatter,
            )

            if len(entity_order) < 2 or not spearman_matrix_jobs:
                print(
                    f"Ueberspringe Ladder-Spearman 2x2: "
                    f"{system_name} | {target_col} | {ladder}"
                )
                continue

            print(
                f"\n=== Spearman 2x2 | {system_name} | {target_col} | {ladder} ==="
            )
            spearman_save_path = None
            if spearman_out is not None:
                spearman_save_path = spearman_out / (
                    "spearman_heatmap_ladder_"
                    f"{slugify_path_part(system_name)}_"
                    f"{slugify_path_part(target_col)}_"
                    f"{slugify_path_part(str(ladder))}.png"
                )
            ladder_summary_df = show_spearman_model_cp_heatmap_grid_from_matrices(
                spearman_matrix_jobs,
                system=system_name,
                target_col=target_col,
                entity_order=entity_order,
                metric_label="Inter",
                scope_key=f"ladder::{ladder}",
                show_yticklabels=True,
                save_path=spearman_save_path,
                entity_label_formatter=workload_label_formatter,
            )
            if (
                spearman_save_path is not None
                and ladder_summary_df is not None
                and not ladder_summary_df.empty
            ):
                summary_csv = spearman_save_path.with_name(
                    f"{spearman_save_path.stem}_summary.csv"
                )
                ladder_summary_df.to_csv(summary_csv, index=False)
                print(f"gespeichert: {summary_csv}")


def run_spearman_all_ladders_for_system(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    runs_summary_df: pd.DataFrame,
    config_code_lookup_by_system: Mapping[str, pd.DataFrame],
    spearman_output_dir: Path,
    smooth_window_by_system: Mapping[str, int] | None = None,
    spearman_figure_dir: Path | str | None = None,
) -> None:
    """RQ2.1: all-workload Inter Spearman heatmaps from RQ1.3 matrices.

    For each ``target × model × cp``: one heatmap over all workloads (ladder
    order + rectangles) and a Ladder×Scope (``all`` / ``adj``) summary table.

    Optional ``spearman_figure_dir`` writes PNGs and matching summary CSVs.
    """

    from analysis.spearman_clustermap import (
        show_spearman_uncertainty_heatmap_all_ladders,
    )
    from analysis.spearman_workload_correlation import slugify_path_part

    _lookup_df, combinations_df, _smooth_window, ladders, workload_to_ladder = (
        _prepare_rq21_ladder_plot_context(
            system_name,
            runs=runs,
            runs_summary_df=runs_summary_df,
            config_code_lookup_by_system=config_code_lookup_by_system,
            smooth_window_by_system=smooth_window_by_system,
        )
    )
    spearman_out = (
        Path(spearman_figure_dir) if spearman_figure_dir is not None else None
    )
    if spearman_out is not None:
        spearman_out.mkdir(parents=True, exist_ok=True)

    print(
        f"Spearman (pro Modell×CP, alle Ladders) | {system_name}: "
        f"{len(combinations_df)} Runs | {len(ladders)} Ladders"
    )
    print(f"Ladders: {ladders}")
    print(f"Spearman-Artefakte: {spearman_output_dir}")

    for target_col, target_combos in combinations_df.groupby("target_col", sort=True):
        target_col = str(target_col)
        print(f"\n=== Spearman | {system_name} | {target_col} | alle Ladders ===")
        try:
            split_method = resolve_split_localized_cp(
                target_combos["cp_method"].tolist()
            )
        except ValueError as exc:
            print(f"Ueberspringe Spearman fuer {system_name} | {target_col}: {exc}")
            continue

        cp_cols = [
            ("cv_plus", "CV+"),
            (split_method, "Split-Localized"),
        ]
        job_by_key = {
            (str(row.model), str(row.cp_method)): row
            for row in target_combos.itertuples(index=False)
        }

        for model_key, model_label in MODEL_CP_GRID_MODEL_ROWS:
            for cp_key, cp_label in cp_cols:
                job = job_by_key.get((model_key, cp_key))
                panel_label = f"{model_label} | {cp_label}"
                if job is None:
                    print(
                        f"Ueberspringe fehlende Kombination: "
                        f"{system_name} | {target_col} | {panel_label}"
                    )
                    continue

                spearman_save_path = None
                if spearman_out is not None:
                    spearman_save_path = spearman_out / (
                        "spearman_heatmap_all_ladders_"
                        f"{slugify_path_part(system_name)}_"
                        f"{slugify_path_part(target_col)}_"
                        f"{slugify_path_part(str(job.model))}_"
                        f"{slugify_path_part(str(job.cp_method))}.png"
                    )
                summary_df = show_spearman_uncertainty_heatmap_all_ladders(
                    run_key=str(job.run_key),
                    system=system_name,
                    target_col=target_col,
                    model=str(job.model),
                    cp_method=str(job.cp_method),
                    workload_to_ladder=workload_to_ladder,
                    spearman_output_dir=spearman_output_dir,
                    show_yticklabels=False,
                    save_path=spearman_save_path,
                )
                if (
                    spearman_save_path is not None
                    and summary_df is not None
                    and not summary_df.empty
                ):
                    summary_csv = spearman_save_path.with_name(
                        f"{spearman_save_path.stem}_summary.csv"
                    )
                    summary_df.to_csv(summary_csv, index=False)
                    print(f"gespeichert: {summary_csv}")


def run_inter_and_spearman_grids_per_ladder(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    runs_summary_df: pd.DataFrame,
    config_code_lookup_by_system: Mapping[str, pd.DataFrame],
    spearman_output_dir: Path,
    smooth_window_by_system: Mapping[str, int] | None = None,
    x_axis_mode: PlotXAxisMode = "observed_dense",
    inter_config_figure_dir: Path | str | None = None,
    spearman_figure_dir: Path | str | None = None,
) -> None:
    """Compatibility wrapper: ladder Inter+Spearman, then all-workload Spearman."""

    run_inter_config_and_ladder_spearman_for_system(
        system_name,
        runs=runs,
        runs_summary_df=runs_summary_df,
        config_code_lookup_by_system=config_code_lookup_by_system,
        spearman_output_dir=spearman_output_dir,
        smooth_window_by_system=smooth_window_by_system,
        x_axis_mode=x_axis_mode,
        inter_config_figure_dir=inter_config_figure_dir,
        spearman_figure_dir=spearman_figure_dir,
    )
    run_spearman_all_ladders_for_system(
        system_name,
        runs=runs,
        runs_summary_df=runs_summary_df,
        config_code_lookup_by_system=config_code_lookup_by_system,
        spearman_output_dir=spearman_output_dir,
        smooth_window_by_system=smooth_window_by_system,
        spearman_figure_dir=spearman_figure_dir,
    )
