"""Uncertainty group stability across Model×CP partitions (RQ1.3).

Compares Ward (+ excluded) group assignments for the same system × target ×
scope under multiple Model×CP runs:

- Co-membership ``m_ij``: share of partitions where workloads ``i`` and ``j``
  share a group (values in ``{0, 0.25, 0.5, 0.75, 1}`` for four partitions)
- Pairwise Adjusted Rand Index (ARI) between partitions, plus their mean

Workloads already removed before analysis (data cleanup) are simply absent
from that partition's labels. Stability metrics therefore use the
**intersection** of labeled workloads across partitions.

NaN/constant-Inter exclusions *within* a run may still share one extra group
id in that partition's labels; they only enter stability if they appear in
every compared partition.

Inputs are in-memory label Series / DataFrames. Plotting helpers use
Matplotlib/Seaborn; Jupyter ``display`` is used for summary tables.

Used by ``analysis_notebooks/RQ1_3_uq_groups.ipynb``.
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import display

from analysis.rq1_3_performance_groups import build_ward_linkage, cut_groups_from_links

# Discrete m_ij levels for exactly four Model×CP partitions.
MIJ_LEVELS_FOUR: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0)


def _comb2(n: int | float) -> float:
    """Return ``C(n, 2) = n*(n-1)/2`` (0 if ``n < 2``)."""

    n_f = float(n)
    if n_f < 2.0:
        return 0.0
    return n_f * (n_f - 1.0) / 2.0


def adjusted_rand_index(
    labels_a: Sequence[Any] | np.ndarray | pd.Series,
    labels_b: Sequence[Any] | np.ndarray | pd.Series,
) -> float:
    """Adjusted Rand Index between two labelings of the same objects.

    Implements Hubert & Arabie (1985) via a contingency table. Label ids need
    not match across partitions. Returns 1.0 for identical partitions (up to
    relabeling), ~0 for chance agreement, and can be negative.
    """

    a = np.asarray(labels_a)
    b = np.asarray(labels_b)
    if a.shape != b.shape:
        raise ValueError(
            f"Label length mismatch for ARI: {a.shape} vs {b.shape}."
        )
    n = int(a.size)
    if n < 2:
        return 1.0

    contingency = pd.crosstab(pd.Series(a), pd.Series(b))
    n_ij = contingency.to_numpy(dtype=float)
    sum_comb_nij = float(sum(_comb2(v) for v in n_ij.ravel()))
    sum_comb_a = float(sum(_comb2(v) for v in n_ij.sum(axis=1)))
    sum_comb_b = float(sum(_comb2(v) for v in n_ij.sum(axis=0)))
    comb_n = _comb2(n)
    if comb_n == 0.0:
        return 1.0

    expected = (sum_comb_a * sum_comb_b) / comb_n
    max_index = 0.5 * (sum_comb_a + sum_comb_b)
    denominator = max_index - expected
    if denominator == 0.0:
        # Both partitions put every object in its own singleton (or equivalent).
        return 1.0
    return float((sum_comb_nij - expected) / denominator)


def build_uncertainty_partition_labels(
    *,
    filtered_corr_matrix_df: pd.DataFrame,
    excluded_workloads: Sequence[str],
    n_clusters: int,
    links=None,
) -> pd.Series:
    """Build workload → group_id labels matching the Uncertainty fixed-k cut.

    Ward runs on kept workloads with ``ward_k = n_clusters`` (or
    ``n_clusters - 1`` when any workload is excluded). All excluded workloads
    share one extra group id. Same convention as
    ``build_fixed_k_uncertainty_group_table``.
    """

    if int(n_clusters) < 1:
        raise ValueError(f"n_clusters must be >= 1, got {n_clusters}")
    n_clusters = int(n_clusters)

    excluded = [str(w) for w in excluded_workloads]
    kept = [str(w) for w in filtered_corr_matrix_df.index.astype(str)]
    if not kept:
        raise ValueError("filtered_corr_matrix_df has no workloads for labeling.")

    ward_k = n_clusters - (1 if excluded else 0)
    if ward_k < 1:
        raise ValueError(
            f"Invalid ward_k={ward_k} for n_clusters={n_clusters} with "
            f"{len(excluded)} excluded workload(s)."
        )
    if ward_k > len(kept):
        raise ValueError(
            f"ward_k={ward_k} exceeds kept workloads ({len(kept)})."
        )

    if links is None:
        links = build_ward_linkage(filtered_corr_matrix_df)

    group_to_members = cut_groups_from_links(
        links, workloads=kept, n_clusters=ward_k
    )
    labels: dict[str, int] = {}
    for group_id, members in group_to_members.items():
        for workload_id in members:
            labels[str(workload_id)] = int(group_id)

    if excluded:
        exclusion_group_id = max(group_to_members.keys(), default=-1) + 1
        for workload_id in excluded:
            labels[str(workload_id)] = int(exclusion_group_id)

    return pd.Series(labels, name="group_id").sort_index()


def align_partition_labels(
    partitions: Mapping[str, pd.Series],
) -> tuple[list[str], dict[str, pd.Series]]:
    """Align partitions to a common sorted workload index (intersection).

    Workloads that are missing in any partition (e.g. removed in data cleanup
    for only some Model×CP runs) are dropped from the comparison. They do not
    need a placeholder group id.
    """

    if not partitions:
        raise ValueError("No partitions provided.")

    labeled_sets: list[set[str]] = []
    labeled_maps: dict[str, dict[str, int]] = {}
    for name, series in partitions.items():
        if series.empty:
            raise ValueError(f"Partition {name!r} has empty labels.")
        labeled = {str(w): int(g) for w, g in series.items()}
        labeled_maps[name] = labeled
        labeled_sets.append(set(labeled))

    workloads = sorted(set.intersection(*labeled_sets))
    if not workloads:
        raise ValueError(
            "No common workloads across partitions after intersection; "
            "cannot compute stability metrics."
        )

    aligned: dict[str, pd.Series] = {}
    for name, labeled in labeled_maps.items():
        aligned[name] = pd.Series(
            {w: labeled[w] for w in workloads},
            name=name,
        )
    return workloads, aligned


def build_co_membership_matrix(
    partitions: Mapping[str, pd.Series],
) -> pd.DataFrame:
    """Build symmetric ``m_ij`` matrix over workloads present in all partitions.

    ``m_ij`` = fraction of partitions in which ``i`` and ``j`` share a group.
    Diagonal is 1.0.
    """

    workloads, aligned = align_partition_labels(partitions)
    n_partitions = len(aligned)
    if n_partitions < 1:
        raise ValueError("Need at least one partition for co-membership.")

    label_matrix = np.column_stack(
        [aligned[name].to_numpy(dtype=int) for name in aligned]
    )
    n = len(workloads)
    mij = np.eye(n, dtype=float)
    for i in range(n):
        for j in range(i + 1, n):
            same = float(np.sum(label_matrix[i] == label_matrix[j]))
            value = same / float(n_partitions)
            mij[i, j] = value
            mij[j, i] = value

    return pd.DataFrame(mij, index=workloads, columns=workloads)


def summarize_co_membership_shares(
    mij_df: pd.DataFrame,
    *,
    n_partitions: int | None = None,
    levels: Sequence[float] | None = None,
) -> pd.DataFrame:
    """Share of unique off-diagonal pairs at each discrete ``m_ij`` level.

    Default levels are ``k / n_partitions`` for ``k = 0..n_partitions`` (for four
    partitions: 0, 0.25, 0.5, 0.75, 1). Pass ``levels`` to override.
    """

    if levels is None:
        if n_partitions is None:
            levels = MIJ_LEVELS_FOUR
        else:
            if int(n_partitions) < 1:
                raise ValueError(f"n_partitions must be >= 1, got {n_partitions}")
            n_partitions = int(n_partitions)
            levels = tuple(i / n_partitions for i in range(n_partitions + 1))

    if mij_df.empty or mij_df.shape[0] < 2:
        return pd.DataFrame(
            {
                "m_ij": list(levels),
                "n_pairs": [0] * len(levels),
                "share": [float("nan")] * len(levels),
            }
        )

    # Strict upper triangle: each unordered pair once.
    values = mij_df.to_numpy(dtype=float)
    n = values.shape[0]
    pair_values = values[np.triu_indices(n, k=1)]
    n_pairs = int(pair_values.size)

    rows: list[dict[str, Any]] = []
    for level in levels:
        count = int(np.isclose(pair_values, float(level), rtol=0.0, atol=1e-9).sum())
        rows.append(
            {
                "m_ij": float(level),
                "n_pairs": count,
                "share": float(count / n_pairs) if n_pairs else float("nan"),
            }
        )
    # Catch unexpected continuous values (should not happen with 4 partitions).
    accounted = int(sum(row["n_pairs"] for row in rows))
    if accounted != n_pairs:
        rows.append(
            {
                "m_ij": float("nan"),
                "n_pairs": n_pairs - accounted,
                "share": float((n_pairs - accounted) / n_pairs),
            }
        )
    return pd.DataFrame(rows)


def pairwise_adjusted_rand_table(
    partitions: Mapping[str, pd.Series],
) -> pd.DataFrame:
    """Pairwise ARI for every unordered pair of named partitions."""

    _, aligned = align_partition_labels(partitions)
    names = list(aligned.keys())
    rows: list[dict[str, Any]] = []
    for left, right in combinations(names, 2):
        ari = adjusted_rand_index(aligned[left], aligned[right])
        rows.append(
            {
                "partition_a": left,
                "partition_b": right,
                "ARI": float(ari),
            }
        )
    return pd.DataFrame(rows)


def mean_pairwise_ari(partitions: Mapping[str, pd.Series]) -> float:
    """Mean ARI over all unordered pairs of partitions."""

    table = pairwise_adjusted_rand_table(partitions)
    if table.empty:
        return float("nan")
    return float(table["ARI"].mean())


def plot_co_membership_heatmap(
    mij_df: pd.DataFrame,
    *,
    title: str,
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
    max_labeled: int = 40,
    cmap: str = "Reds",
) -> Any:
    """Plot the co-membership matrix; hide tick labels when ``n`` is large.

    Uses a strict upper-triangle mask (same convention as the Spearman
    clustermaps): only the lower triangle including the diagonal is drawn.
    Default colormap is sequential ``Reds`` (white/light → red) for
    ``m_ij`` in ``[0, 1]`` — analogous to the positive half of the Spearman
    ``vlag`` scale, without a negative direction.
    """

    n = int(mij_df.shape[0])
    show_labels = n <= int(max_labeled)
    fig_w = min(14.0, max(5.0, 0.12 * n + 3.0))
    fig_h = fig_w
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    # Hide redundant upper triangle of the symmetric matrix.
    mask = np.triu(np.ones((n, n), dtype=bool), k=1)
    sns.heatmap(
        mij_df,
        ax=ax,
        mask=mask,
        vmin=0.0,
        vmax=1.0,
        cmap=cmap,
        square=True,
        xticklabels=show_labels,
        yticklabels=show_labels,
        cbar_kws={"label": r"$m_{ij}$"},
    )
    ax.set_title(title, fontsize=11)
    if show_labels:
        plt.setp(ax.get_xticklabels(), rotation=90, ha="center")
        plt.setp(ax.get_yticklabels(), rotation=0)
    else:
        ax.set_xlabel(f"workloads (n={n})")
        ax.set_ylabel(f"workloads (n={n})")

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(save_path, dpi=dpi, bbox_inches="tight")

    if show:
        plt.show()
    plt.close(fig)
    return fig


def show_uncertainty_partition_stability(
    partitions: Mapping[str, pd.Series],
    *,
    context: str,
    save_path: Path | None = None,
    show_heatmap: bool = True,
) -> dict[str, Any]:
    """Compute/display ``m_ij`` shares, pairwise ARI, and optional heatmap.

    Args:
        partitions: Mapping partition name → workload label Series.
        context: Printed header (e.g. system | target | scope | k).
        save_path: Optional PNG path for the co-membership heatmap.
        show_heatmap: If False, only tables are shown.

    Returns:
        Dict with ``mij_df``, ``mij_shares_df``, ``ari_pairs_df``,
        ``mean_ari``, and ``save_path``.
    """

    print(f"Gruppen-Stabilitaet (Co-Membership / ARI) | {context}")
    union_n = len(
        set().union(*(set(s.index.astype(str)) for s in partitions.values()))
    )
    mij_df = build_co_membership_matrix(partitions)
    mij_shares_df = summarize_co_membership_shares(
        mij_df, n_partitions=len(partitions)
    )
    ari_pairs_df = pairwise_adjusted_rand_table(partitions)
    mean_ari = mean_pairwise_ari(partitions)

    print(
        f"Workloads={mij_df.shape[0]} (Intersection; Union war {union_n}) | "
        f"Partitionen={len(partitions)} | "
        f"mittleres Pairwise-ARI={mean_ari:.4f}"
    )
    print("Anteil Workload-Paare je m_ij-Stufe:")
    display(mij_shares_df)
    print("Pairwise ARI (Model×CP-Partitionen):")
    display(ari_pairs_df)

    if show_heatmap:
        plot_co_membership_heatmap(
            mij_df,
            title=f"Co-Membership $m_{{ij}}$\n{context}",
            save_path=save_path,
            show=True,
        )
        if save_path is not None:
            print(f"gespeichert: {save_path}")

    return {
        "mij_df": mij_df,
        "mij_shares_df": mij_shares_df,
        "ari_pairs_df": ari_pairs_df,
        "mean_ari": mean_ari,
        "save_path": save_path,
    }
