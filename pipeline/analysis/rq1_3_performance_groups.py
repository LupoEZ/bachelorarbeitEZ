"""RQ1.3 grouping helpers: Ward linkage and fixed-``k`` cuts.

Pure computation helpers shared by ``RQ1_3_uq_groups.ipynb`` and clustermap /
stability plotting:

- Ward linkage
- Fixed-``k`` cuts via ``FIXED_K_CONFIG``

Inputs are in-memory Spearman correlation matrices. Persistence and plotting
stay in the notebooks / plot helpers.

Concept notes: ``analysis_notebooks/rq1.3_dokumentation.md``.
"""

from __future__ import annotations

import pandas as pd
from scipy.cluster.hierarchy import cut_tree, linkage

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
