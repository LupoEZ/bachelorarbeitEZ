"""RQ1.3 performance grouping: Ward cuts and group character metrics.

Pure computation helpers shared by ``RQ1.3_uq_groups.ipynb``:

- Ward linkage and fixed-``k`` / searched-``k`` cuts
- Group characters: intra-correlation ``C_G``, level ``L_G``, transfer ratio ``R_G``
- Optional relevance comparison between groups (supervisor concept)

Inputs are in-memory DataFrames (Spearman correlation matrix, ``y_true``
profile matrix). Persistence and plotting stay in the notebook.

Concept notes: ``analysis_notebooks/rq1.3_dokumentation.md``.
"""

from __future__ import annotations

import re
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import cut_tree, linkage

# Default parameters for transfer ratios and relevance search
# (see rq1.3_dokumentation.md). Notebooks may override when calling.
DEFAULT_RATIO_DRAWS = 10
DEFAULT_RATIO_MAX = 10.0
DEFAULT_SEED = 177
DEFAULT_EPS = 1e-12
DEFAULT_X_C = 0.15
DEFAULT_X_L = 1.5
DEFAULT_X_R = 0.25
DEFAULT_M = 2
DEFAULT_C_MIN = 0.5

HIGHER_IS_BETTER_TARGETS = frozenset({"throughput"})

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


def target_higher_is_better(target_col: str) -> bool:
    """Return whether larger ``y_true`` values are better for this target."""

    return str(target_col) in HIGHER_IS_BETTER_TARGETS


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


def load_performance_profile_matrix(
    sample_df: pd.DataFrame,
    *,
    system: str,
    scope_key: str,
    workloads: list[str],
    run_key: str = "",
) -> pd.DataFrame:
    """Build workload x config matrix of measured ``y_true`` values."""

    return load_metric_profile_matrix(
        sample_df,
        system=system,
        scope_key=scope_key,
        workloads=workloads,
        metric_col="y_true",
        run_key=run_key,
    )


def mean_intra_correlation(corr_matrix_df: pd.DataFrame, members: list[str]) -> float:
    """Mean pairwise Spearman correlation inside a group (exclude diagonal)."""

    if len(members) < 2:
        return 1.0

    sub = corr_matrix_df.loc[members, members]
    tri = sub.values[np.triu_indices(len(members), k=1)]
    return float(np.nanmean(tri))


def mean_performance_level(profile_df: pd.DataFrame, members: list[str]) -> float:
    """Mean over workloads of each workload's mean ``y_true``."""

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


def build_fixed_k_uncertainty_group_table(
    *,
    filtered_corr_matrix_df: pd.DataFrame,
    profile_df: pd.DataFrame,
    n_clusters: int,
    excluded_workloads: list[str] | None = None,
    higher_is_better: bool = False,
    links=None,
    seed: int = DEFAULT_SEED,
    n_draws: int = DEFAULT_RATIO_DRAWS,
    ratio_max: float = DEFAULT_RATIO_MAX,
) -> pd.DataFrame:
    """Fixed-``k`` uncertainty groups with an optional shared NaN-exclusion group.

    Plot workloads (``filtered_corr_matrix_df``) are cut with Ward into
    ``n_clusters`` groups when nothing was excluded, else into ``n_clusters - 1``
    groups. All excluded workloads form one additional common group with
    ``C_G = NaN`` (correlation undefined / unreliable) while ``L_G`` / ``R_G``
    are still computed from the ``Inter`` profile.

    Columns: ``group_id``, ``n_workloads``, ``C_G``, ``L_G``, ``R_G``,
    ``is_excluded_group``.
    """

    excluded = [str(w) for w in (excluded_workloads or [])]
    kept_workloads = [str(w) for w in filtered_corr_matrix_df.index.tolist()]
    if not kept_workloads:
        raise ValueError("filtered_corr_matrix_df has no workloads left for grouping.")

    ward_k = int(n_clusters) - (1 if excluded else 0)
    if ward_k < 1:
        raise ValueError(
            f"Invalid ward_k={ward_k} for n_clusters={n_clusters} with "
            f"{len(excluded)} excluded workload(s)."
        )
    if ward_k > len(kept_workloads):
        raise ValueError(
            f"ward_k={ward_k} exceeds kept workloads ({len(kept_workloads)})."
        )

    if links is None:
        links = build_ward_linkage(filtered_corr_matrix_df)

    group_to_members = cut_groups_from_links(
        links, workloads=kept_workloads, n_clusters=ward_k
    )

    rng = np.random.default_rng(seed)
    metrics_df = compute_group_character_metrics(
        corr_matrix_df=filtered_corr_matrix_df,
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
                "is_excluded_group": False,
            }
        )

    if excluded:
        exclusion_group_id = max(group_to_members.keys(), default=-1) + 1
        c_g = float("nan")
        l_g = mean_performance_level(profile_df, excluded)
        r_g = mean_performance_ratio(
            profile_df,
            excluded,
            higher_is_better=higher_is_better,
            n_draws=n_draws,
            ratio_max=ratio_max,
            rng=rng,
        )
        rows.append(
            {
                "group_id": int(exclusion_group_id),
                "n_workloads": len(excluded),
                "C_G": c_g,
                "L_G": l_g,
                "R_G": r_g,
                "is_excluded_group": True,
            }
        )

    return pd.DataFrame(rows).sort_values("group_id").reset_index(drop=True)


