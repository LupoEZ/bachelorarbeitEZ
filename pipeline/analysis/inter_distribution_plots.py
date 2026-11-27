"""Inter distribution summaries and ladder-scoped Violin/KDE plots (RQ2.1).

Builds tabular Inter overviews and renders ladder-scoped distribution figures
per ``system × analysis_workload_ladder × target_col``. Violins use a vertical
4×1 Model×CP grid with shared deep style (``plot_inter_category_violin``)
and y-limits ``[0, data-max·1.05]``; KDEs use a 2×2 Model×CP grid (RQ1.1 layout,
shared panel labels, ``palette="deep"``, x-label ``PIW``).
Intended for postgresql/xz; plotting orchestration stays in the calling notebook.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Sequence

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import display
from matplotlib.axes import Axes

from analysis.spearman_workload_correlation import slugify_path_part

LabelFormatter = Callable[[str], str]
_PLOT_WORKLOAD_LABEL_COL = "_plot_workload_label"

_EW8_PERCENT_PATTERN = re.compile(r"^ew8_p(?P<pct>\d{3})$")

# Display / CSV precision for Inter summary metrics (Mean, quantiles, …).
INTER_SUMMARY_DECIMALS: int = 3

_MODEL_CP_GRID_SCOPE_COLS: tuple[str, ...] = (
    "system",
    "analysis_workload_ladder",
    "target_col",
)
# Top → bottom for the 4×1 violin grids.
_VIOLIN_MODEL_CP_GRID_PANELS: tuple[tuple[str, str, str, str], ...] = (
    ("lasso_regression", "cv_plus", "Lasso-Regression", "CV+"),
    ("random_forest", "cv_plus", "Random Forest", "CV+"),
    ("lasso_regression", "split_localized", "Lasso-Regression", "Split-Localized"),
    ("random_forest", "split_localized", "Random Forest", "Split-Localized"),
)
# Row-major 2×2 for KDE grids (RQ1.1): Lasso top / RF bottom; CV+ left / Split right.
_KDE_MODEL_CP_GRID_PANELS: tuple[tuple[str, str, str, str], ...] = (
    ("lasso_regression", "cv_plus", "Lasso-Regression", "CV+"),
    ("lasso_regression", "split_localized", "Lasso-Regression", "Split-Localized"),
    ("random_forest", "cv_plus", "Random Forest", "CV+"),
    ("random_forest", "split_localized", "Random Forest", "Split-Localized"),
)


def _ew8_workload_percent(workload_id: str) -> int | None:
    """Return enwik8 keep-percent for ``ew8`` / ``ew8_pXXX``, else ``None``."""

    if workload_id == "ew8":
        return 100
    match = _EW8_PERCENT_PATTERN.fullmatch(workload_id)
    if match is None:
        return None
    return int(match.group("pct"))


def order_workload_ids_within_ladder(workload_ids: Sequence[str]) -> list[str]:
    """Order workload ids for side-by-side ladder plots (e.g. violins).

    Lexicographic order is fine for most ladders. For enwik8 variants the bare
    corpus ``ew8`` is 100% and must follow ``ew8_p010`` … ``ew8_p090`` instead
    of sorting before them.
    """

    unique_ids = list(dict.fromkeys(str(workload_id) for workload_id in workload_ids))
    ew8_ids = [
        workload_id
        for workload_id in unique_ids
        if _ew8_workload_percent(workload_id) is not None
    ]
    other_ids = [
        workload_id for workload_id in unique_ids if workload_id not in set(ew8_ids)
    ]
    ew8_ordered = sorted(
        ew8_ids,
        key=lambda workload_id: (
            int(_ew8_workload_percent(workload_id) or 0),
            workload_id,
        ),
    )
    return sorted(other_ids) + ew8_ordered


def prepare_inter_ladder_df(inter_long_df: pd.DataFrame) -> pd.DataFrame:
    """Return Inter rows with non-null ladder and workload identifiers."""

    required = {"Inter", "analysis_workload_ladder", "workload_id", "system"}
    missing = sorted(required.difference(inter_long_df.columns))
    if missing:
        raise ValueError(f"inter_long_df missing columns: {missing}")

    prepared = inter_long_df.dropna(
        subset=["Inter", "analysis_workload_ladder", "workload_id"]
    ).copy()
    if prepared.empty:
        raise ValueError("No Inter values found after dropping NA ladder/workload rows.")
    return prepared


def build_inter_ladder_overview_table(inter_long_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate Inter mean/median per system×target×model×cp×ladder.

    Returns a display-oriented table with German column labels aligned to the
    RQ1.1 overview style, plus ``analysis_workload_ladder``.
    Inter metric columns are rounded to ``INTER_SUMMARY_DECIMALS``.
    """

    prepared = prepare_inter_ladder_df(inter_long_df)
    metric_cols = [
        "Inter-Mean",
        "Inter-Median",
        "Inter-Min",
        "Inter-Max",
        "Inter-Std",
    ]
    overview_df = (
        prepared.groupby(
            [
                "system",
                "target_col",
                "model",
                "cp_method",
                "analysis_workload_ladder",
            ],
            dropna=False,
        )
        .agg(
            n_inter_values=("Inter", "size"),
            n_workloads=("workload_id", "nunique"),
            **{
                "Inter-Mean": ("Inter", "mean"),
                "Inter-Median": ("Inter", "median"),
                "Inter-Min": ("Inter", "min"),
                "Inter-Max": ("Inter", "max"),
                "Inter-Std": ("Inter", "std"),
            },
        )
        .reset_index()
        .rename(
            columns={
                "system": "Software-System",
                "target_col": "Target_Col",
                "model": "Machine-Learning-Modell",
                "cp_method": "Conformal-Prediction-Methode",
                "analysis_workload_ladder": "Workload-Ladder",
            }
        )
        .sort_values(
            [
                "Software-System",
                "Target_Col",
                "Machine-Learning-Modell",
                "Conformal-Prediction-Methode",
                "Workload-Ladder",
            ]
        )
        .reset_index(drop=True)
    )
    overview_df[metric_cols] = overview_df[metric_cols].round(INTER_SUMMARY_DECIMALS)
    return overview_df


