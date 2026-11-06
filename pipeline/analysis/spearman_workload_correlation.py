"""Pairwise Spearman correlation between workloads over shared configurations.

Reusable helpers for RQ notebooks under ``analysis_notebooks/``:

- Prepare one metric value per ``(workload_id, config_id)``
- Build entity frames that match line-plot grouping (raw or ladder means)
- Compute pairwise Spearman correlations (and p-values)
- Rebuild symmetric entity x entity matrices
- Summarize off-diagonal correlation distributions (Lesoil RQ1-style)
- Compact thesis tables and mean aggregations (CP / model / system)
- Optionally persist pairwise tables, matrices, and run metadata
- Filter incomplete correlation matrices for Ward clustermaps
  (aggressive any-NaN drop vs. diagonal-first for uncertainty)

Inputs are in-memory DataFrames from the shared notebook ``runs`` object
(``metrics_per_sample_df``). Callers choose scopes (all workloads, ladders,
ladder aggregates, or arbitrary workload-id lists) and output directories
per notebook.

xz base corpora ``can``/``sil`` may be deduplicated in a local copy before
correlation (same policy as workload KLD / RQ1.1: validate via
``analysis_workload_ladder``, then drop duplicates).
"""

from __future__ import annotations

import json
import platform
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

# Default metric kinds used by RQ1.3 (and reusable elsewhere).
DEFAULT_METRIC_COLUMNS: dict[str, str] = {
    "performance": "y_true",
    "uncertainty": "Inter",
}

_XZ_BASE_CORPORA = frozenset({"can", "sil"})


def slugify_path_part(value: str) -> str:
    """Make a short filesystem-safe path fragment."""

    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value).strip())
    slug = re.sub(r"_+", "_", slug).strip("._-")
    return slug or "unnamed"


def _deduplicate_xz_base_corpora(metric_df: pd.DataFrame, *, label: str) -> pd.DataFrame:
    """Drop known xz can/sil duplicates after validating analysis-ladder provenance.

    Same policy as ``workload_kld._deduplicate_xz_base_corpora``: duplicates must
    come from base corpora and stem from at least two ``analysis_workload_ladder``
    values (xz ladder expansion of ``sil_base`` / ``can_base``).
    """

    dup_mask = metric_df.duplicated(["workload_id", "config_id"], keep=False)
    if not dup_mask.any():
        return metric_df

    dup_df = metric_df.loc[dup_mask].copy()
    duplicate_workloads = set(dup_df["workload_id"].dropna().astype(str).unique())
    unexpected = sorted(duplicate_workloads.difference(_XZ_BASE_CORPORA))
    if unexpected:
        raise ValueError(
            f"{label}: unexpected duplicate workload_id x config_id rows outside xz base "
            f"corpora can/sil: {unexpected}"
        )

    if "analysis_workload_ladder" not in dup_df.columns:
        raise ValueError(
            f"{label}: xz duplicates require column 'analysis_workload_ladder' for validation."
        )

    ladder_counts = (
        dup_df.groupby(["workload_id", "config_id"])["analysis_workload_ladder"]
        .nunique(dropna=False)
        .to_dict()
    )
    invalid = {key: int(value) for key, value in ladder_counts.items() if int(value) < 2}
    if invalid:
        raise ValueError(
            f"{label}: expected duplicated xz base corpora rows to stem from at least two "
            f"analysis_workload_ladder values, got: {invalid}"
        )

    n_before = int(len(metric_df))
    deduped_df = metric_df.drop_duplicates(["workload_id", "config_id"], keep="first")
    n_removed = n_before - int(len(deduped_df))
    print(
        f"Hinweis {label}: "
        f"{n_removed} xz-Basis-Corpus-Duplikate (can/sil) aus der Kopie entfernt."
    )
    return deduped_df.sort_values(["workload_id", "config_id"]).reset_index(drop=True)


def prepare_scope_metric_df(
    scope_df: pd.DataFrame,
    *,
    system: str,
    metric_kind: str,
    metric_col: str,
    run_key: str,
    scope_key: str,
) -> pd.DataFrame:
    """Prepare one metric table with one value per workload/config pair.

    For xz, known base-corpus duplicates (can/sil appearing twice via different
    ``analysis_workload_ladder`` assignments) are removed from a local copy,
    matching the KLD / RQ1.1 policy.
    """

    label = f"{run_key} | {scope_key} | {metric_kind}"
    required_cols = {"workload_id", "config_id", metric_col}
    missing_cols = sorted(required_cols.difference(scope_df.columns))
    if missing_cols:
        raise ValueError(
            f"{run_key} | {scope_key}: In metrics_per_sample_df fehlen Spalten: {missing_cols}."
        )

    optional_cols = [
        col
        for col in ("system", "workload_ladder", "analysis_workload_ladder")
        if col in scope_df.columns
    ]
    metric_df = scope_df[list(required_cols) + optional_cols].copy()
    metric_df = metric_df.rename(columns={metric_col: "metric_value"})
    metric_df = metric_df.dropna(subset=["workload_id", "config_id", "metric_value"])

    if system == "xz":
        metric_df = _deduplicate_xz_base_corpora(metric_df, label=label)

    duplicate_mask = metric_df.duplicated(["workload_id", "config_id"], keep=False)
    if duplicate_mask.any():
        dup_preview = (
            metric_df.loc[duplicate_mask, ["workload_id", "config_id"]]
            .drop_duplicates()
            .to_dict(orient="records")
        )
        raise ValueError(
            f"{label}: "
            "Erwartet genau eine Zeile pro workload_id x config_id, "
            f"aber Duplikate gefunden wurden: {dup_preview}"
        )

    return (
        metric_df[["workload_id", "config_id", "metric_value"]]
        .sort_values(["workload_id", "config_id"])
        .reset_index(drop=True)
    )