def compare_group_pair(
    metrics_a: pd.Series,
    metrics_b: pd.Series,
    *,
    x_c: float = DEFAULT_X_C,
    x_l: float = DEFAULT_X_L,
    x_r: float = DEFAULT_X_R,
    m: int = DEFAULT_M,
    eps: float = DEFAULT_EPS,
) -> dict[str, Any]:
    """Apply the three-character difference rule to one group pair."""

    delta_c = abs(float(metrics_a["C_G"]) - float(metrics_b["C_G"]))
    l_a = abs(float(metrics_a["L_G"]))
    l_b = abs(float(metrics_b["L_G"]))
    delta_l = max(l_a, l_b) / (min(l_a, l_b) + eps)

    r_a = float(metrics_a["R_G"])
    r_b = float(metrics_b["R_G"])
    if np.isnan(r_a) or np.isnan(r_b):
        delta_r = float("nan")
        diff_r = False
    else:
        delta_r = abs(r_a - r_b)
        diff_r = bool(delta_r >= x_r)

    diff_c = bool(delta_c >= x_c)
    diff_l = bool(delta_l >= x_l)
    n_diff = int(diff_c) + int(diff_l) + int(diff_r)

    return {
        "delta_C": delta_c,
        "delta_L": delta_l,
        "delta_R": delta_r,
        "diff_C": diff_c,
        "diff_L": diff_l,
        "diff_R": diff_r,
        "n_diff_characters": n_diff,
        "relevantly_different": bool(n_diff >= m),
    }


def evaluate_k_cut(
    *,
    links,
    corr_matrix_df: pd.DataFrame,
    profile_df: pd.DataFrame,
    workloads: list[str],
    k: int,
    higher_is_better: bool,
    rng: np.random.Generator,
    x_c: float = DEFAULT_X_C,
    x_l: float = DEFAULT_X_L,
    x_r: float = DEFAULT_X_R,
    m: int = DEFAULT_M,
    c_min: float = DEFAULT_C_MIN,
    n_draws: int = DEFAULT_RATIO_DRAWS,
    ratio_max: float = DEFAULT_RATIO_MAX,
    eps: float = DEFAULT_EPS,
) -> dict[str, Any]:
    """Evaluate one ``k``-cut: metrics, pairwise comparisons, validity."""

    group_to_members = cut_groups_from_links(links, workloads=workloads, n_clusters=k)
    metrics_df = compute_group_character_metrics(
        corr_matrix_df=corr_matrix_df,
        profile_df=profile_df,
        group_to_members=group_to_members,
        higher_is_better=higher_is_better,
        rng=rng,
        n_draws=n_draws,
        ratio_max=ratio_max,
        c_min=c_min,
    )
    metrics_by_id = metrics_df.set_index("group_id")

    all_coherent = bool(metrics_df["coherent"].all())
    pair_rows: list[dict[str, Any]] = []
    for group_a, group_b in combinations(sorted(group_to_members), 2):
        pair = compare_group_pair(
            metrics_by_id.loc[group_a],
            metrics_by_id.loc[group_b],
            x_c=x_c,
            x_l=x_l,
            x_r=x_r,
            m=m,
            eps=eps,
        )
        pair_rows.append(
            {
                "k": k,
                "group_a": int(group_a),
                "group_b": int(group_b),
                **pair,
            }
        )

    pair_df = pd.DataFrame(pair_rows)
    all_pairs_different = (
        bool(pair_df["relevantly_different"].all()) if not pair_df.empty else False
    )
    valid = bool(all_coherent and all_pairs_different)

    return {
        "k": k,
        "valid": valid,
        "all_coherent": all_coherent,
        "all_pairs_different": all_pairs_different,
        "group_to_members": group_to_members,
        "metrics_df": metrics_df,
        "pair_df": pair_df,
    }


def find_best_performance_grouping(
    *,
    corr_matrix_df: pd.DataFrame,
    profile_df: pd.DataFrame,
    higher_is_better: bool,
    seed: int = DEFAULT_SEED,
    x_c: float = DEFAULT_X_C,
    x_l: float = DEFAULT_X_L,
    x_r: float = DEFAULT_X_R,
    m: int = DEFAULT_M,
    c_min: float = DEFAULT_C_MIN,
    n_draws: int = DEFAULT_RATIO_DRAWS,
    ratio_max: float = DEFAULT_RATIO_MAX,
    eps: float = DEFAULT_EPS,
) -> dict[str, Any]:
    """Search largest valid ``k`` in ``2..floor(n/2)`` on a shared Ward linkage."""

    workloads = [str(w) for w in corr_matrix_df.index.tolist()]
    n_workloads = len(workloads)
    k_max = n_workloads // 2
    links = build_ward_linkage(corr_matrix_df)
    rng = np.random.default_rng(seed)

    evaluated: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None

    if k_max < 2:
        return {
            "links": links,
            "workloads": workloads,
            "k_max": k_max,
            "best_k": None,
            "has_relevant_groups": False,
            "evaluated": evaluated,
            "best_result": None,
        }

    for k in range(2, k_max + 1):
        result = evaluate_k_cut(
            links=links,
            corr_matrix_df=corr_matrix_df,
            profile_df=profile_df,
            workloads=workloads,
            k=k,
            higher_is_better=higher_is_better,
            rng=rng,
            x_c=x_c,
            x_l=x_l,
            x_r=x_r,
            m=m,
            c_min=c_min,
            n_draws=n_draws,
            ratio_max=ratio_max,
            eps=eps,
        )
        evaluated.append(result)
        if result["valid"]:
            best = result
        else:
            # Stop at first invalid cut; keep the last valid best (if any).
            break

    return {
        "links": links,
        "workloads": workloads,
        "k_max": k_max,
        "best_k": None if best is None else int(best["k"]),
        "has_relevant_groups": best is not None,
        "evaluated": evaluated,
        "best_result": best,
    }