def build_inter_per_workload_summary_table(
    scope_data_df: pd.DataFrame,
) -> pd.DataFrame:
    """Aggregate Inter Min/Q1/Median/Q3/Max/Range per model×cp×workload.

    Computes quantiles on the same Inter sample rows already used for the
    violinplot (no separate pipeline artifact). Expects rows for a single
    ``system × analysis_workload_ladder × target_col``. Returns one row per
    Softwaresystem × Target × Modell × CP × Workload-Familie × workload_id.
    ``Inter-Range`` is ``Inter-Max - Inter-Min``. Metric columns are rounded
    to ``INTER_SUMMARY_DECIMALS``.
    """

    required = {
        "system",
        "target_col",
        "model",
        "cp_method",
        "analysis_workload_ladder",
        "workload_id",
        "Inter",
    }
    missing = sorted(required.difference(scope_data_df.columns))
    if missing:
        raise ValueError(
            f"scope_data_df missing columns for per-workload summary: {missing}."
        )

    metric_cols = [
        "Inter-Min",
        "Inter-Q1",
        "Inter-Median",
        "Inter-Q3",
        "Inter-Max",
        "Inter-Range",
    ]
    empty_cols = [
        "Software-System",
        "Target_Col",
        "Machine-Learning-Modell",
        "Conformal-Prediction-Methode",
        "Workload-Ladder",
        "workload_id",
        *metric_cols,
    ]

    working = scope_data_df.dropna(subset=["Inter", "workload_id"]).copy()
    if working.empty:
        return pd.DataFrame(columns=empty_cols)

    summary_df = (
        working.groupby(
            [
                "system",
                "target_col",
                "model",
                "cp_method",
                "analysis_workload_ladder",
                "workload_id",
            ],
            dropna=False,
            sort=False,
        )["Inter"]
        .agg(
            **{
                "Inter-Min": "min",
                "Inter-Q1": lambda s: float(s.quantile(0.25)),
                "Inter-Median": "median",
                "Inter-Q3": lambda s: float(s.quantile(0.75)),
                "Inter-Max": "max",
            }
        )
        .reset_index()
        .rename(
            columns={
                "system": "Software-System",
                "target_col": "Target_Col",
                "model": "Machine-Learning-Modell",
                "cp_method": "Conformal-Prediction-Methode",
                "analysis_workload_ladder": "Workload-Ladder",
            }
        )
    )
    summary_df["workload_id"] = summary_df["workload_id"].astype(str)
    summary_df["Inter-Range"] = summary_df["Inter-Max"] - summary_df["Inter-Min"]
    summary_df[metric_cols] = summary_df[metric_cols].round(INTER_SUMMARY_DECIMALS)
    return (
        summary_df.sort_values(
            [
                "Software-System",
                "Target_Col",
                "Machine-Learning-Modell",
                "Conformal-Prediction-Methode",
                "Workload-Ladder",
                "workload_id",
            ]
        )
        .loc[
            :,
            [
                "Software-System",
                "Target_Col",
                "Machine-Learning-Modell",
                "Conformal-Prediction-Methode",
                "Workload-Ladder",
                "workload_id",
                *metric_cols,
            ],
        ]
        .reset_index(drop=True)
    )


