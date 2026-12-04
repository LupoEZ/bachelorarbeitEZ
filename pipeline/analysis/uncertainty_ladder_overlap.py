"""Load persisted RQ1.3 Spearman uncertainty matrices for RQ2.1.

Provides availability checks and matrix loaders used by the RQ2.1 RQ1.2
Spearman / ladder heatmaps. Grouping and ladder-overlap orchestration lived
here previously and was removed with the RQ2.1 RQ1.3 notebook block.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from analysis.spearman_workload_correlation import slugify_path_part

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
