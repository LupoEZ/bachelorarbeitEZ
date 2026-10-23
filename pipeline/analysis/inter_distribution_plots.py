"""Inter distribution summaries and ladder-scoped Violin/KDE plots (RQ2.1).

Builds tabular Inter overviews and renders one Violin or KDE figure per
``analysis_workload_ladder``, with one series per ``workload_id`` inside that
ladder. Intended for postgresql/xz ladder systems; plotting orchestration stays
in the calling notebook.
"""

from __future__ import annotations

from typing import Sequence

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import display

_LADDER_COMBINATION_COLS: tuple[str, ...] = (
    "system",
    "analysis_workload_ladder",
    "target_col",
    "cp_method",
    "model",
)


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
    """

    prepared = prepare_inter_ladder_df(inter_long_df)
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
    return overview_df


def _combinations_for_system(
    system_df: pd.DataFrame, *, system_name: str
) -> pd.DataFrame:
    """Unique ladder plot combinations for one software system."""

    missing = [c for c in _LADDER_COMBINATION_COLS if c not in system_df.columns]
    if missing:
        raise ValueError(f"Missing combination columns: {missing}")
    if system_df.empty:
        raise ValueError(f"Keine Inter-Werte fuer system={system_name}")

    return (
        system_df[list(_LADDER_COMBINATION_COLS)]
        .drop_duplicates()
        .sort_values(list(_LADDER_COMBINATION_COLS))
        .reset_index(drop=True)
    )


def _filter_combination(
    system_df: pd.DataFrame, combination: object
) -> pd.DataFrame:
    """Filter rows belonging to one ladder×target×model×cp combination."""

    return system_df.loc[
        (system_df["model"] == combination.model)
        & (system_df["cp_method"] == combination.cp_method)
        & (system_df["target_col"] == combination.target_col)
        & (
            system_df["analysis_workload_ladder"]
            == combination.analysis_workload_ladder
        )
    ].copy()


def plot_inter_violins_for_system_by_ladder(
    inter_long_df: pd.DataFrame,
    system_name: str,
    *,
    show_summaries: bool = True,
) -> None:
    """Violinplots: one figure per workload ladder, one violin per workload_id."""

    prepared = prepare_inter_ladder_df(inter_long_df)
    system_df = prepared.loc[prepared["system"] == system_name].copy()
    plot_combinations_df = _combinations_for_system(
        system_df, system_name=system_name
    )

    print(f"Anzahl Plot-Kombinationen ({system_name}): {len(plot_combinations_df)}")
    display(plot_combinations_df)

    for combination in plot_combinations_df.itertuples(index=False):
        combination_df = _filter_combination(system_df, combination)
        if combination_df.empty:
            continue

        workload_order = sorted(
            combination_df["workload_id"].astype(str).unique().tolist()
        )
        summary_df = (
            combination_df.groupby("workload_id", dropna=False)
            .agg(
                n_inter_values=("Inter", "size"),
                inter_min=("Inter", "min"),
                inter_max=("Inter", "max"),
            )
            .reset_index()
            .sort_values("workload_id")
            .reset_index(drop=True)
        )

        print()
        print(
            f"Kombination: {combination.system} | "
            f"{combination.analysis_workload_ladder} | "
            f"{combination.target_col} | {combination.cp_method} | "
            f"{combination.model}"
        )
        print(f"Anzahl Inter-Werte: {len(combination_df)}")
        print(f"Anzahl Workloads: {len(workload_order)}")
        if show_summaries:
            display(summary_df)

        plt.figure(figsize=(max(12, 1.2 * len(workload_order)), 6))
        sns.violinplot(
            data=combination_df,
            x="workload_id",
            y="Inter",
            order=workload_order,
            inner="box",
            density_norm="width",
            linewidth=1,
        )
        plt.xlabel("Workload-ID")
        plt.ylabel("Prozentuale Intervallbreite (Inter)")
        plt.title(
            "Violinplot prozentualer Intervallbreiten | "
            f"{combination.system} | {combination.analysis_workload_ladder} | "
            f"{combination.target_col} | {combination.cp_method} | "
            f"{combination.model}"
        )
        plt.xticks(rotation=45, ha="right")
        plt.tight_layout()
        plt.show()


def plot_inter_kdes_for_system_by_ladder(
    inter_long_df: pd.DataFrame,
    system_name: str,
    *,
    show_summaries: bool = True,
    x_percentile: float = 99.0,
) -> None:
    """KDE plots: one figure per workload ladder, one density per workload_id."""

    prepared = prepare_inter_ladder_df(inter_long_df)
    system_df = prepared.loc[prepared["system"] == system_name].copy()
    plot_combinations_df = _combinations_for_system(
        system_df, system_name=system_name
    )

    print(f"Anzahl Plot-Kombinationen ({system_name}): {len(plot_combinations_df)}")
    display(plot_combinations_df)

    for combination in plot_combinations_df.itertuples(index=False):
        combination_df = _filter_combination(system_df, combination)
        if combination_df.empty:
            continue

        workload_order = sorted(
            combination_df["workload_id"].astype(str).unique().tolist()
        )
        summary_df = (
            combination_df.groupby("workload_id", dropna=False)
            .agg(
                n_inter_values=("Inter", "size"),
                inter_min=("Inter", "min"),
                inter_max=("Inter", "max"),
            )
            .reset_index()
            .sort_values("workload_id")
            .reset_index(drop=True)
        )

        finite_inter = combination_df["Inter"].to_numpy(dtype=float)
        finite_inter = finite_inter[np.isfinite(finite_inter)]
        if finite_inter.size == 0:
            print(
                f"Ungueltige Inter-Werte fuer {combination.system} | "
                f"{combination.analysis_workload_ladder} | {combination.target_col}"
            )
            continue

        x_min = 0.0
        x_max = float(np.nanpercentile(finite_inter, x_percentile))
        if not np.isfinite(x_max) or x_max <= x_min:
            x_max = float(np.nanmax(finite_inter))
            if not np.isfinite(x_max) or x_max <= x_min:
                x_max = x_min + 1e-6

        print()
        print(
            f"Kombination: {combination.system} | "
            f"{combination.analysis_workload_ladder} | "
            f"{combination.target_col} | {combination.cp_method} | "
            f"{combination.model}"
        )
        print(f"Anzahl Inter-Werte: {len(combination_df)}")
        print(f"Anzahl Workloads: {len(workload_order)}")
        print(f"X-Achse: [{x_min:.4g}, {x_max:.4g}] (P{x_percentile:g})")
        if show_summaries:
            display(summary_df)

        plt.figure(figsize=(max(10, 0.4 * len(workload_order) + 8), 5))
        sns.kdeplot(
            data=combination_df,
            x="Inter",
            hue="workload_id",
            hue_order=workload_order,
            common_norm=False,
            fill=False,
            linewidth=1.5,
            warn_singular=False,
        )
        plt.xlim(x_min, x_max)
        plt.xlabel("Prozentuale Intervallbreite (Inter)")
        plt.ylabel("Dichte")
        plt.title(
            "KDE prozentualer Intervallbreiten | "
            f"{combination.system} | {combination.analysis_workload_ladder} | "
            f"{combination.target_col} | {combination.cp_method} | "
            f"{combination.model}"
        )
        plt.tight_layout()
        plt.show()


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