_OVERVIEW_REQUIRED_COLS: tuple[str, ...] = (
    "Software-System",
    "Target_Col",
    "Machine-Learning-Modell",
    "Conformal-Prediction-Methode",
    "Workload-Ladder",
)


def _resolve_split_localized_cp(cp_methods: pd.Series) -> str:
    """Pick the split_localized* variant present in ``cp_methods``."""

    split_methods = sorted(
        {
            str(method)
            for method in cp_methods.dropna().unique()
            if str(method) == "split_localized"
            or str(method).startswith("split_localized_")
        }
    )
    if not split_methods:
        raise ValueError("No split_localized* cp_method found.")
    if len(split_methods) == 1:
        return split_methods[0]
    # Prefer the variant with the most rows when several exist.
    return max(
        split_methods,
        key=lambda method: int((cp_methods.astype(str) == method).sum()),
    )


# Shared Inter-violin look (supervisor Explore style, adapted for light bg):
# deep hue per category, filled bodies; Seaborn defaults for width/inner/linewidth.
INTER_VIOLIN_PALETTE: str = "deep"
INTER_VIOLIN_METRIC_LABEL: str = "PIW"
_MODEL_CP_GRID_ROW_LABELS: tuple[str, str] = (
    "Lasso-Regression",
    "Random Forest",
)
_MODEL_CP_GRID_COL_LABELS: tuple[str, str] = (
    "CV+",
    "Split-Localized-CP",
)


def plot_inter_category_violin(
    data: pd.DataFrame,
    *,
    x_col: str,
    y_col: str = "Inter",
    order: Sequence[str] | None = None,
    ax: Axes | None = None,
) -> Axes:
    """Draw one Inter violin panel with the shared BA visual style.

    Categories on ``x_col`` get distinct deep fills via ``hue=x_col``. Layout
    and axis scaling stay with the caller.
    """

    plot_kwargs: dict[str, object] = {
        "data": data,
        "x": x_col,
        "y": y_col,
        "hue": x_col,
        "fill": True,
        "palette": INTER_VIOLIN_PALETTE,
        "legend": False,
        "dodge": False,
        "ax": ax,
    }
    if order is not None:
        plot_kwargs["order"] = list(order)
        plot_kwargs["hue_order"] = list(order)
    return sns.violinplot(**plot_kwargs)


def shared_inter_ylim_from_values(
    values: np.ndarray | Sequence[float],
    *,
    pad_frac: float = 0.05,
) -> tuple[float, float]:
    """Return shared y-limits as ``[0, data_max · (1 + pad_frac)]``."""

    finite = np.asarray(values, dtype=float)
    finite = finite[np.isfinite(finite)]
    if finite.size == 0:
        raise ValueError("No finite Inter values for shared y-limits.")

    y_max = float(np.nanmax(finite))
    if not np.isfinite(y_max) or y_max < 0.0:
        raise ValueError(f"Invalid Inter data max for shared y-limits: {y_max}")
    if y_max == 0.0:
        y_top = pad_frac if pad_frac > 0.0 else 1e-6
    else:
        y_top = y_max * (1.0 + pad_frac)
    return 0.0, y_top


def apply_shared_inter_ylim(
    axes: Sequence[Axes],
    values: np.ndarray | Sequence[float],
    *,
    pad_frac: float = 0.05,
) -> tuple[float, float]:
    """Set all axes in a grid to the same Inter y-limits ``[0, max·(1+pad)]``."""

    y_min, y_max = shared_inter_ylim_from_values(values, pad_frac=pad_frac)
    axes_list = list(axes)
    if not axes_list:
        raise ValueError("apply_shared_inter_ylim requires at least one axis.")
    axes_list[0].set_ylim(y_min, y_max)
    return y_min, y_max