def compute_pairwise_spearman(
    metric_df: pd.DataFrame,
    *,
    run_info: dict[str, Any],
    run_key: str,
    scope_key: str,
    analysis_scope: str,
    analysis_scope_value: str,
    metric_kind: str,
    metric_col: str,
) -> pd.DataFrame:
    """Compute pairwise Spearman correlations between workloads in one scope."""

    workloads = sorted(metric_df["workload_id"].astype(str).unique().tolist())
    rows: list[dict[str, Any]] = []

    for workload_a in workloads:
        workload_a_df = (
            metric_df.loc[
                metric_df["workload_id"].astype(str) == workload_a,
                ["config_id", "metric_value"],
            ]
            .rename(columns={"metric_value": "metric_value_a"})
            .sort_values("config_id")
        )

        for workload_b in workloads:
            workload_b_df = (
                metric_df.loc[
                    metric_df["workload_id"].astype(str) == workload_b,
                    ["config_id", "metric_value"],
                ]
                .rename(columns={"metric_value": "metric_value_b"})
                .sort_values("config_id")
            )

            # Align on shared configurations only; need >= 2 points for Spearman.
            merged_df = workload_a_df.merge(workload_b_df, on="config_id", how="inner")
            n_common_configs = int(len(merged_df))

            if n_common_configs < 2:
                spearman_corr = float("nan")
                spearman_p = float("nan")
            else:
                spearman_corr, spearman_p = spearmanr(
                    merged_df["metric_value_a"],
                    merged_df["metric_value_b"],
                )

            rows.append(
                {
                    "run_key": run_key,
                    "system": run_info["meta"]["system"],
                    "target_col": run_info["meta"]["target_col"],
                    "model": run_info["meta"]["model"],
                    "cp_method": run_info["meta"]["cp_method"],
                    "scope_key": scope_key,
                    "analysis_scope": analysis_scope,
                    "analysis_scope_value": analysis_scope_value,
                    "metric_kind": metric_kind,
                    "metric_col": metric_col,
                    "workload_a": workload_a,
                    "workload_b": workload_b,
                    "n_common_configs": n_common_configs,
                    "spearman_corr": (
                        float(spearman_corr) if pd.notna(spearman_corr) else float("nan")
                    ),
                    "spearman_p": (
                        float(spearman_p) if pd.notna(spearman_p) else float("nan")
                    ),
                }
            )

    return pd.DataFrame(rows)


def build_pairwise_matrix(pairwise_df: pd.DataFrame, value_col: str) -> pd.DataFrame:
    """Rebuild a symmetric workload x workload matrix from pairwise results."""

    if pairwise_df.empty:
        return pd.DataFrame()

    matrix_df = pairwise_df.pivot(
        index="workload_a",
        columns="workload_b",
        values=value_col,
    )
    matrix_df = matrix_df.sort_index(axis=0).sort_index(axis=1)
    return matrix_df


def extract_strict_upper_triangle_values(matrix_df: pd.DataFrame) -> pd.Series:
    """Return off-diagonal upper-triangle entries (row index > column index).

    Matches Lesoil RQ1 ``describe(corr)``: diagonals excluded, each pair once.
    """

    if matrix_df.empty:
        return pd.Series(dtype=float)

    # Align to a common label order so (i, j) indexing is unambiguous.
    labels = [str(x) for x in matrix_df.index.astype(str)]
    aligned = matrix_df.copy()
    aligned.index = aligned.index.astype(str)
    aligned.columns = aligned.columns.astype(str)
    aligned = aligned.loc[labels, labels]

    values: list[float] = []
    for i, row_label in enumerate(labels):
        for j, col_label in enumerate(labels):
            if i <= j:
                continue
            value = aligned.loc[row_label, col_label]
            if pd.isna(value):
                continue
            values.append(float(value))
    return pd.Series(values, dtype=float)


def extract_adjacent_pair_values(matrix_df: pd.DataFrame) -> pd.Series:
    """Return values for consecutive entities in the matrix index order.

    For ``n`` workloads this yields up to ``n - 1`` entries
    ``(w_i, w_{i+1})`` — the ladder-neighbor pairs used by RQ2.1.
    """

    if matrix_df.empty:
        return pd.Series(dtype=float)

    labels = [str(x) for x in matrix_df.index.astype(str)]
    aligned = matrix_df.copy()
    aligned.index = aligned.index.astype(str)
    aligned.columns = aligned.columns.astype(str)
    aligned = aligned.loc[labels, labels]

    values: list[float] = []
    for i in range(len(labels) - 1):
        value = aligned.loc[labels[i], labels[i + 1]]
        if pd.isna(value):
            continue
        values.append(float(value))
    return pd.Series(values, dtype=float)


SPEARMAN_PAIR_SCOPE_ALL = "all"
SPEARMAN_PAIR_SCOPE_ADJ = "adj"
SPEARMAN_PAIR_SCOPES = frozenset(
    {SPEARMAN_PAIR_SCOPE_ALL, SPEARMAN_PAIR_SCOPE_ADJ}
)


def _empty_spearman_corr_summary() -> pd.Series:
    return pd.Series(
        {
            "count": 0.0,
            "mean": float("nan"),
            "std": float("nan"),
            "min": float("nan"),
            "Q1": float("nan"),
            "Q2": float("nan"),
            "Q3": float("nan"),
            "max": float("nan"),
        },
        dtype=float,
    )


def summarize_spearman_corr_values(
    values: pd.Series,
    *,
    round_digits: int = 2,
) -> pd.Series:
    """Summarize a flat Spearman-corr series like Lesoil ``describe`` stats."""

    if values.empty:
        return _empty_spearman_corr_summary()

    desc = values.astype(float).describe()
    summary = pd.Series(
        {
            "count": float(desc["count"]),
            "mean": float(desc["mean"]),
            "std": float(desc["std"]),
            "min": float(desc["min"]),
            "Q1": float(desc["25%"]),
            "Q2": float(desc["50%"]),
            "Q3": float(desc["75%"]),
            "max": float(desc["max"]),
        },
        dtype=float,
    )
    return np.round(summary, round_digits)


