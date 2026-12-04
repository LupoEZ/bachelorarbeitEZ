"""RQ1.3 grouping helpers: Ward cuts and group character metrics.

Pure computation helpers shared by ``RQ1.3_uq_groups.ipynb`` (and RQ2.1):

- Ward linkage and fixed-``k`` cuts
- Group characters: intra-correlation ``C_G``, level ``L_G``, transfer ratio ``R_G``

Inputs are in-memory DataFrames (Spearman correlation matrix and a metric
profile matrix, typically ``Inter``). Persistence and plotting stay in the
notebooks.

Concept notes: ``analysis_notebooks/rq1.3_dokumentation.md``.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import cut_tree, linkage

# Default parameters for transfer ratios (see rq1.3_dokumentation.md).
# Notebooks may override when calling.
DEFAULT_RATIO_DRAWS = 10
DEFAULT_RATIO_MAX = 10.0
DEFAULT_SEED = 177
DEFAULT_C_MIN = 0.5

# Lesoil-style fixed cluster counts used when describing plotted groups.
FIXED_K_CONFIG: dict[str, dict[str, int]] = {
    "jump3r": {
        "all_workloads": 2,
        "ladder": 2,
    },
    # Mühlbauer non-ladder systems: same coarse cut as jump3r.
    "batik": {
        "all_workloads": 2,
        "ladder": 2,
    },
    "dconvert": {
        "all_workloads": 2,
        "ladder": 2,
    },
    "xz": {
        "all_workloads": 4,
        "ladder": 2,
    },
    "postgresql": {
        "all_workloads": 7,
        "ladder": 3,
    },
}


def slugify_path_part(value: str) -> str:
    """Make a short filesystem-safe path fragment."""

    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value).strip())
    slug = re.sub(r"_+", "_", slug).strip("._-")
    return slug or "unnamed"


def get_fixed_k_for_scope(system: str, scope_key: str) -> int:
    """Return the configured fixed ``k`` for one system/scope combination."""

    if system not in FIXED_K_CONFIG:
        raise KeyError(
            f"Unknown system={system!r}. Known systems: {sorted(FIXED_K_CONFIG)}"
        )

    scope_kind = "ladder" if str(scope_key).startswith("ladder::") else "all_workloads"
    system_config = FIXED_K_CONFIG[system]
    if scope_kind not in system_config:
        raise KeyError(
            f"Missing fixed-k config for system={system!r}, scope_kind={scope_kind!r}."
        )
    return int(system_config[scope_kind])


def build_ward_linkage(corr_matrix_df: pd.DataFrame):
    """Build the shared Ward linkage used by clustermaps and group cuts."""

    return linkage(corr_matrix_df, method="ward")


def cut_groups_from_links(
    links,
    *,
    workloads: list[str],
    n_clusters: int,
) -> dict[int, list[str]]:
    """Cut Ward linkage into ``n_clusters`` and map group_id -> workload ids."""

    if n_clusters < 1:
        raise ValueError(f"n_clusters must be >= 1, got {n_clusters}")
    if n_clusters > len(workloads):
        raise ValueError(
            f"n_clusters={n_clusters} exceeds n_workloads={len(workloads)}"
        )

    labels = cut_tree(links, n_clusters=n_clusters).reshape(-1)
    group_to_members: dict[int, list[str]] = {}
    for workload_id, label in zip(workloads, labels):
        group_id = int(label)
        group_to_members.setdefault(group_id, []).append(str(workload_id))
    return group_to_members


def load_metric_profile_matrix(
    sample_df: pd.DataFrame,
    *,
    system: str,
    scope_key: str,
    workloads: list[str],
    metric_col: str = "y_true",
    run_key: str = "",
) -> pd.DataFrame:
    """Build workload x config matrix for one metric column (e.g. ``y_true``, ``Inter``).

    Args:
        sample_df: ``metrics_per_sample`` rows for one run.
        system: System name (controls xz duplicate handling).
        scope_key: ``all_workloads`` or ``ladder::<name>``.
        workloads: Workload ids in the desired row order.
        metric_col: Column to pivot into the profile matrix.
        run_key: Optional label used only in error messages.

    Returns:
        DataFrame indexed by ``workload_id`` with one column per ``config_id``.
    """

    label = run_key or f"{system} | {scope_key}"
    required_cols = {"workload_id", "config_id", metric_col}
    missing_cols = sorted(required_cols.difference(sample_df.columns))
    if missing_cols:
        raise ValueError(f"{label}: missing columns in sample_df: {missing_cols}")

    working = sample_df.copy()
    if scope_key.startswith("ladder::"):
        if "analysis_workload_ladder" not in working.columns:
            raise ValueError(f"{label}: column analysis_workload_ladder missing.")
        ladder_value = scope_key.split("ladder::", 1)[1]
        working = working.loc[
            working["analysis_workload_ladder"].astype(str) == ladder_value
        ].copy()

    working = working.loc[working["workload_id"].astype(str).isin(workloads)].copy()
    working["workload_id"] = working["workload_id"].astype(str)
    working["config_id"] = working["config_id"].astype(str)

    dup_mask = working.duplicated(["workload_id", "config_id"], keep=False)
    if dup_mask.any():
        # xz base corpora can/sil: same dedup policy as Spearman prep
        if system == "xz":
            working = working.drop_duplicates(["workload_id", "config_id"], keep="first")
        else:
            preview = (
                working.loc[dup_mask, ["workload_id", "config_id"]]
                .drop_duplicates()
                .to_dict(orient="records")
            )
            raise ValueError(
                f"{label}: duplicate workload_id x config_id rows: {preview}"
            )

    profile_df = (
        working.dropna(subset=["workload_id", "config_id", metric_col])
        .pivot(index="workload_id", columns="config_id", values=metric_col)
        .reindex(workloads)
    )
    if profile_df.isna().any().any():
        missing = int(profile_df.isna().sum().sum())
        raise ValueError(
            f"{label}: profile matrix for metric_col={metric_col!r} contains {missing} NaNs."
        )
    return profile_df


def mean_intra_correlation(corr_matrix_df: pd.DataFrame, members: list[str]) -> float:
    """Mean pairwise Spearman correlation inside a group (exclude diagonal)."""

    if len(members) < 2:
        return 1.0

    sub = corr_matrix_df.loc[members, members]
    tri = sub.values[np.triu_indices(len(members), k=1)]
    return float(np.nanmean(tri))


def mean_performance_level(profile_df: pd.DataFrame, members: list[str]) -> float:
    """Mean over workloads of each workload's mean profile value."""

    levels = profile_df.loc[members].mean(axis=1)
    return float(levels.mean())