def label_model_cp_violin_grid_2x2(
    axes: np.ndarray | Sequence[Sequence[Axes]],
    *,
    fig: plt.Figure | None = None,
    row_labels: Sequence[str] = _MODEL_CP_GRID_ROW_LABELS,
    col_labels: Sequence[str] = _MODEL_CP_GRID_COL_LABELS,
    metric_label: str | None = INTER_VIOLIN_METRIC_LABEL,
    metric_labelpad: float = 4.0,
    model_to_metric_gap_points: float = 8.0,
    fontsize: float = 12.0,
) -> None:
    """Label a 2×2 Model×CP grid without a figure suptitle.

    Top row gets column headers (``CV+`` / ``Split-Localized-CP``). Left column
    gets vertical row labels (``Lasso-Regression`` / ``Random Forest``).

    If ``metric_label`` is set (default ``PIW`` for violin grids), it is drawn as
    the left-column y-label and model titles are anchored to its left edge. Pass
    ``metric_label=None`` for heatmap-style grids (no metric y-label; model
    titles are anchored to the axes).

    Spacing (points):
    - ``metric_labelpad``: gap between metric y-label and the y-axis spine
    - ``model_to_metric_gap_points``: gap left of the metric label (or axes when
      ``metric_label`` is ``None``)
    - ``fontsize``: shared size for column titles, metric y-label, and model labels
    """

    _ = fig  # call sites may pass fig; spacing is point-based via the y-label
    axes_arr = np.asarray(axes, dtype=object)
    if axes_arr.shape != (2, 2):
        raise ValueError(
            f"label_model_cp_violin_grid_2x2 expects axes shape (2, 2), "
            f"got {axes_arr.shape}."
        )
    if len(row_labels) != 2 or len(col_labels) != 2:
        raise ValueError("row_labels and col_labels must each have length 2.")

    label_fontsize = float(fontsize)
    for col_idx, col_label in enumerate(col_labels):
        axes_arr[0, col_idx].set_title(col_label, fontsize=label_fontsize)
        axes_arr[1, col_idx].set_title("")

    for row_idx in range(2):
        for col_idx in range(2):
            ax = axes_arr[row_idx, col_idx]
            if col_idx == 0 and metric_label is not None:
                ax.set_ylabel(
                    metric_label,
                    labelpad=metric_labelpad,
                    fontsize=label_fontsize,
                )
            else:
                ax.set_ylabel("")

    for row_idx, row_label in enumerate(row_labels):
        ax = axes_arr[row_idx, 0]
        if metric_label is not None:
            # Anchor to metric label's left edge so the model↔metric gap stays
            # constant across panels with different tick-label widths.
            ax.annotate(
                row_label,
                xy=(0.0, 0.5),
                xycoords=ax.yaxis.label,
                xytext=(-model_to_metric_gap_points, 0.0),
                textcoords="offset points",
                rotation=90,
                va="center",
                ha="right",
                fontsize=label_fontsize,
                annotation_clip=False,
            )
        else:
            ax.annotate(
                row_label,
                xy=(0.0, 0.5),
                xycoords="axes fraction",
                xytext=(-model_to_metric_gap_points, 0.0),
                textcoords="offset points",
                rotation=90,
                va="center",
                ha="right",
                fontsize=label_fontsize,
                annotation_clip=False,
            )


def _slice_overview_for_grid(
    overview_df: pd.DataFrame,
    *,
    system: str,
    ladder: str,
    target_col: str,
    panel_specs: Sequence[tuple[str, str, str, str]],
) -> pd.DataFrame:
    """Return overview rows for one plot grid in panel order.

    Missing Model×CP rows are skipped (e.g. empty panels without Inter values).
    """

    missing = [c for c in _OVERVIEW_REQUIRED_COLS if c not in overview_df.columns]
    if missing:
        raise ValueError(
            "inter_ladder_overview_df missing columns: "
            f"{missing}. Bitte zuerst die Tabellarische Uebersicht ausfuehren."
        )

    sliced_rows: list[pd.DataFrame] = []
    for model_key, cp_key, _model_label, _cp_label in panel_specs:
        match_df = overview_df.loc[
            (overview_df["Software-System"].astype(str) == str(system))
            & (overview_df["Workload-Ladder"].astype(str) == str(ladder))
            & (overview_df["Target_Col"].astype(str) == str(target_col))
            & (overview_df["Machine-Learning-Modell"].astype(str) == str(model_key))
            & (
                overview_df["Conformal-Prediction-Methode"].astype(str)
                == str(cp_key)
            )
        ].copy()
        if not match_df.empty:
            sliced_rows.append(match_df)

    if not sliced_rows:
        return overview_df.iloc[0:0].copy()
    return pd.concat(sliced_rows, ignore_index=True)