def summarize_spearman_corr_distribution(
    corr_matrix_df: pd.DataFrame,
    *,
    round_digits: int = 2,
    pair_scope: str = SPEARMAN_PAIR_SCOPE_ALL,
) -> pd.Series:
    """Summarize pairwise Spearman correlations like Lesoil et al. RQ1.

    Metrics (from ``Series.describe`` on selected pairs):
    ``count``, ``mean`` (Average), ``std``, ``min``, ``Q1``, ``Q2``, ``Q3``, ``max``.

    ``pair_scope``:
    - ``all``: strict upper triangle (default, Lesoil)
    - ``adj``: consecutive neighbors in matrix index order (RQ2.1 ladders)
    """

    if pair_scope == SPEARMAN_PAIR_SCOPE_ALL:
        values = extract_strict_upper_triangle_values(corr_matrix_df)
    elif pair_scope == SPEARMAN_PAIR_SCOPE_ADJ:
        values = extract_adjacent_pair_values(corr_matrix_df)
    else:
        raise ValueError(
            f"Unknown pair_scope={pair_scope!r}. "
            f"Expected one of {sorted(SPEARMAN_PAIR_SCOPES)}."
        )
    return summarize_spearman_corr_values(values, round_digits=round_digits)


def pct_spearman_p_above_threshold(
    pvalue_matrix_df: pd.DataFrame,
    *,
    threshold: float = 0.05,
    pair_scope: str = SPEARMAN_PAIR_SCOPE_ALL,
) -> float:
    """Share of selected Spearman p-values strictly greater than ``threshold``.

    Lesoil RQ1 reports this as the proportion of "bad" p-values (``pair_scope=all``).
    """

    if pair_scope == SPEARMAN_PAIR_SCOPE_ALL:
        values = extract_strict_upper_triangle_values(pvalue_matrix_df)
    elif pair_scope == SPEARMAN_PAIR_SCOPE_ADJ:
        values = extract_adjacent_pair_values(pvalue_matrix_df)
    else:
        raise ValueError(
            f"Unknown pair_scope={pair_scope!r}. "
            f"Expected one of {sorted(SPEARMAN_PAIR_SCOPES)}."
        )
    if values.empty:
        return float("nan")
    return float((values > threshold).sum() / len(values))


# Evans (1996) absolute-correlation labels used by Lesoil et al. RQ1.
# Partition covers [0, 1] without gaps (half-open except the top bin).
EVANS_CORR_BINS: tuple[tuple[str, float, float], ...] = (
    ("very low (|0|-|0.19|)", 0.0, 0.2),
    ("low (|0.2|-|0.39|)", 0.2, 0.4),
    ("moderate (|0.4|-|0.59|)", 0.4, 0.6),
    ("strong (|0.6|-|0.79|)", 0.6, 0.8),
    ("very strong (|0.8|-|1.00|)", 0.8, 1.0),
)


def summarize_spearman_evans_shares(
    corr_matrix_df: pd.DataFrame,
    *,
    round_digits: int = 4,
    pair_scope: str = SPEARMAN_PAIR_SCOPE_ALL,
) -> pd.Series:
    """Share of selected |Spearman| correlations in Evans (1996) bins.

    Bins (absolute value, Lesoil wording; continuous partition):
    very low [0, 0.2), low [0.2, 0.4), moderate [0.4, 0.6),
    strong [0.6, 0.8), very strong [0.8, 1.0].

    ``pair_scope`` selects all upper-triangle pairs (``all``) or consecutive
    neighbors in matrix index order (``adj``).
    """

    empty = {label: float("nan") for label, _, _ in EVANS_CORR_BINS}
    if pair_scope == SPEARMAN_PAIR_SCOPE_ALL:
        values = extract_strict_upper_triangle_values(corr_matrix_df)
    elif pair_scope == SPEARMAN_PAIR_SCOPE_ADJ:
        values = extract_adjacent_pair_values(corr_matrix_df)
    else:
        raise ValueError(
            f"Unknown pair_scope={pair_scope!r}. "
            f"Expected one of {sorted(SPEARMAN_PAIR_SCOPES)}."
        )
    if values.empty:
        return pd.Series(empty, dtype=float)

    abs_corr = values.abs()
    n = len(abs_corr)
    shares: dict[str, float] = {}
    for index, (label, low, high) in enumerate(EVANS_CORR_BINS):
        if index == len(EVANS_CORR_BINS) - 1:
            mask = (abs_corr >= low) & (abs_corr <= high)
        else:
            mask = (abs_corr >= low) & (abs_corr < high)
        shares[label] = float(mask.sum() / n)
    return np.round(pd.Series(shares, dtype=float), round_digits)


SPEARMAN_SUMMARY_META_COLUMNS: tuple[str, ...] = (
    "System",
    "Target",
    "ML-Modell",
    "CP-Method",
    "Metrik",
    "Scope",
)

SPEARMAN_SUMMARY_CORR_COLUMNS: tuple[str, ...] = (
    "count",
    "mean",
    "std",
    "min",
    "Q1",
    "Q2",
    "Q3",
    "max",
)

SPEARMAN_SUMMARY_P_COLUMNS: tuple[str, ...] = ("p > 0.05",)

SPEARMAN_SUMMARY_EVANS_COLUMNS: tuple[str, ...] = tuple(
    label for label, _, _ in EVANS_CORR_BINS
)


