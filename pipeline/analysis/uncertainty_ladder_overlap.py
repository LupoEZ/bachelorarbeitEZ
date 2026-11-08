"""Uncertainty Ward groups vs conceptual workload ladders (RQ2.1).

Loads persisted RQ1.3 Spearman uncertainty matrices (``results/rq1_3_spearman``),
plots fixed-``k`` Ward clustermaps with group brackets (same visual path as
RQ1.3), shows the per-group Spearman summary table, and adds a naive
ladder↔cluster overlap table (max intersection per conceptual ladder).

No KLD. Scope is always ``all_workloads``. Orchestration (system calls) stays
in the notebook.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from IPython.display import display

from analysis.config_code_scatter_plots import (
    MODEL_CP_GRID_MODEL_ROWS,
    resolve_split_localized_cp,
)
from analysis.rq1_3_performance_groups import (
    DEFAULT_SEED,
    FIXED_K_CONFIG,
    build_ward_linkage,
    cut_groups_from_links,
    get_fixed_k_for_scope,
    load_metric_profile_matrix,
    mean_performance_ratio,
)
from analysis.spearman_clustermap import plot_spearman_clustermap_grid
from analysis.spearman_workload_correlation import (
    SPEARMAN_SUMMARY_CORR_COLUMNS,
    SPEARMAN_SUMMARY_EVANS_COLUMNS,
    SPEARMAN_SUMMARY_P_COLUMNS,
    pct_spearman_p_above_threshold,
    slugify_path_part,
    summarize_spearman_corr_distribution,
    summarize_spearman_evans_shares,
)

LADDER_SYSTEMS = frozenset({"postgresql", "xz"})
UNCERTAINTY_METRIC_KIND = "uncertainty"
ALL_WORKLOADS_SCOPE = "all_workloads"


def ensure_rq1_3_spearman_artifacts_available(spearman_output_dir: Path) -> None:
    """Raise if persisted RQ1.3 Spearman artifacts are missing."""

    scope_summary_csv = spearman_output_dir / "scope_summary.csv"
    matrices_dir = spearman_output_dir / "matrices"
    if not spearman_output_dir.exists():
        raise FileNotFoundError(
            f"RQ1.3 Spearman-Output fehlt: {spearman_output_dir}. "
            "Bitte zuerst RQ1.3 Spearman-Berechnung ausfuehren und persistieren."
        )
    if not scope_summary_csv.exists():
        raise FileNotFoundError(
            f"Fehlende Scope-Summary: {scope_summary_csv}. "
            "Bitte zuerst RQ1.3 Spearman-Berechnung ausfuehren."
        )
    if not matrices_dir.exists():
        raise FileNotFoundError(
            f"Fehlender Matrizen-Ordner: {matrices_dir}. "
            "Bitte zuerst RQ1.3 Spearman-Berechnung ausfuehren."
        )


def load_saved_corr_matrix(
    *,
    matrices_dir: Path,
    run_key: str,
    scope_key: str,
    metric_kind: str = UNCERTAINTY_METRIC_KIND,
    allow_nan: bool = False,
) -> pd.DataFrame:
    """Load one persisted Spearman correlation matrix from RQ1.3 artifacts."""

    matrix_path = (
        matrices_dir
        / slugify_path_part(run_key)
        / slugify_path_part(scope_key)
        / f"{metric_kind}_corr_matrix.csv"
    )
    if not matrix_path.exists():
        raise FileNotFoundError(
            f"Fehlende Spearman-Korrelationsmatrix: {matrix_path}. "
            "Bitte zuerst RQ1.3 Spearman-Berechnung ausfuehren."
        )

    corr_matrix_df = pd.read_csv(matrix_path, index_col=0)
    if corr_matrix_df.empty:
        raise ValueError(f"Leere Korrelationsmatrix: {matrix_path}")
    if corr_matrix_df.shape[0] != corr_matrix_df.shape[1]:
        raise ValueError(
            f"Korrelationsmatrix ist nicht quadratisch ({corr_matrix_df.shape}): "
            f"{matrix_path}"
        )
    if list(corr_matrix_df.index.astype(str)) != list(
        corr_matrix_df.columns.astype(str)
    ):
        raise ValueError(
            f"Index und Spalten der Korrelationsmatrix stimmen nicht ueberein: "
            f"{matrix_path}"
        )
    if (not allow_nan) and corr_matrix_df.isna().any().any():
        missing_count = int(corr_matrix_df.isna().sum().sum())
        raise ValueError(
            f"Korrelationsmatrix enthaelt {missing_count} fehlende Werte: "
            f"{matrix_path}."
        )
    corr_matrix_df = corr_matrix_df.copy()
    corr_matrix_df.index = corr_matrix_df.index.astype(str)
    corr_matrix_df.columns = corr_matrix_df.columns.astype(str)
    return corr_matrix_df


def load_saved_pvalue_matrix(
    *,
    matrices_dir: Path,
    run_key: str,
    scope_key: str,
    metric_kind: str = UNCERTAINTY_METRIC_KIND,
    allow_nan: bool = True,
) -> pd.DataFrame:
    """Load one persisted Spearman p-value matrix from RQ1.3 artifacts."""

    matrix_path = (
        matrices_dir
        / slugify_path_part(run_key)
        / slugify_path_part(scope_key)
        / f"{metric_kind}_pvalue_matrix.csv"
    )
    if not matrix_path.exists():
        raise FileNotFoundError(
            f"Fehlende Spearman-p-Wert-Matrix: {matrix_path}. "
            "Bitte zuerst RQ1.3 Spearman-Berechnung ausfuehren."
        )

    pvalue_matrix_df = pd.read_csv(matrix_path, index_col=0)
    if pvalue_matrix_df.empty:
        raise ValueError(f"Leere p-Wert-Matrix: {matrix_path}")
    pvalue_matrix_df.index = pvalue_matrix_df.index.astype(str)
    pvalue_matrix_df.columns = pvalue_matrix_df.columns.astype(str)
    if (not allow_nan) and pvalue_matrix_df.isna().any().any():
        missing_count = int(pvalue_matrix_df.isna().sum().sum())
        raise ValueError(
            f"p-Wert-Matrix enthaelt {missing_count} fehlende Werte: {matrix_path}."
        )
    return pvalue_matrix_df


def build_ladder_to_workloads_map(
    sample_dfs: Sequence[pd.DataFrame],
    *,
    system_name: str,
) -> dict[str, set[str]]:
    """Build ``{ladder: {workload_id, ...}}`` from sample frames of one system.

    Workloads that appear under multiple ladders (e.g. xz ``sil``) are kept in
    every matching ladder set.
    """

    if not sample_dfs:
        raise ValueError(f"No sample frames for system={system_name}.")

    ladder_to_workloads: dict[str, set[str]] = {}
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
            ladder = str(row.analysis_workload_ladder)
            workload = str(row.workload_id)
            ladder_to_workloads.setdefault(ladder, set()).add(workload)

    if not ladder_to_workloads:
        raise ValueError(
            f"{system_name}: no analysis_workload_ladder membership found."
        )
    return dict(sorted(ladder_to_workloads.items()))


def summarize_ladder_cluster_overlap(
    *,
    ladder_to_workloads: Mapping[str, set[str]],
    group_to_members: Mapping[int, Sequence[str]],
    clustered_workloads: Sequence[str],
) -> pd.DataFrame:
    """Naive max-intersection of each conceptual ladder with Ward clusters.

    For every ladder, pick the cluster with the largest
    ``|ladder ∩ cluster ∩ clustered|``. Denominator is the number of ladder
    members that also appear in the clustered workload set (matrix index).
    """

    clustered = {str(w) for w in clustered_workloads}
    rows: list[dict[str, object]] = []

    for ladder in sorted(ladder_to_workloads):
        ladder_members = {
            str(w) for w in ladder_to_workloads[ladder] if str(w) in clustered
        }
        n_ladder = len(ladder_members)
        missing_from_matrix = sorted(
            str(w)
            for w in ladder_to_workloads[ladder]
            if str(w) not in clustered
        )

        best_group_id: int | None = None
        best_overlap = -1
        best_members: list[str] = []
        for group_id, members in group_to_members.items():
            overlap_members = sorted(
                ladder_members.intersection({str(m) for m in members})
            )
            n_overlap = len(overlap_members)
            if n_overlap > best_overlap:
                best_overlap = n_overlap
                best_group_id = int(group_id)
                best_members = overlap_members

        overlap_frac = (
            float(best_overlap) / float(n_ladder) if n_ladder > 0 else float("nan")
        )
        rows.append(
            {
                "Workload-Ladder": ladder,
                "best_group_id": best_group_id,
                "n_overlap": int(best_overlap) if best_overlap >= 0 else 0,
                "n_ladder_in_matrix": n_ladder,
                "overlap_str": f"{max(best_overlap, 0)}/{n_ladder}",
                "overlap_frac": overlap_frac,
                "n_ladder_missing_from_matrix": len(missing_from_matrix),
                "overlap_workloads": ", ".join(best_members),
            }
        )

    return pd.DataFrame(rows)


def _spearman_summary_metric_dict(
    corr_matrix_df: pd.DataFrame,
    pvalue_matrix_df: pd.DataFrame,
) -> dict[str, float]:
    """Lesoil/Evans Spearman metrics for one (sub)matrix."""

    corr_summary = summarize_spearman_corr_distribution(corr_matrix_df)
    evans_shares = summarize_spearman_evans_shares(corr_matrix_df)
    pct_bad_p = pct_spearman_p_above_threshold(pvalue_matrix_df)
    row: dict[str, float] = {str(k): float(v) for k, v in corr_summary.items()}
    row["p > 0.05"] = (
        float("nan") if pd.isna(pct_bad_p) else float(np.round(pct_bad_p, 4))
    )
    for key, value in evans_shares.items():
        row[str(key)] = float(value)
    return row


def build_uncertainty_spearman_summary_table(
    *,
    corr_matrix_df: pd.DataFrame,
    pvalue_matrix_df: pd.DataFrame,
    sample_df: pd.DataFrame,
    system: str,
    scope_key: str,
    run_key: str,
    links,
    n_clusters: int,
) -> pd.DataFrame:
    """Spearman summary + Transfer-Ratio R_G for all workloads and per group."""

    workloads = [str(w) for w in corr_matrix_df.index.tolist()]
    pvalue_aligned = pvalue_matrix_df.loc[workloads, workloads]
    profile_df = load_metric_profile_matrix(
        sample_df,
        system=system,
        scope_key=scope_key,
        workloads=workloads,
        metric_col="Inter",
        run_key=run_key,
    ).reindex(index=workloads)

    def _transfer_ratio(members: list[str]) -> float:
        return float(
            mean_performance_ratio(
                profile_df,
                members,
                higher_is_better=False,
                rng=np.random.default_rng(DEFAULT_SEED),
            )
        )

    rows: list[dict[str, object]] = []
    all_metrics = _spearman_summary_metric_dict(corr_matrix_df, pvalue_aligned)
    rows.append(
        {
            "Gruppe": "alle Workloads",
            "Transfer-Ratio R_G": _transfer_ratio(workloads),
            **all_metrics,
        }
    )

    group_to_members = cut_groups_from_links(
        links,
        workloads=workloads,
        n_clusters=int(n_clusters),
    )
    for group_id in sorted(group_to_members):
        members = [str(w) for w in group_to_members[group_id]]
        group_corr = corr_matrix_df.loc[members, members]
        group_p = pvalue_aligned.loc[members, members]
        group_metrics = _spearman_summary_metric_dict(group_corr, group_p)
        rows.append(
            {
                "Gruppe": f"group_id={int(group_id)}",
                "Transfer-Ratio R_G": _transfer_ratio(members),
                **group_metrics,
            }
        )

    metric_cols = (
        ["Transfer-Ratio R_G"]
        + list(SPEARMAN_SUMMARY_CORR_COLUMNS)
        + list(SPEARMAN_SUMMARY_P_COLUMNS)
        + list(SPEARMAN_SUMMARY_EVANS_COLUMNS)
    )
    table_df = pd.DataFrame(rows)
    ordered_cols = ["Gruppe"] + [c for c in metric_cols if c in table_df.columns]
    return table_df.loc[:, ordered_cols]


def _load_uncertainty_jobs(
    scope_summary_df: pd.DataFrame,
    *,
    system_name: str,
) -> pd.DataFrame:
    """Filter RQ1.3 scope summary to uncertainty / all_workloads for one system."""

    required = {
        "run_key",
        "system",
        "target_col",
        "model",
        "cp_method",
        "scope_key",
        "metric_kind",
        "n_workloads",
    }
    missing = sorted(required.difference(scope_summary_df.columns))
    if missing:
        raise ValueError(f"scope_summary.csv fehlen Spalten: {missing}")

    jobs_df = (
        scope_summary_df.loc[
            (scope_summary_df["system"].astype(str) == system_name)
            & (scope_summary_df["metric_kind"].astype(str) == UNCERTAINTY_METRIC_KIND)
            & (scope_summary_df["scope_key"].astype(str) == ALL_WORKLOADS_SCOPE)
        ]
        .sort_values(["target_col", "model", "cp_method", "run_key"])
        .reset_index(drop=True)
    )
    if jobs_df.empty:
        raise ValueError(
            f"Keine Uncertainty all_workloads Jobs fuer system={system_name} "
            "in RQ1.3 scope_summary.csv."
        )
    return jobs_df


def run_uncertainty_groups_with_ladder_overlap(
    system_name: str,
    *,
    runs: Mapping[str, Any],
    spearman_output_dir: Path,
    show_yticklabels: bool = False,
    output_dir: Path | str | None = None,
) -> None:
    """Per Model×CP: clustermap, Spearman summary, then ladder-overlap table.

    Uses fixed ``k`` from ``FIXED_K_CONFIG[system]['all_workloads']`` and
    persisted RQ1.3 Spearman matrices under ``spearman_output_dir``.

    If ``output_dir`` is set, writes clustermap PNGs plus Spearman-summary and
    ladder-overlap CSVs with matching stems.
    """

    if system_name not in LADDER_SYSTEMS:
        raise ValueError(
            f"Ladder-overlap grouping only for {sorted(LADDER_SYSTEMS)}, "
            f"not {system_name}."
        )

    spearman_output_dir = Path(spearman_output_dir)
    ensure_rq1_3_spearman_artifacts_available(spearman_output_dir)
    matrices_dir = spearman_output_dir / "matrices"
    out_dir = Path(output_dir) if output_dir is not None else None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
    scope_summary_df = pd.read_csv(spearman_output_dir / "scope_summary.csv")
    jobs_df = _load_uncertainty_jobs(scope_summary_df, system_name=system_name)
    n_clusters = get_fixed_k_for_scope(system_name, ALL_WORKLOADS_SCOPE)

    sample_dfs = [
        runs[run_key]["data"]["metrics_per_sample_df"]
        for run_key in sorted(
            {
                str(key)
                for key in jobs_df["run_key"].astype(str).tolist()
                if str(key) in runs
            }
        )
    ]
    missing_runs = sorted(
        {
            str(key)
            for key in jobs_df["run_key"].astype(str).tolist()
            if str(key) not in runs
        }
    )
    if missing_runs:
        raise KeyError(
            f"Runs aus RQ1.3 scope_summary fehlen in runs: {missing_runs}. "
            "Bitte RQ2.1 Datenladen ausfuehren."
        )
    ladder_to_workloads = build_ladder_to_workloads_map(
        sample_dfs, system_name=system_name
    )

    print(
        f"Uncertainty-Gruppierung + Ladder-Overlap | {system_name} | "
        f"scope={ALL_WORKLOADS_SCOPE} | k={n_clusters} | "
        f"{len(jobs_df)} Jobs | {len(ladder_to_workloads)} Ladders"
    )
    print(f"FIXED_K_CONFIG[{system_name}]: {FIXED_K_CONFIG.get(system_name)}")
    display(
        jobs_df[
            ["system", "target_col", "model", "cp_method", "scope_key", "n_workloads"]
        ]
    )

    for target_col, target_jobs in jobs_df.groupby("target_col", sort=True):
        target_col = str(target_col)
        try:
            split_method = resolve_split_localized_cp(
                target_jobs["cp_method"].tolist()
            )
        except ValueError as exc:
            print(f"Ueberspringe {system_name} | {target_col}: {exc}")
            continue

        cp_cols = [
            ("cv_plus", "CV+"),
            (split_method, "Split-Localized"),
        ]
        job_by_key = {
            (str(row.model), str(row.cp_method)): row
            for row in target_jobs.itertuples(index=False)
        }

        for model_key, model_label in MODEL_CP_GRID_MODEL_ROWS:
            for cp_key, cp_label in cp_cols:
                panel_label = f"{model_label} | {cp_label}"
                job = job_by_key.get((model_key, cp_key))
                if job is None:
                    print(
                        f"Ueberspringe fehlende Kombination: "
                        f"{system_name} | {target_col} | {panel_label}"
                    )
                    continue

                context = (
                    f"{system_name} | {target_col} | Inter | {panel_label} | "
                    f"{ALL_WORKLOADS_SCOPE} | k={n_clusters}"
                )
                try:
                    corr_matrix_df = load_saved_corr_matrix(
                        matrices_dir=matrices_dir,
                        run_key=str(job.run_key),
                        scope_key=ALL_WORKLOADS_SCOPE,
                        metric_kind=UNCERTAINTY_METRIC_KIND,
                        allow_nan=False,
                    )
                    if corr_matrix_df.shape[0] < 2:
                        raise ValueError(
                            f"Matrix hat nur {corr_matrix_df.shape[0]} Workload(s)."
                        )
                    pvalue_matrix_df = load_saved_pvalue_matrix(
                        matrices_dir=matrices_dir,
                        run_key=str(job.run_key),
                        scope_key=ALL_WORKLOADS_SCOPE,
                        metric_kind=UNCERTAINTY_METRIC_KIND,
                        allow_nan=True,
                    )
                except (FileNotFoundError, ValueError) as exc:
                    print(f"Ueberspringe Kombination {context}: {exc}")
                    continue

                links = build_ward_linkage(corr_matrix_df)
                workloads = [str(w) for w in corr_matrix_df.index.tolist()]
                group_to_members = cut_groups_from_links(
                    links,
                    workloads=workloads,
                    n_clusters=n_clusters,
                )

                print(f"\n=== {context} ===")
                print(
                    f"Einzel-Betrachtung | Spearman-Clustermap | {context} "
                    f"(n={len(workloads)})"
                )
                artifact_stem = (
                    "uncertainty_group_"
                    f"{slugify_path_part(system_name)}_"
                    f"{slugify_path_part(target_col)}_"
                    f"{slugify_path_part(str(job.model))}_"
                    f"{slugify_path_part(str(job.cp_method))}"
                )
                clustermap_save_path = (
                    None
                    if out_dir is None
                    else out_dir / f"{artifact_stem}_clustermap.png"
                )
                plot_spearman_clustermap_grid(
                    [
                        {
                            "corr_matrix_df": corr_matrix_df,
                            "panel_title": f"{panel_label} (n={len(workloads)})",
                            "links": links,
                            "n_clusters": n_clusters,
                        }
                    ],
                    nrows=1,
                    ncols=1,
                    context=context,
                    show_yticklabels=show_yticklabels,
                    n_clusters=n_clusters,
                    save_path=clustermap_save_path,
                    show=True,
                )

                summary_df = build_uncertainty_spearman_summary_table(
                    corr_matrix_df=corr_matrix_df,
                    pvalue_matrix_df=pvalue_matrix_df,
                    sample_df=runs[str(job.run_key)]["data"]["metrics_per_sample_df"],
                    system=system_name,
                    scope_key=ALL_WORKLOADS_SCOPE,
                    run_key=str(job.run_key),
                    links=links,
                    n_clusters=n_clusters,
                )
                print(
                    f"Einzel-Betrachtung | Spearman-Summary + R_G "
                    f"(alle + Gruppen) | {context}"
                )
                display(summary_df)
                if out_dir is not None:
                    summary_csv = out_dir / f"{artifact_stem}_spearman_summary.csv"
                    summary_df.to_csv(summary_csv, index=False)
                    print(f"gespeichert: {summary_csv}")

                overlap_df = summarize_ladder_cluster_overlap(
                    ladder_to_workloads=ladder_to_workloads,
                    group_to_members=group_to_members,
                    clustered_workloads=workloads,
                )
                print(
                    f"Ladder–Cluster-Overlap (naive max. Schnittmenge) | {context}"
                )
                display(overlap_df)
                if out_dir is not None:
                    overlap_csv = out_dir / f"{artifact_stem}_ladder_overlap.csv"
                    overlap_df.to_csv(overlap_csv, index=False)
                    print(f"gespeichert: {overlap_csv}")