def _plot_workload_labels(
    workload_ids: Sequence[str],
    *,
    formatter: LabelFormatter | None,
) -> list[str]:
    """Map raw workload IDs to plot labels (identity when formatter is unset)."""

    if formatter is None:
        return [str(workload_id) for workload_id in workload_ids]
    return [formatter(str(workload_id)) for workload_id in workload_ids]


def plot_inter_violins_for_system_by_ladder(
    inter_long_df: pd.DataFrame,
    system_name: str,
    *,
    overview_df: pd.DataFrame,
    connect_medians: bool = False,
    figure_dir: Path | str | None = None,
    workload_label_formatter: LabelFormatter | None = None,
) -> list[Path]:
    """Violinplots in a 4×1 Model×CP grid per ladder×target.

    Panel order (top → bottom): Lasso/CV+, RF/CV+, Lasso/Split-Localized,
    RF/Split-Localized. Shared y-axis across panels (``[0, data-max·1.05]``).
    One violin per ``workload_id`` inside the ladder (enwik8: ``ew8_p010`` …
    ``ew8_p090``, then full ``ew8``). Visual style via
    ``plot_inter_category_violin`` (deep fill per category). No figure
    suptitle; panel titles keep ``Modell | CP``. Grid tables reuse matching
    rows from ``overview_df`` (tabellarische Inter-Uebersicht).

    When ``connect_medians`` is True, each panel also draws a line through the
    Inter median of every violin (left → right) to ease visual median comparison.
    Default is False so other callers keep the previous look.

    Optional ``workload_label_formatter`` remaps tick labels only; overview
    tables and CSV exports keep machine-readable ``workload_id`` values.

    If ``figure_dir`` is set, each figure is written as PNG
    (``violinplot_{system}_{ladder}_{target}.png``) and a matching
    per-workload Inter summary CSV
    (``..._per_workload.csv``: Min/Q1/Median/Q3/Max/Range per model×cp×workload_id).
    Only the CSV path is printed; the detailed table is not displayed.
    """

    prepared = prepare_inter_ladder_df(inter_long_df)
    system_df = prepared.loc[prepared["system"] == system_name].copy()
    if system_df.empty:
        raise ValueError(f"Keine Inter-Werte fuer Violinplots: system={system_name}")

    split_localized_method = _resolve_split_localized_cp(system_df["cp_method"])
    panel_specs = [
        (
            model_key,
            split_localized_method if cp_kind == "split_localized" else cp_kind,
            model_label,
            cp_label,
        )
        for model_key, cp_kind, model_label, cp_label in _VIOLIN_MODEL_CP_GRID_PANELS
    ]

    scope_df = (
        system_df[list(_MODEL_CP_GRID_SCOPE_COLS)]
        .drop_duplicates()
        .sort_values(list(_MODEL_CP_GRID_SCOPE_COLS))
        .reset_index(drop=True)
    )
    print(f"Anzahl Plot-Kombinationen ({system_name}): {len(scope_df)}")
    print(f"Split-Localized-Variante: {split_localized_method}")

    out_dir = Path(figure_dir) if figure_dir is not None else None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: list[Path] = []

    for scope in scope_df.itertuples(index=False):
        scope_mask = (
            (system_df["analysis_workload_ladder"] == scope.analysis_workload_ladder)
            & (system_df["target_col"] == scope.target_col)
        )
        scope_data_df = system_df.loc[scope_mask].copy()
        if scope_data_df.empty:
            continue

        workload_order = order_workload_ids_within_ladder(
            scope_data_df["workload_id"].astype(str).unique().tolist()
        )
        plot_workload_order = _plot_workload_labels(
            workload_order,
            formatter=workload_label_formatter,
        )
        panel_frames: list[pd.DataFrame] = []

        for model_key, cp_key, model_label, cp_label in panel_specs:
            panel_df = scope_data_df.loc[
                (scope_data_df["model"].astype(str) == model_key)
                & (scope_data_df["cp_method"].astype(str) == cp_key)
            ].copy()
            panel_frames.append(panel_df)

        grid_overview_df = _slice_overview_for_grid(
            overview_df,
            system=str(scope.system),
            ladder=str(scope.analysis_workload_ladder),
            target_col=str(scope.target_col),
            panel_specs=panel_specs,
        )

        print()
        display(grid_overview_df)

        # One CSV per violinplot: Inter stats per model×cp×workload_id (not displayed).
        if out_dir is not None:
            per_workload_df = build_inter_per_workload_summary_table(scope_data_df)
            per_workload_csv = out_dir / (
                "violinplot_"
                f"{slugify_path_part(str(scope.system))}_"
                f"{slugify_path_part(str(scope.analysis_workload_ladder))}_"
                f"{slugify_path_part(str(scope.target_col))}_per_workload.csv"
            )
            per_workload_df.to_csv(per_workload_csv, index=False)
            print(f"Per-Workload-CSV: {per_workload_csv}")

        n_workloads = max(len(workload_order), 1)
        fig, axes = plt.subplots(
            nrows=4,
            ncols=1,
            figsize=(max(12.0, 1.2 * n_workloads), 16.0),
            sharex=True,
            sharey=True,
            constrained_layout=True,
        )

        panel_inter_values: list[np.ndarray] = []
        for ax, panel_df, (_, _, model_label, cp_label) in zip(
            axes, panel_frames, panel_specs
        ):
            ax.set_title(f"{model_label} | {cp_label}")
            if panel_df.empty:
                ax.text(
                    0.5,
                    0.5,
                    "Keine Daten",
                    ha="center",
                    va="center",
                    transform=ax.transAxes,
                )
                ax.set_xticks([])
                ax.set_ylabel(INTER_VIOLIN_METRIC_LABEL)
                continue

            panel_inter_values.append(panel_df["Inter"].to_numpy())
            # Plot-only labels; keep raw workload_id for medians/tables/CSV.
            plot_df = panel_df.copy()
            plot_df[_PLOT_WORKLOAD_LABEL_COL] = _plot_workload_labels(
                plot_df["workload_id"].astype(str).tolist(),
                formatter=workload_label_formatter,
            )
            plot_inter_category_violin(
                plot_df,
                x_col=_PLOT_WORKLOAD_LABEL_COL,
                order=plot_workload_order,
                ax=ax,
            )
            if connect_medians:
                # Overlay left-to-right median trend across categorical violin positions.
                median_by_workload = (
                    panel_df.groupby(panel_df["workload_id"].astype(str), dropna=False)[
                        "Inter"
                    ]
                    .median()
                    .reindex(workload_order)
                )
                ax.plot(
                    np.arange(len(workload_order)),
                    median_by_workload.to_numpy(dtype=float),
                    color="black",
                    linewidth=1.5,
                    marker="o",
                    markersize=4,
                    zorder=5,
                )
            ax.set_xlabel("")
            ax.set_ylabel(INTER_VIOLIN_METRIC_LABEL)
            ax.tick_params(axis="x", labelrotation=45)
            for tick in ax.get_xticklabels():
                tick.set_ha("right")

        # Align shared y-lim across all panels: data min/max ±5%.
        if panel_inter_values:
            apply_shared_inter_ylim(axes, np.concatenate(panel_inter_values))

        axes[-1].set_xlabel("Workload-ID")
        if out_dir is not None:
            save_path = out_dir / (
                "violinplot_"
                f"{slugify_path_part(str(scope.system))}_"
                f"{slugify_path_part(str(scope.analysis_workload_ladder))}_"
                f"{slugify_path_part(str(scope.target_col))}.png"
            )
            fig.savefig(save_path, dpi=200, bbox_inches="tight")
            saved_paths.append(save_path)
            print(f"gespeichert: {save_path}")
        plt.show()
        plt.close(fig)

    return saved_paths