def build_spearman_summary_row(
    *,
    system: str,
    target_col: str,
    model: str,
    cp_method: str,
    metric_label: str,
    corr_matrix_df: pd.DataFrame,
    pvalue_matrix_df: pd.DataFrame,
    scope: str | None = None,
    pair_scope: str | None = None,
) -> dict[str, Any]:
    """Build one horizontal Spearman summary row.

    Columns: meta (+ optional ``Scope``) + Lesoil ``describe`` stats +
    ``p > 0.05`` + Evans |ρ| shares.

    ``pair_scope`` selects which matrix pairs enter the metrics (``all`` /
    ``adj``). If omitted, ``scope`` is reused when it is a known pair scope;
    otherwise ``all`` is used. Pass ``scope`` (e.g. ``all`` / ``adj``) to
    populate the ``Scope`` column for RQ2.1 ladder tables.
    """

    resolved_pair_scope = pair_scope
    if resolved_pair_scope is None and scope in SPEARMAN_PAIR_SCOPES:
        resolved_pair_scope = str(scope)
    if resolved_pair_scope is None:
        resolved_pair_scope = SPEARMAN_PAIR_SCOPE_ALL
    if resolved_pair_scope not in SPEARMAN_PAIR_SCOPES:
        raise ValueError(
            f"Unknown pair_scope={resolved_pair_scope!r}. "
            f"Expected one of {sorted(SPEARMAN_PAIR_SCOPES)}."
        )

    corr_summary = summarize_spearman_corr_distribution(
        corr_matrix_df, pair_scope=resolved_pair_scope
    )
    evans_shares = summarize_spearman_evans_shares(
        corr_matrix_df, pair_scope=resolved_pair_scope
    )
    pct_bad_p = pct_spearman_p_above_threshold(
        pvalue_matrix_df, pair_scope=resolved_pair_scope
    )
    row: dict[str, Any] = {
        "System": system,
        "Target": target_col,
        "ML-Modell": model,
        "CP-Method": cp_method,
        "Metrik": metric_label,
    }
    if scope is not None:
        row["Scope"] = str(scope)
    for key, value in corr_summary.items():
        row[str(key)] = value
    row["p > 0.05"] = (
        float("nan")
        if pd.isna(pct_bad_p)
        else float(np.round(pct_bad_p, 4))
    )
    for key, value in evans_shares.items():
        row[str(key)] = value
    return row