def mean_performance_ratio(
    profile_df: pd.DataFrame,
    members: list[str],
    *,
    higher_is_better: bool,
    n_draws: int = DEFAULT_RATIO_DRAWS,
    ratio_max: float = DEFAULT_RATIO_MAX,
    rng: np.random.Generator | None = None,
) -> float:
    """Lesoil-style mean transfer ratio inside a group.

    Valid ratios are ``>= 1`` (perfect transfer included). Zero/NaN divisions
    are skipped. There is no upper cap: large ratios stay in the mean so
    homogeneous groups do not collapse to ``NaN``.
    """

    # ``ratio_max`` kept for call-site compatibility; upper bound is not applied.
    _ = ratio_max

    if len(members) < 2:
        return 1.0
    if rng is None:
        rng = np.random.default_rng(DEFAULT_SEED)

    ratios: list[float] = []
    for target in members:
        target_values = profile_df.loc[target]
        if higher_is_better:
            best_target = float(target_values.max())
        else:
            best_target = float(target_values.min())

        draw_ratios: list[float] = []
        for _ in range(n_draws):
            source = str(rng.choice(members))
            source_values = profile_df.loc[source]
            if higher_is_better:
                best_source_config = source_values.idxmax()
            else:
                best_source_config = source_values.idxmin()

            transferred = float(target_values.loc[best_source_config])
            if (
                np.isnan(best_target)
                or np.isnan(transferred)
                or best_target == 0.0
                or transferred == 0.0
            ):
                continue

            if higher_is_better:
                ratio = best_target / transferred
            else:
                ratio = transferred / best_target

            # Perfect transfer (1.0) and large ratios are informative; keep both.
            if np.isfinite(ratio) and ratio >= 1.0:
                draw_ratios.append(float(ratio))

        if draw_ratios:
            ratios.append(float(np.nanmean(draw_ratios)))

    if not ratios:
        return float("nan")
    return float(np.nanmean(ratios))


def compute_group_character_metrics(
    *,
    corr_matrix_df: pd.DataFrame,
    profile_df: pd.DataFrame,
    group_to_members: dict[int, list[str]],
    higher_is_better: bool,
    rng: np.random.Generator | None = None,
    n_draws: int = DEFAULT_RATIO_DRAWS,
    ratio_max: float = DEFAULT_RATIO_MAX,
    c_min: float = DEFAULT_C_MIN,
) -> pd.DataFrame:
    """Compute ``C_G``, ``L_G``, ``R_G`` for each group."""

    if rng is None:
        rng = np.random.default_rng(DEFAULT_SEED)

    rows: list[dict[str, Any]] = []
    for group_id, members in sorted(group_to_members.items()):
        c_g = mean_intra_correlation(corr_matrix_df, members)
        l_g = mean_performance_level(profile_df, members)
        r_g = mean_performance_ratio(
            profile_df,
            members,
            higher_is_better=higher_is_better,
            n_draws=n_draws,
            ratio_max=ratio_max,
            rng=rng,
        )
        rows.append(
            {
                "group_id": int(group_id),
                "n_workloads": len(members),
                "C_G": c_g,
                "L_G": l_g,
                "R_G": r_g,
                "coherent": bool(c_g >= c_min),
            }
        )
    return pd.DataFrame(rows)


def build_fixed_k_group_table(
    *,
    corr_matrix_df: pd.DataFrame,
    profile_df: pd.DataFrame,
    n_clusters: int,
    higher_is_better: bool,
    links=None,
    seed: int = DEFAULT_SEED,
    n_draws: int = DEFAULT_RATIO_DRAWS,
    ratio_max: float = DEFAULT_RATIO_MAX,
) -> pd.DataFrame:
    """Cut Ward tree into a fixed ``k`` and return a display-ready group table.

    Columns: ``group_id``, ``n_workloads``, ``C_G``, ``L_G``, ``R_G``.
    """

    workloads = [str(w) for w in corr_matrix_df.index.tolist()]
    if links is None:
        links = build_ward_linkage(corr_matrix_df)

    group_to_members = cut_groups_from_links(
        links, workloads=workloads, n_clusters=n_clusters
    )
    rng = np.random.default_rng(seed)
    metrics_df = compute_group_character_metrics(
        corr_matrix_df=corr_matrix_df,
        profile_df=profile_df,
        group_to_members=group_to_members,
        higher_is_better=higher_is_better,
        rng=rng,
        n_draws=n_draws,
        ratio_max=ratio_max,
    )

    rows: list[dict[str, Any]] = []
    for _, row in metrics_df.iterrows():
        rows.append(
            {
                "group_id": int(row["group_id"]),
                "n_workloads": int(row["n_workloads"]),
                "C_G": float(row["C_G"]),
                "L_G": float(row["L_G"]),
                "R_G": float(row["R_G"]),
            }
        )
    return pd.DataFrame(rows)