def _shared_inter_xlim(
    values: np.ndarray, *, x_percentile: float
) -> tuple[float, float]:
    """Return ``[0, P_x]`` x-limits for Inter densities; fall back to max."""

    finite_inter = np.asarray(values, dtype=float)
    finite_inter = finite_inter[np.isfinite(finite_inter)]
    if finite_inter.size == 0:
        raise ValueError("No finite Inter values for KDE x-limits.")

    x_min = 0.0
    x_max = float(np.nanpercentile(finite_inter, x_percentile))
    if not np.isfinite(x_max) or x_max <= x_min:
        x_max = float(np.nanmax(finite_inter))
        if not np.isfinite(x_max) or x_max <= x_min:
            x_max = x_min + 1e-6
    return x_min, x_max


def plot_inter_kdes_for_system_by_ladder(
    inter_long_df: pd.DataFrame,
    system_name: str,
    *,
    overview_df: pd.DataFrame,
    x_percentile: float = 99.0,
    figure_dir: Path | str | None = None,
    workload_label_formatter: LabelFormatter | None = None,
) -> list[Path]:
    """KDE plots in a 2×2 Model×CP grid per ladder×target (RQ1.1 layout).

    Visual style follows RQ1.1 (filled KDE, ``palette="deep"``, ``cut=0``,
    clipped to shared x-lim). No figure suptitle; panel labels match the
    shared 2×2 helper (CP titles on top, vertical model titles on the left,
    y-label ``Dichte``, x-label ``PIW``). Shared y-lim is derived from all
    four panels (including Lasso/CV+) and then applied to the whole grid.
    Grid tables reuse matching rows from ``overview_df``.

    Optional ``workload_label_formatter`` remaps legend labels only; overview
    tables keep machine-readable ``workload_id`` values.

    If ``figure_dir`` is set, each figure is written as PNG:
    ``kde_{system}_{ladder}_{target}.png``.
    """

    prepared = prepare_inter_ladder_df(inter_long_df)
    system_df = prepared.loc[prepared["system"] == system_name].copy()
    if system_df.empty:
        raise ValueError(f"Keine Inter-Werte fuer KDE-Plots: system={system_name}")

    split_localized_method = _resolve_split_localized_cp(system_df["cp_method"])
    panel_specs = [
        (
            model_key,
            split_localized_method if cp_kind == "split_localized" else cp_kind,
            model_label,
            cp_label,
        )
        for model_key, cp_kind, model_label, cp_label in _KDE_MODEL_CP_GRID_PANELS
    ]
    scope_df = (
        system_df[list(_MODEL_CP_GRID_SCOPE_COLS)]
        .drop_duplicates()
        .sort_values(list(_MODEL_CP_GRID_SCOPE_COLS))
        .reset_index(drop=True)
    )
    print(f"Anzahl Plot-Kombinationen ({system_name}): {len(scope_df)}")
    print(f"Split-Localized-Variante: {split_localized_method}")
    print("Y-Achsen-Skalierung gemeinsam über alle 4 Panels (inkl. Lasso/CV+).")

    out_dir = Path(figure_dir) if figure_dir is not None else None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: list[Path] = []

    for scope in scope_df.itertuples(index=False):
        scope_mask = (
            (system_df["analysis_workload_ladder"] == scope.analysis_workload_ladder)
            & (system_df["target_col"] == scope.target_col)
        )
        scope_data_df = system_df.loc[scope_mask].copy()
        if scope_data_df.empty:
            continue

        workload_order = sorted(
            scope_data_df["workload_id"].astype(str).unique().tolist()
        )
        plot_workload_order = _plot_workload_labels(
            workload_order,
            formatter=workload_label_formatter,
        )
        panel_frames: list[pd.DataFrame] = []

        for model_key, cp_key, model_label, cp_label in panel_specs:
            panel_df = scope_data_df.loc[
                (scope_data_df["model"].astype(str) == model_key)
                & (scope_data_df["cp_method"].astype(str) == cp_key)
            ].copy()
            panel_frames.append(panel_df)

        try:
            x_min, x_max = _shared_inter_xlim(
                scope_data_df["Inter"].to_numpy(dtype=float),
                x_percentile=x_percentile,
            )
        except ValueError:
            print(
                f"Ungueltige Inter-Werte fuer {scope.system} | "
                f"{scope.analysis_workload_ladder} | {scope.target_col}"
            )
            continue

        finite_inter = scope_data_df["Inter"].to_numpy(dtype=float)
        finite_inter = finite_inter[np.isfinite(finite_inter)]
        n_above_px = int(np.sum(finite_inter > x_max)) if finite_inter.size else 0
        pct_above_px = (
            100.0 * n_above_px / finite_inter.size if finite_inter.size else 0.0
        )

        grid_overview_df = _slice_overview_for_grid(
            overview_df,
            system=str(scope.system),
            ladder=str(scope.analysis_workload_ladder),
            target_col=str(scope.target_col),
            panel_specs=panel_specs,
        )

        print()
        display(grid_overview_df)

        fig, axes = plt.subplots(
            nrows=2,
            ncols=2,
            figsize=(16, 10),
            sharex=True,
            # Independent y during draw; shared ylim applied after all panels.
            sharey=False,
            constrained_layout=True,
        )

        legend_handles = None
        legend_labels = None
        for panel_idx, (panel_df, (_, _, _model_label, _cp_label)) in enumerate(
            zip(panel_frames, panel_specs)
        ):
            row_idx, col_idx = divmod(panel_idx, 2)
            ax = axes[row_idx, col_idx]
            if panel_df.empty:
                ax.text(
                    0.5,
                    0.5,
                    "Keine Daten",
                    ha="center",
                    va="center",
                    transform=ax.transAxes,
                )
                ax.set_xlabel(INTER_VIOLIN_METRIC_LABEL if row_idx == 1 else "")
                continue

            create_legend = legend_handles is None
            # Plot-only legend labels; keep raw workload_id elsewhere.
            plot_df = panel_df.copy()
            plot_df[_PLOT_WORKLOAD_LABEL_COL] = _plot_workload_labels(
                plot_df["workload_id"].astype(str).tolist(),
                formatter=workload_label_formatter,
            )
            sns.kdeplot(
                data=plot_df,
                x="Inter",
                hue=_PLOT_WORKLOAD_LABEL_COL,
                hue_order=plot_workload_order,
                fill=True,
                alpha=0.3,
                common_norm=False,
                cut=0,
                clip=(x_min, x_max),
                palette=INTER_VIOLIN_PALETTE,
                warn_singular=False,
                legend=create_legend,
                ax=ax,
            )
            if create_legend and ax.get_legend() is not None:
                legend = ax.get_legend()
                legend_handles = list(legend.legend_handles)
                legend_labels = [text.get_text() for text in legend.texts]
                legend.remove()

            ax.set_xlabel(INTER_VIOLIN_METRIC_LABEL if row_idx == 1 else "")

        label_model_cp_violin_grid_2x2(axes, fig=fig, metric_label="Dichte")
        axes[0, 0].set_xlim(x_min, x_max)

        # Shared y-lim from all panels (including Lasso/CV+).
        y_max = 0.0
        for ax in axes.flat:
            _, top = ax.get_ylim()
            if np.isfinite(top):
                y_max = max(y_max, float(top))
        if y_max > 0.0:
            for ax in axes.flat:
                ax.set_ylim(0.0, y_max * 1.05)

        if legend_handles is not None and legend_labels is not None:
            axes[0, 1].legend(
                legend_handles,
                legend_labels,
                title="Workload-ID",
                loc="upper right",
                frameon=True,
            )

        print(
            f"x-lim [0, P{x_percentile:g}={x_max:.4g}] | "
            f"{n_above_px} Werte ({pct_above_px:.1f}%) oberhalb ausgeblendet | "
            f"y-lim aus allen 4 Panels (inkl. Lasso/CV+)"
        )
        if out_dir is not None:
            save_path = out_dir / (
                "kde_"
                f"{slugify_path_part(str(scope.system))}_"
                f"{slugify_path_part(str(scope.analysis_workload_ladder))}_"
                f"{slugify_path_part(str(scope.target_col))}.png"
            )
            fig.savefig(save_path, dpi=200, bbox_inches="tight")
            saved_paths.append(save_path)
            print(f"gespeichert: {save_path}")
        plt.show()
        plt.close(fig)

    return saved_paths