def build_spearman_summary_table(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Stack Spearman summary rows into one display DataFrame."""

    if not rows:
        return pd.DataFrame(columns=list(SPEARMAN_SUMMARY_META_COLUMNS))

    table_df = pd.DataFrame(rows)
    preferred = (
        list(SPEARMAN_SUMMARY_META_COLUMNS)
        + list(SPEARMAN_SUMMARY_CORR_COLUMNS)
        + list(SPEARMAN_SUMMARY_P_COLUMNS)
        + list(SPEARMAN_SUMMARY_EVANS_COLUMNS)
    )
    ordered = [c for c in preferred if c in table_df.columns]
    remaining = [c for c in table_df.columns if c not in ordered]
    return table_df.loc[:, ordered + remaining].reset_index(drop=True)


# Thesis-facing compact Evans share labels (merged from Lesoil/Evans bins).
_EVANS_VERY_LOW = "very low (|0|-|0.19|)"
_EVANS_LOW = "low (|0.2|-|0.39|)"
_EVANS_MODERATE = "moderate (|0.4|-|0.59|)"
_EVANS_STRONG = "strong (|0.6|-|0.79|)"
_EVANS_VERY_STRONG = "very strong (|0.8|-|1.00|)"

SPEARMAN_THESIS_META_COLUMNS: tuple[str, ...] = (
    "System",
    "Target",
    "ML-Modell",
    "CP-Method",
)

SPEARMAN_THESIS_STAT_COLUMNS: tuple[str, ...] = (
    "mean",
    "std",
    "min",
    "Q1",
    "Q2",
    "Q3",
    "max",
)

SPEARMAN_THESIS_SHARE_COLUMNS: tuple[str, ...] = (
    "(very) low",
    "moderate",
    "(very) strong",
)

SPEARMAN_THESIS_NUMERIC_COLUMNS: tuple[str, ...] = (
    SPEARMAN_THESIS_STAT_COLUMNS + SPEARMAN_THESIS_SHARE_COLUMNS
)


def _spearman_cp_method_group_label(cp_method: str) -> str:
    """Collapse split_localized* variants into one display label."""

    method = str(cp_method)
    if method == "cv_plus":
        return "CV+"
    if method == "split_localized" or method.startswith("split_localized_"):
        return "Split-Localized"
    return method


def _spearman_model_group_label(model: str) -> str:
    """Map model keys to short display labels."""

    labels = {
        "lasso_regression": "Lasso-Regression",
        "random_forest": "Random Forest",
    }
    return labels.get(str(model), str(model))


def compact_spearman_summary_for_thesis(summary_df: pd.DataFrame) -> pd.DataFrame:
    """Build a thesis-compact Spearman summary from a full Lesoil-style table.

    Drops ``Metrik``, ``count``, and ``p > 0.05``. Merges Evans bins into
    ``(very) low`` / ``moderate`` / ``(very) strong``.
    """

    if summary_df.empty:
        raise ValueError("Cannot compact an empty Spearman summary table.")

    required_evans = {
        _EVANS_VERY_LOW,
        _EVANS_LOW,
        _EVANS_MODERATE,
        _EVANS_STRONG,
        _EVANS_VERY_STRONG,
    }
    missing_evans = sorted(required_evans.difference(summary_df.columns))
    if missing_evans:
        raise ValueError(f"Missing Evans columns in summary: {missing_evans}")

    thesis_df = summary_df.copy()
    thesis_df["(very) low"] = (
        thesis_df[_EVANS_VERY_LOW] + thesis_df[_EVANS_LOW]
    ).round(4)
    thesis_df["(very) strong"] = (
        thesis_df[_EVANS_STRONG] + thesis_df[_EVANS_VERY_STRONG]
    ).round(4)
    thesis_df["moderate"] = thesis_df[_EVANS_MODERATE]

    thesis_columns = (
        list(SPEARMAN_THESIS_META_COLUMNS)
        + list(SPEARMAN_THESIS_STAT_COLUMNS)
        + list(SPEARMAN_THESIS_SHARE_COLUMNS)
    )
    missing_cols = [c for c in thesis_columns if c not in thesis_df.columns]
    if missing_cols:
        raise ValueError(f"Missing columns for thesis table: {missing_cols}")
    return thesis_df.loc[:, thesis_columns].reset_index(drop=True)


def aggregate_spearman_thesis_means(
    thesis_df: pd.DataFrame,
    *,
    group_cols: list[str] | tuple[str, ...],
    round_digits: int = 4,
) -> pd.DataFrame:
    """Mean of thesis numeric columns over summary rows, grouped by ``group_cols``.

    Adds ``n_combinations`` for the number of summarized rows in each group.
    """

    if thesis_df.empty:
        raise ValueError("Cannot aggregate an empty Spearman thesis table.")
    missing_group = [c for c in group_cols if c not in thesis_df.columns]
    if missing_group:
        raise ValueError(f"Missing group columns in thesis table: {missing_group}")
    missing_numeric = [
        c for c in SPEARMAN_THESIS_NUMERIC_COLUMNS if c not in thesis_df.columns
    ]
    if missing_numeric:
        raise ValueError(
            f"Missing numeric columns in thesis table: {missing_numeric}"
        )

    grouped = (
        thesis_df.groupby(list(group_cols), dropna=False, sort=True)[
            list(SPEARMAN_THESIS_NUMERIC_COLUMNS)
        ]
        .mean()
        .reset_index()
    )
    counts = (
        thesis_df.groupby(list(group_cols), dropna=False, sort=True)
        .size()
        .rename("n_combinations")
        .reset_index()
    )
    aggregated = grouped.merge(counts, on=list(group_cols), how="left")
    for col in SPEARMAN_THESIS_NUMERIC_COLUMNS:
        aggregated[col] = aggregated[col].round(round_digits)
    return aggregated


def build_spearman_thesis_aggregations(
    thesis_df: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Build mean thesis tables for CP, model, system×target, and system."""

    working_df = thesis_df.copy()
    working_df["cp_method_group"] = working_df["CP-Method"].map(
        _spearman_cp_method_group_label
    )
    working_df["model_group"] = working_df["ML-Modell"].map(
        _spearman_model_group_label
    )

    return {
        "cp_method": aggregate_spearman_thesis_means(
            working_df, group_cols=["cp_method_group"]
        ),
        "model": aggregate_spearman_thesis_means(
            working_df, group_cols=["model_group"]
        ),
        "system_target": aggregate_spearman_thesis_means(
            working_df, group_cols=["System", "Target"]
        ),
        "system": aggregate_spearman_thesis_means(
            working_df, group_cols=["System"]
        ),
    }


def _format_spearman_thesis_clause(
    *,
    entity_label: str,
    mean_rho: float,
    share_very_low: float,
    share_moderate: float,
    share_very_strong: float,
    lead_in: str | None = None,
) -> str:
    """One German clause for mean Spearman ρ and Evans share bins."""

    lead = lead_in if lead_in is not None else f"Bei {entity_label} liegt"
    return (
        f"{lead} der mittlere Spearman-ρ im Mittel bei etwa "
        f"{mean_rho:.2f}; etwa {int(round(100 * share_very_low))}% der "
        f"Paare fallen in (very) low, etwa "
        f"{int(round(100 * share_moderate))}% in moderate und etwa "
        f"{int(round(100 * share_very_strong))}% in (very) strong"
    )


def format_spearman_thesis_aggregation_texts(
    aggregations: dict[str, pd.DataFrame],
) -> dict[str, str]:
    """Build short German prose summaries for the four Spearman aggregations."""

    texts: dict[str, str] = {}

    cp_parts: list[str] = []
    for _, row in aggregations["cp_method"].iterrows():
        label = str(row["cp_method_group"])
        entity = "Split-Localized-CP" if label == "Split-Localized" else label
        lead_in = None
        if cp_parts and label == "Split-Localized":
            lead_in = "Dagegen liegt bei Split-Localized-CP"
        cp_parts.append(
            _format_spearman_thesis_clause(
                entity_label=entity,
                mean_rho=float(row["mean"]),
                share_very_low=float(row["(very) low"]),
                share_moderate=float(row["moderate"]),
                share_very_strong=float(row["(very) strong"]),
                lead_in=lead_in,
            )
        )
    texts["cp_method"] = ". ".join(cp_parts) + ("." if cp_parts else "")

    model_parts = [
        _format_spearman_thesis_clause(
            entity_label=str(row["model_group"]),
            mean_rho=float(row["mean"]),
            share_very_low=float(row["(very) low"]),
            share_moderate=float(row["moderate"]),
            share_very_strong=float(row["(very) strong"]),
        )
        for _, row in aggregations["model"].iterrows()
    ]
    texts["model"] = ". ".join(model_parts) + ("." if model_parts else "")

    system_target_parts = [
        _format_spearman_thesis_clause(
            entity_label=f"{row['System']} / {row['Target']}",
            mean_rho=float(row["mean"]),
            share_very_low=float(row["(very) low"]),
            share_moderate=float(row["moderate"]),
            share_very_strong=float(row["(very) strong"]),
        )
        for _, row in aggregations["system_target"].iterrows()
    ]
    texts["system_target"] = (
        ". ".join(system_target_parts) + ("." if system_target_parts else "")
    )

    system_parts = [
        _format_spearman_thesis_clause(
            entity_label=str(row["System"]),
            mean_rho=float(row["mean"]),
            share_very_low=float(row["(very) low"]),
            share_moderate=float(row["moderate"]),
            share_very_strong=float(row["(very) strong"]),
        )
        for _, row in aggregations["system"].iterrows()
    ]
    texts["system"] = ". ".join(system_parts) + ("." if system_parts else "")

    return texts


def _prepare_spearman_ladder_thesis_frame(summary_df: pd.DataFrame) -> pd.DataFrame:
    """Compact ladder-scope Spearman rows for thesis-style aggregations.

    Keeps ``Workload-Ladder`` and ``Scope``. Excludes system-wide
    ``all_workloads`` rows so each workload family contributes once.
    """

    if summary_df.empty:
        raise ValueError("Cannot prepare thesis frame from an empty Spearman summary.")
    required = {
        "System",
        "Target",
        "ML-Modell",
        "CP-Method",
        "Workload-Ladder",
        "Scope",
        _EVANS_VERY_LOW,
        _EVANS_LOW,
        _EVANS_MODERATE,
        _EVANS_STRONG,
        _EVANS_VERY_STRONG,
        *SPEARMAN_THESIS_STAT_COLUMNS,
    }
    missing = sorted(required.difference(summary_df.columns))
    if missing:
        raise ValueError(
            f"Missing columns for Spearman ladder aggregations: {missing}"
        )

    working = summary_df.loc[
        summary_df["Workload-Ladder"].astype(str) != "all_workloads"
    ].copy()
    if working.empty:
        raise ValueError(
            "No per-ladder Spearman rows left after excluding 'all_workloads'."
        )

    working["(very) low"] = (working[_EVANS_VERY_LOW] + working[_EVANS_LOW]).round(4)
    working["(very) strong"] = (
        working[_EVANS_STRONG] + working[_EVANS_VERY_STRONG]
    ).round(4)
    working["moderate"] = working[_EVANS_MODERATE]
    keep_cols = (
        list(SPEARMAN_THESIS_META_COLUMNS)
        + ["Workload-Ladder", "Scope"]
        + list(SPEARMAN_THESIS_NUMERIC_COLUMNS)
    )
    return working.loc[:, keep_cols].reset_index(drop=True)


_SPEARMAN_SCOPE_DISPLAY_ORDER: dict[str, int] = {
    "all_workloads": 0,
    SPEARMAN_PAIR_SCOPE_ALL: 1,
    SPEARMAN_PAIR_SCOPE_ADJ: 2,
}


def _sort_spearman_aggregation_by_scope(
    aggregated_df: pd.DataFrame,
    *,
    group_cols: list[str] | tuple[str, ...],
) -> pd.DataFrame:
    """Sort aggregations: ``all_workloads``, then ``all``, then ``adj``."""

    if aggregated_df.empty:
        return aggregated_df.reset_index(drop=True)
    working = aggregated_df.assign(
        _scope_order=aggregated_df["Scope"].map(_SPEARMAN_SCOPE_DISPLAY_ORDER).fillna(99)
    )
    sort_cols = [
        "_scope_order" if col == "Scope" else col for col in group_cols
    ]
    return (
        working.sort_values(sort_cols)
        .drop(columns=["_scope_order"])
        .reset_index(drop=True)
    )


def build_spearman_ladder_thesis_aggregations(
    summary_df: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """RQ2.1 thesis-metric aggregations crossed with ``Scope``.

    Excludes ``all_workloads`` rows. Aggregations:
    CP×Scope, model×Scope, system×target×Scope, system×Scope,
    system×workload-family×Scope.
    """

    working_df = _prepare_spearman_ladder_thesis_frame(summary_df)
    working_df["cp_method_group"] = working_df["CP-Method"].map(
        _spearman_cp_method_group_label
    )
    working_df["model_group"] = working_df["ML-Modell"].map(
        _spearman_model_group_label
    )

    specs: dict[str, list[str]] = {
        "cp_method_scope": ["cp_method_group", "Scope"],
        "model_scope": ["model_group", "Scope"],
        "system_target_scope": ["System", "Target", "Scope"],
        "system_scope": ["System", "Scope"],
        "system_ladder_scope": ["System", "Workload-Ladder", "Scope"],
    }
    return {
        key: _sort_spearman_aggregation_by_scope(
            aggregate_spearman_thesis_means(working_df, group_cols=group_cols),
            group_cols=group_cols,
        )
        for key, group_cols in specs.items()
    }


def merge_rq1_2_into_spearman_ladder_aggregations(
    ladder_aggregations: dict[str, pd.DataFrame],
    *,
    rq1_2_thesis_summary_df: pd.DataFrame,
    systems: Sequence[str] | None = None,
) -> dict[str, pd.DataFrame]:
    """Attach RQ1.2 thesis aggregations as ``Scope=all_workloads``.

    Uses the persisted RQ1.2 systematic thesis summary (one row per combo),
    not RQ2.1 ``all_workloads`` ladder-table rows. Only merges into
    aggregations without a workload-family dimension.
    ``system_ladder_scope`` is left unchanged.
    """

    working = rq1_2_thesis_summary_df.copy()
    if systems is not None:
        allowed = {str(system) for system in systems}
        if "System" not in working.columns:
            raise ValueError(
                "RQ1.2 thesis summary missing column 'System' for filtering."
            )
        working = working.loc[working["System"].astype(str).isin(allowed)].copy()
    if working.empty:
        raise ValueError(
            "RQ1.2 Spearman thesis summary is empty after system filtering; "
            "cannot merge all_workloads reference aggregations."
        )

    rq1_aggs = build_spearman_thesis_aggregations(working)
    key_map = {
        "cp_method_scope": ("cp_method", ["cp_method_group", "Scope"]),
        "model_scope": ("model", ["model_group", "Scope"]),
        "system_target_scope": ("system_target", ["System", "Target", "Scope"]),
        "system_scope": ("system", ["System", "Scope"]),
    }

    merged: dict[str, pd.DataFrame] = dict(ladder_aggregations)
    for ladder_key, (rq1_key, group_cols) in key_map.items():
        if ladder_key not in merged:
            continue
        reference_df = rq1_aggs[rq1_key].copy()
        reference_df["Scope"] = "all_workloads"
        combined = pd.concat([reference_df, merged[ladder_key]], ignore_index=True)
        preferred = [
            col for col in merged[ladder_key].columns if col in combined.columns
        ]
        remaining = [col for col in combined.columns if col not in preferred]
        merged[ladder_key] = _sort_spearman_aggregation_by_scope(
            combined.loc[:, preferred + remaining],
            group_cols=group_cols,
        )
    return merged


def format_spearman_ladder_thesis_aggregation_texts(
    aggregations: dict[str, pd.DataFrame],
) -> dict[str, str]:
    """German prose for RQ2.1 Scope-crossed Spearman thesis aggregations."""

    def _parts(frame: pd.DataFrame, *, entity_from_row) -> str:
        clauses = [
            _format_spearman_thesis_clause(
                entity_label=entity_from_row(row),
                mean_rho=float(row["mean"]),
                share_very_low=float(row["(very) low"]),
                share_moderate=float(row["moderate"]),
                share_very_strong=float(row["(very) strong"]),
            )
            for _, row in frame.iterrows()
        ]
        return ". ".join(clauses) + ("." if clauses else "")

    return {
        "cp_method_scope": _parts(
            aggregations["cp_method_scope"],
            entity_from_row=lambda row: (
                f"{'Split-Localized-CP' if str(row['cp_method_group']) == 'Split-Localized' else row['cp_method_group']}"
                f" / Scope={row['Scope']}"
            ),
        ),
        "model_scope": _parts(
            aggregations["model_scope"],
            entity_from_row=lambda row: f"{row['model_group']} / Scope={row['Scope']}",
        ),
        "system_target_scope": _parts(
            aggregations["system_target_scope"],
            entity_from_row=lambda row: (
                f"{row['System']} / {row['Target']} / Scope={row['Scope']}"
            ),
        ),
        "system_scope": _parts(
            aggregations["system_scope"],
            entity_from_row=lambda row: f"{row['System']} / Scope={row['Scope']}",
        ),
        "system_ladder_scope": _parts(
            aggregations["system_ladder_scope"],
            entity_from_row=lambda row: (
                f"{row['System']} / {row['Workload-Ladder']} / Scope={row['Scope']}"
            ),
        ),
    }


def compute_spearman_pairwise_and_matrices(
    entity_metric_df: pd.DataFrame,
    *,
    system: str,
    run_info: dict[str, Any],
    run_key: str,
    scope_key: str,
    analysis_scope: str,
    analysis_scope_value: str,
    metric_kind: str,
    metric_col: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Prepare metrics and return pairwise table plus corr/pvalue matrices."""

    prepared_metric_df = prepare_scope_metric_df(
        entity_metric_df,
        system=system,
        metric_kind=metric_kind,
        metric_col=metric_col,
        run_key=run_key,
        scope_key=scope_key,
    )
    pairwise_df = compute_pairwise_spearman(
        prepared_metric_df,
        run_info=run_info,
        run_key=run_key,
        scope_key=scope_key,
        analysis_scope=analysis_scope,
        analysis_scope_value=analysis_scope_value,
        metric_kind=metric_kind,
        metric_col=metric_col,
    )
    corr_matrix_df = build_pairwise_matrix(pairwise_df, "spearman_corr")
    pvalue_matrix_df = build_pairwise_matrix(pairwise_df, "spearman_p")
    return pairwise_df, corr_matrix_df, pvalue_matrix_df


def build_entity_metric_df(
    sample_df: pd.DataFrame,
    *,
    group_col: str,
    metric_col: str,
    aggregate: bool,
    selected_entities: list[str] | None = None,
) -> pd.DataFrame:
    """Build one metric table for Spearman entities matching a plot grouping.

    When ``aggregate`` is True (RQ1.2 ladder plots), values are averaged per
    ``(group_col, config_id)`` — the same aggregation as the line plots.
    When False (per-workload plots), raw rows are kept and optional provenance
    columns (``system``, ``workload_ladder``, ``analysis_workload_ladder``) are
    retained so xz base-corpus deduplication can validate ladder expansion.

    The entity column is always renamed to ``workload_id`` so the shared
    Spearman helpers can be reused.
    """

    required_cols = {group_col, "config_id", metric_col}
    missing_cols = sorted(required_cols.difference(sample_df.columns))
    if missing_cols:
        raise ValueError(f"Missing columns for entity metric frame: {missing_cols}")

    working = sample_df.copy()
    if selected_entities is not None:
        selected = {str(x) for x in selected_entities}
        working = working.loc[working[group_col].astype(str).isin(selected)].copy()

    if aggregate:
        # Match RQ1.2 ladder line plots: mean over workloads in each ladder.
        metric_df = (
            working.groupby([group_col, "config_id"], dropna=False)[metric_col]
            .mean()
            .reset_index()
        )
    else:
        # Keep ladder provenance for prepare_scope_metric_df xz deduplication.
        optional_cols = [
            col
            for col in ("system", "workload_ladder", "analysis_workload_ladder")
            if col in working.columns and col != group_col
        ]
        metric_df = working[[group_col, "config_id", metric_col] + optional_cols].copy()

    if group_col != "workload_id":
        metric_df = metric_df.rename(columns={group_col: "workload_id"})

    return metric_df


def compute_spearman_corr_matrix(
    entity_metric_df: pd.DataFrame,
    *,
    system: str,
    run_info: dict[str, Any],
    run_key: str,
    scope_key: str,
    analysis_scope: str,
    analysis_scope_value: str,
    metric_kind: str,
    metric_col: str,
) -> pd.DataFrame:
    """Prepare entity metrics and return the square Spearman correlation matrix."""

    _, corr_matrix_df, _ = compute_spearman_pairwise_and_matrices(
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
    return corr_matrix_df


def drop_incomplete_corr_entities(
    corr_matrix_df: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str]]:
    """Drop entities with any NaN correlation (Ward linkage needs a complete matrix).

    Caution: if some entities are NaN against *everyone* (e.g. constant Inter →
    NaN self-correlation), every other row also contains those NaNs and this
    helper excludes the full matrix. Prefer
    ``drop_nan_corr_entities_diagonal_first`` for uncertainty clustermaps.
    """

    if corr_matrix_df.empty:
        return corr_matrix_df.copy(), []

    nan_rows = set(corr_matrix_df.index[corr_matrix_df.isna().any(axis=1)].astype(str))
    nan_cols = set(corr_matrix_df.columns[corr_matrix_df.isna().any(axis=0)].astype(str))
    excluded = sorted(nan_rows.union(nan_cols))
    if not excluded:
        return corr_matrix_df.copy(), []

    kept = [str(e) for e in corr_matrix_df.index.astype(str) if str(e) not in excluded]
    if not kept:
        return pd.DataFrame(), excluded
    return corr_matrix_df.loc[kept, kept].copy(), excluded


def drop_nan_corr_entities_diagonal_first(
    corr_matrix_df: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str]]:
    """Drop NaN-inducing entities, starting with NaN self-correlations.

    Primary rule (RQ1.3 uncertainty plots): exclude entities whose diagonal
    entry is NaN (typical for constant Inter / no rank variation). Variable
    entities often only have pairwise NaNs against those; after removing the
    diagonal-NaN set the remaining matrix is usually complete.

    Fallback: if NaNs remain, also drop any still-affected entities.
    """

    if corr_matrix_df.empty:
        return corr_matrix_df.copy(), []

    labeled_matrix_df = corr_matrix_df.copy()
    labeled_matrix_df.index = labeled_matrix_df.index.astype(str)
    labeled_matrix_df.columns = labeled_matrix_df.columns.astype(str)

    diagonal_values = pd.Series(
        np.diag(labeled_matrix_df.values),
        index=labeled_matrix_df.index,
    )
    excluded = sorted(
        str(entity_id)
        for entity_id, diag_value in diagonal_values.items()
        if pd.isna(diag_value)
    )

    # After removing constant / self-NaN entities, drop any remaining NaN rows.
    provisional_keep = [
        entity_id
        for entity_id in labeled_matrix_df.index
        if entity_id not in set(excluded)
    ]
    provisional_df = labeled_matrix_df.loc[provisional_keep, provisional_keep]
    if provisional_df.isna().any().any():
        extra_excluded = sorted(
            str(entity_id)
            for entity_id in provisional_df.index[provisional_df.isna().any(axis=1)]
        )
        excluded = sorted(set(excluded).union(extra_excluded))

    kept = [
        entity_id
        for entity_id in labeled_matrix_df.index
        if entity_id not in set(excluded)
    ]
    if not kept:
        return pd.DataFrame(), excluded
    return labeled_matrix_df.loc[kept, kept].copy(), excluded


def persist_spearman_artifacts(
    *,
    pairwise_df: pd.DataFrame,
    scope_summary_df: pd.DataFrame,
    results: dict[str, dict[str, dict[str, Any]]],
    output_dir: Path,
    matrices_dir: Path,
    metric_columns: dict[str, str],
    input_run_manifest_csv: Path | str | None = None,
) -> dict[str, Any]:
    """Persist Spearman results for later plotting without recomputation.

    ``output_dir`` / ``matrices_dir`` are notebook-specific (e.g. RQ1.3 uses
    ``results_root / "rq1_3_spearman"``).
    """

    output_dir = Path(output_dir)
    matrices_dir = Path(matrices_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    matrices_dir.mkdir(parents=True, exist_ok=True)

    pairwise_csv = output_dir / "pairwise_spearman.csv"
    scope_summary_csv = output_dir / "scope_summary.csv"
    metadata_json = output_dir / "run_metadata.json"

    pairwise_df.to_csv(pairwise_csv, index=False)
    scope_summary_df.to_csv(scope_summary_csv, index=False)

    written_matrix_files: list[str] = []
    for run_key, scope_results in results.items():
        run_slug = slugify_path_part(run_key)
        for scope_key, scope_result in scope_results.items():
            scope_slug = slugify_path_part(scope_key)
            scope_dir = matrices_dir / run_slug / scope_slug
            scope_dir.mkdir(parents=True, exist_ok=True)

            for metric_kind in metric_columns:
                metric_payload = scope_result[metric_kind]
                for matrix_name in (
                    "corr_matrix_df",
                    "pvalue_matrix_df",
                    "n_common_matrix_df",
                ):
                    matrix_df = metric_payload[matrix_name]
                    matrix_path = (
                        scope_dir / f"{metric_kind}_{matrix_name.replace('_df', '')}.csv"
                    )
                    matrix_df.to_csv(matrix_path)
                    written_matrix_files.append(str(matrix_path.relative_to(output_dir)))

    package_versions: dict[str, str] = {}
    for package_name in ("numpy", "pandas", "scipy", "seaborn", "matplotlib"):
        module = __import__(package_name)
        package_versions[package_name] = getattr(module, "__version__", "unknown")

    metadata: dict[str, Any] = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "package_versions": package_versions,
        "metric_columns": metric_columns,
        "n_runs": len(results),
        "n_pairwise_rows": int(len(pairwise_df)),
        "n_scope_metric_rows": int(len(scope_summary_df)),
        "input_run_manifest_csv": (
            str(input_run_manifest_csv) if input_run_manifest_csv is not None else None
        ),
        "output_dir": str(output_dir),
        "pairwise_csv": str(pairwise_csv),
        "scope_summary_csv": str(scope_summary_csv),
        "n_matrix_files": len(written_matrix_files),
        "deterministic": True,
        "notes": (
            "Spearman correlations are deterministic given fixed input CSVs. "
            "xz base corpora can/sil may be deduplicated in local copies before "
            "correlation after analysis_workload_ladder validation (KLD policy)."
        ),
    }
    metadata_json.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
