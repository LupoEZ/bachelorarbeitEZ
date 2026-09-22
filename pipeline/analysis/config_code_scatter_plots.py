"""Performance/Inter plots vs configuration order (rank and Mixed-Radix).

Shared by RQ notebooks that compare configuration effects on Performance
and interval width (``Inter``). Supports:

- Scatter + rolling-mean guide vs Mixed-Radix ``config_code`` / observed-dense rank
- 2x2 comparison grids: ``config_rank`` (left) vs Mixed-Radix (right)

Modes for Mixed-Radix data prep:

- **ladder_aggregate**: mean ``y_true`` / ``Inter`` per
  ``analysis_workload_ladder`` × ``config_id`` (RQ1.2-style)
- **per_ladder**: one figure per ladder, hue = ``workload_id`` (RQ2.1-style)
- **selected_workloads**: no aggregation; filter to an explicit workload list
  (RQ1.2 random-workload style)

Inputs are in-memory run dicts / summary frames plus a
``config_id`` → ``config_code`` lookup from ``analysis.config_mixed_radix``.
Plotting is shown via Matplotlib; orchestration stays in the notebook.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from IPython.display import display

LADDER_SYSTEMS = frozenset({"postgresql", "xz"})
PlotXAxisMode = Literal["config_code", "observed_dense"]

# Shared default across RQ2.3 / planned RQ1.2 / RQ2.1 callers.
DEFAULT_SMOOTH_WINDOW_BY_SYSTEM: dict[str, int] = {
    "jump3r": 25,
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
    """Render dual-axis scatter + rolling-mean lines vs ``config_code``."""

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

    n_groups = len(hue_order)
    fig, (ax_top, ax_bottom) = plt.subplots(2, 1, sharex=True, figsize=(14, 12))

    sns.scatterplot(
        data=performance_df,
        x=x_col,
        y="y_value",
        hue=hue_col,
        hue_order=list(hue_order),
        s=16,
        alpha=0.25,
        legend=False,
        ax=ax_top,
    )
    sns.lineplot(
        data=performance_df,
        x=x_col,
        y="y_value_smooth",
        hue=hue_col,
        hue_order=list(hue_order),
        linewidth=2.0,
        ax=ax_top,
    )
    if system_name in {"jump3r", "xz"}:
        ax_top.set_yscale("log")
    ax_top.set_ylabel(performance_label)
    ax_top.set_xlabel("")
    ax_top.grid(True, axis="y", alpha=0.3)

    sns.scatterplot(
        data=inter_df,
        x=x_col,
        y="inter_value",
        hue=hue_col,
        hue_order=list(hue_order),
        s=16,
        alpha=0.25,
        legend=False,
        ax=ax_bottom,
    )
    sns.lineplot(
        data=inter_df,
        x=x_col,
        y="inter_value_smooth",
        hue=hue_col,
        hue_order=list(hue_order),
        linewidth=2.0,
        legend=False,
        ax=ax_bottom,
    )
    ax_bottom.set_xlabel(x_label)
    ax_bottom.set_ylabel(inter_label)
    ax_bottom.grid(True, axis="y", alpha=0.3)

    handles, labels = ax_top.get_legend_handles_labels()
    if ax_top.legend_ is not None:
        ax_top.legend_.remove()

    fig.legend(
        handles,
        labels,
        title=legend_title,
        bbox_to_anchor=(1.02, 0.98),
        loc="upper left",
        ncol=1 if n_groups <= 12 else 2,
    )
    fig.suptitle(title)
    plt.tight_layout(rect=[0, 0, 0.88, 0.96])
    plt.show()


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
) -> None:
    """Render a 2x2 Performance/Inter grid: config_rank | Mixed-Radix.

    Layout:
        top-left / top-right: Performance
        bottom-left / bottom-right: Inter
        left column: ``config_rank`` lineplots (raw + smooth)
        right column: Mixed-Radix scatter + smooth (``encoded_x_col``)

    Rows share a y-axis; each column shares its x-axis. One figure legend.
    """

    hue_order_list = list(hue_order)
    n_groups = len(hue_order_list)

    rank_performance_df = add_rolling_mean(
        rank_performance_df,
        group_col=hue_col,
        value_col="y_value",
        out_col="y_value_smooth",
        window=rank_smooth_window,
        x_col=rank_x_col,
    )
    rank_inter_df = add_rolling_mean(
        rank_inter_df,
        group_col=hue_col,
        value_col="inter_value",
        out_col="inter_value_smooth",
        window=rank_smooth_window,
        x_col=rank_x_col,
    )
    encoded_performance_df = add_rolling_mean(
        encoded_performance_df,
        group_col=hue_col,
        value_col="y_value",
        out_col="y_value_smooth",
        window=encoded_smooth_window,
        x_col=encoded_x_col,
    )
    encoded_inter_df = add_rolling_mean(
        encoded_inter_df,
        group_col=hue_col,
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

    # Left column: config_rank lineplots (transparent raw + bold smooth).
    sns.lineplot(
        data=rank_performance_df,
        x=rank_x_col,
        y="y_value",
        hue=hue_col,
        hue_order=hue_order_list,
        linewidth=0.8,
        alpha=0.25,
        legend=False,
        ax=ax_perf_rank,
    )
    sns.lineplot(
        data=rank_performance_df,
        x=rank_x_col,
        y="y_value_smooth",
        hue=hue_col,
        hue_order=hue_order_list,
        linewidth=2.0,
        ax=ax_perf_rank,
    )
    sns.lineplot(
        data=rank_inter_df,
        x=rank_x_col,
        y="inter_value",
        hue=hue_col,
        hue_order=hue_order_list,
        linewidth=0.8,
        alpha=0.25,
        legend=False,
        ax=ax_inter_rank,
    )
    sns.lineplot(
        data=rank_inter_df,
        x=rank_x_col,
        y="inter_value_smooth",
        hue=hue_col,
        hue_order=hue_order_list,
        linewidth=2.0,
        legend=False,
        ax=ax_inter_rank,
    )

    # Right column: Mixed-Radix scatter + smooth guide.
    sns.scatterplot(
        data=encoded_performance_df,
        x=encoded_x_col,
        y="y_value",
        hue=hue_col,
        hue_order=hue_order_list,
        s=16,
        alpha=0.25,
        legend=False,
        ax=ax_perf_enc,
    )
    sns.lineplot(
        data=encoded_performance_df,
        x=encoded_x_col,
        y="y_value_smooth",
        hue=hue_col,
        hue_order=hue_order_list,
        linewidth=2.0,
        legend=False,
        ax=ax_perf_enc,
    )
    sns.scatterplot(
        data=encoded_inter_df,
        x=encoded_x_col,
        y="inter_value",
        hue=hue_col,
        hue_order=hue_order_list,
        s=16,
        alpha=0.25,
        legend=False,
        ax=ax_inter_enc,
    )
    sns.lineplot(
        data=encoded_inter_df,
        x=encoded_x_col,
        y="inter_value_smooth",
        hue=hue_col,
        hue_order=hue_order_list,
        linewidth=2.0,
        legend=False,
        ax=ax_inter_enc,
    )

    if system_name in {"jump3r", "xz"}:
        ax_perf_rank.set_yscale("log")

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

    for ax in (ax_perf_rank, ax_perf_enc, ax_inter_rank, ax_inter_enc):
        ax.grid(True, axis="y", alpha=0.3)

    handles, labels = ax_perf_rank.get_legend_handles_labels()
    for ax in (ax_perf_rank, ax_perf_enc, ax_inter_rank, ax_inter_enc):
        if ax.legend_ is not None:
            ax.legend_.remove()

    fig.legend(
        handles,
        labels,
        title=legend_title,
        bbox_to_anchor=(1.02, 0.98),
        loc="upper left",
        ncol=1 if n_groups <= 12 else 2,
    )
    fig.suptitle(title)
    plt.tight_layout(rect=[0, 0, 0.88, 0.96])
    plt.show()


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