def build_workload_to_ladder_map(
    inter_long_df: pd.DataFrame,
    *,
    systems: Sequence[str] | None = None,
) -> dict[str, dict[str, tuple[str, ...]]]:
    """Build ``{system: {workload_id: (ladder, ...)}}`` membership from Inter rows.

    Most workloads map to exactly one ``analysis_workload_ladder``. xz base corpora
    such as ``sil`` can legitimately belong to multiple ladders (duplicate rows
    across ladders before KLD deduplication). Those workloads keep the full
    membership tuple (sorted). Callers that need a single display ladder should
    use the lexicographic first entry.
    """

    prepared = prepare_inter_ladder_df(inter_long_df)
    if systems is not None:
        allowed = {str(s) for s in systems}
        prepared = prepared.loc[prepared["system"].astype(str).isin(allowed)].copy()

    mapping: dict[str, dict[str, tuple[str, ...]]] = {}
    for system, system_df in prepared.groupby("system", dropna=False):
        system_key = str(system)
        pairs = (
            system_df[["workload_id", "analysis_workload_ladder"]]
            .dropna()
            .astype(str)
            .drop_duplicates()
        )
        system_map: dict[str, tuple[str, ...]] = {}
        multi_ladder_workloads: dict[str, tuple[str, ...]] = {}
        for workload_id, ladder_series in pairs.groupby("workload_id")[
            "analysis_workload_ladder"
        ]:
            ladders = tuple(sorted({str(value) for value in ladder_series.tolist()}))
            workload_key = str(workload_id)
            system_map[workload_key] = ladders
            if len(ladders) > 1:
                multi_ladder_workloads[workload_key] = ladders

        if multi_ladder_workloads:
            print(
                f"{system_key}: multi-ladder workloads (kept in all member ladders; "
                f"heatmap primary = first name): {multi_ladder_workloads}"
            )
        mapping[system_key] = system_map
    return mapping
