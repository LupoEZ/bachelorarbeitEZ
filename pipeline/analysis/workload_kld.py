"""Pairwise workload KLD for uncertainty distributions over configurations.

This module computes asymmetric Kullback-Leibler divergences between
workload-specific samples of one metric column, currently intended for the
percentage interval width ``Inter`` in RQ1.1.

Conceptually, this mirrors the workload-pair comparison idea used by Dorn et al.
for posterior influence distributions, but applies it to empirical uncertainty
samples observed across configurations of one workload.

Main features:
- strict validation (NaNs raise instead of being dropped silently)
- explicit xz base-corpora deduplication for duplicated ``can``/``sil`` rows
- persisted artifacts per run combination (long CSV, matrix CSV, metadata JSON)
- plotting from persisted matrices so recomputation is unnecessary
- single heatmaps and 2x2 Model×CP grids for all-workload matrices
- systematic summary tables over persisted KLD matrices (bin shares + pair symmetry)
- mean bin-share aggregations by CP method, model, system×target, and system
- Dorn/HyPerf-companion coverage sets (complete S• and practical S◦), optionally
  with BA ladder constraint or ``max_set_size`` cap
- RQ2.1 helpers: ladder-ordered all-workload grids with group rectangles, and
  systematic summaries on ladder submatrices with Scope ``all`` / ``adj``
  plus one system-wide ``all_workloads`` / ``Scope=all`` row (matches RQ1.1
  systematic overview; adjacent directed neighbor pairs; existing RQ1.1 APIs
  unchanged)
"""

from __future__ import annotations

import json
import platform
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import display
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.patches import Rectangle
from scipy.spatial import cKDTree

from analysis.inter_distribution_plots import label_model_cp_violin_grid_2x2

DEFAULT_METRIC_COL = "Inter"
DEFAULT_KLD_THRESHOLD = 0.5
DEFAULT_SATURATION_FRACTION = 0.10
_XZ_BASE_CORPORA = frozenset({"can", "sil"})
_RUN_META_KEYS = ("system", "target_col", "model", "cp_method")
KLD_PAIR_SCOPE_ALL = "all"
KLD_PAIR_SCOPE_ADJ = "adj"
KLD_PAIR_SCOPES = frozenset({KLD_PAIR_SCOPE_ALL, KLD_PAIR_SCOPE_ADJ})
# RQ2.1 ladder-summary marker for the full-matrix (system-wide) row.
KLD_SUMMARY_LADDER_ALL_WORKLOADS = "all_workloads"
# 2x2 grid layout: rows = model, cols = CP (CV+ | Split-Localized).
_KLD_GRID_MODEL_ROWS: tuple[tuple[str, str], ...] = (
    ("lasso_regression", "Lasso-Regression"),
    ("random_forest", "Random Forest"),
)
# Typography reference: selected KLD 2×2 with 7 workloads → figsize width 12 in,
# fontsize 12 (matches PostgreSQL violin/selected-KLD look).
KLD_REF_FIG_WIDTH = 12.0
KLD_REF_FONTSIZE = 12.0
KLD_CBAR_SHRINK = 0.25
KLD_CBAR_FRACTION = 0.046
KLD_CBAR_PAD = 0.04


def slugify_path_part(value: str) -> str:
    """Make a short filesystem-safe path fragment."""

    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value).strip())
    slug = re.sub(r"_+", "_", slug).strip("._-")
    return slug or "unnamed"


def build_run_slug(run_key: str, run_info: dict[str, Any]) -> str:
    """Build a deterministic output folder name for one run."""

    meta = run_info["meta"]
    parts = [
        meta["system"],
        meta["target_col"],
        meta["model"],
        meta["cp_method"],
        run_key,
    ]
    return "__".join(slugify_path_part(part) for part in parts)


def _validate_required_columns(
    df: pd.DataFrame, *, required_cols: set[str], label: str
) -> None:
    missing_cols = sorted(required_cols.difference(df.columns))
    if missing_cols:
        raise ValueError(f"{label}: missing required columns: {missing_cols}")


def _ensure_no_nans(df: pd.DataFrame, *, cols: list[str], label: str) -> None:
    nan_counts = df[cols].isna().sum()
    bad_cols = {col: int(count) for col, count in nan_counts.items() if int(count) > 0}
    if bad_cols:
        raise ValueError(f"{label}: NaNs found in required columns: {bad_cols}")


def _deduplicate_xz_base_corpora(metric_df: pd.DataFrame, *, label: str) -> pd.DataFrame:
    """Drop the known duplicate xz base corpora rows after validating them."""

    dup_mask = metric_df.duplicated(["workload_id", "config_id"], keep=False)
    if not dup_mask.any():
        return metric_df

    dup_df = metric_df.loc[dup_mask].copy()
    duplicate_workloads = set(dup_df["workload_id"].astype(str).unique())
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

    deduped_df = metric_df.drop_duplicates(["workload_id", "config_id"], keep="first")
    return deduped_df.sort_values(["workload_id", "config_id"]).reset_index(drop=True)


def prepare_workload_metric_df(
    sample_df: pd.DataFrame,
    *,
    system: str,
    metric_col: str,
    run_key: str,
) -> pd.DataFrame:
    """Prepare one metric row per workload/config pair for workload KLD."""

    label = f"{run_key} | workload-kld"
    required_cols = {"workload_id", "config_id", metric_col}
    _validate_required_columns(sample_df, required_cols=required_cols, label=label)

    optional_cols = [
        col
        for col in ("system", "workload_ladder", "analysis_workload_ladder")
        if col in sample_df.columns
    ]
    metric_df = sample_df[list(required_cols) + optional_cols].copy()
    metric_df["workload_id"] = metric_df["workload_id"].astype(str)
    metric_df["config_id"] = metric_df["config_id"].astype(str)

    _ensure_no_nans(metric_df, cols=["workload_id", "config_id", metric_col], label=label)

    if system == "xz":
        metric_df = _deduplicate_xz_base_corpora(metric_df, label=label)

    dup_mask = metric_df.duplicated(["workload_id", "config_id"], keep=False)
    if dup_mask.any():
        preview = (
            metric_df.loc[dup_mask, ["workload_id", "config_id"]]
            .drop_duplicates()
            .to_dict(orient="records")
        )
        raise ValueError(
            f"{label}: expected one row per workload_id x config_id after preprocessing, "
            f"but found duplicates: {preview}"
        )

    counts = metric_df.groupby("workload_id")["config_id"].nunique()
    too_small = {str(idx): int(val) for idx, val in counts.items() if int(val) < 2}
    if too_small:
        raise ValueError(
            f"{label}: each workload needs at least 2 configurations for KLD, "
            f"but found too few for: {too_small}"
        )

    return metric_df.sort_values(["workload_id", "config_id"]).reset_index(drop=True)


def classify_constant_workloads(
    metric_df: pd.DataFrame,
    *,
    metric_col: str,
) -> dict[str, str]:
    """Return workloads that have no variation in the selected metric."""

    grouped = metric_df.groupby("workload_id")[metric_col].nunique(dropna=False)
    return {
        str(workload_id): "constant_metric"
        for workload_id, n_unique in grouped.items()
        if int(n_unique) <= 1
    }


def exclude_constant_workloads(
    metric_df: pd.DataFrame,
    *,
    metric_col: str,
    run_key: str,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Exclude constant-metric workloads and report the reasons."""

    label = f"{run_key} | workload-kld"
    excluded = classify_constant_workloads(metric_df, metric_col=metric_col)
    if not excluded:
        return metric_df, {}

    print(
        f"Ausschluss {label}: {len(excluded)} Workload(s) ohne Variation in "
        f"{metric_col!r}: {sorted(excluded)}"
    )
    filtered_df = metric_df.loc[
        ~metric_df["workload_id"].astype(str).isin(set(excluded))
    ].copy()
    remaining_workloads = filtered_df["workload_id"].astype(str).nunique()
    if int(remaining_workloads) < 2:
        raise ValueError(
            f"{label}: Nach Ausschluss konstanter Workloads bleiben nur "
            f"{remaining_workloads} Workload(s) uebrig; KLD-Matrix nicht moeglich."
        )
    return filtered_df, excluded


def _to_2d_samples(samples: Any, *, label: str) -> np.ndarray:
    """Convert samples to a 2D float array of shape (n_samples, n_dims)."""

    arr = np.asarray(samples, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(-1, 1)
    elif arr.ndim != 2:
        raise ValueError(f"{label}: expected 1D or 2D samples, got ndim={arr.ndim}")

    if arr.shape[0] < 2:
        raise ValueError(f"{label}: need at least 2 samples, got {arr.shape[0]}")
    if np.isnan(arr).any():
        raise ValueError(f"{label}: samples contain NaNs")
    return arr


def _first_positive_neighbour_distances(
    source: np.ndarray,
    target: np.ndarray,
    *,
    same_dataset: bool,
    label: str,
) -> np.ndarray:
    """Return the first strictly positive neighbour distance per source row."""

    n_source = source.shape[0]
    n_target = target.shape[0]
    tree = cKDTree(target)

    if same_dataset and n_target < 2:
        raise ValueError(f"{label}: same-dataset neighbour search needs at least 2 samples.")

    initial_k = min(n_target, 8 if not same_dataset else 9)
    distances, _ = tree.query(source, k=initial_k)
    if initial_k == 1:
        distances = distances.reshape(-1, 1)

    positive = np.where(distances > 0, distances, np.inf)
    best = positive.min(axis=1)
    unresolved = np.isinf(best)

    if unresolved.any():
        brute_target = np.asarray(target, dtype=float)
        for idx in np.where(unresolved)[0]:
            dists = np.linalg.norm(brute_target - source[idx], axis=1)
            positive_dists = dists[dists > 0]
            if positive_dists.size == 0:
                raise ValueError(
                    f"{label}: could not determine a positive neighbour distance for sample "
                    f"{idx}. This usually means the sample set has no variation."
                )
            best[idx] = float(positive_dists.min())

    return best


def estimate_kl_divergence(samples_p: Any, samples_q: Any) -> float:
    """Estimate asymmetric KLD ``D(P || Q)`` from sample sets.

    This follows the continuous nearest-neighbour estimation idea used by Dorn et al.'s
    companion code, adapted here as an independent implementation for 1D/2D samples.
    """

    x = _to_2d_samples(samples_p, label="samples_p")
    y = _to_2d_samples(samples_q, label="samples_q")

    if x.shape[1] != y.shape[1]:
        raise ValueError(
            f"Dimension mismatch: samples_p has d={x.shape[1]}, samples_q has d={y.shape[1]}"
        )

    if np.array_equal(x, y):
        return 0.0

    n, d = x.shape
    m, _ = y.shape

    r = _first_positive_neighbour_distances(
        x, x, same_dataset=True, label="samples_p -> samples_p"
    )
    s = _first_positive_neighbour_distances(
        x, y, same_dataset=False, label="samples_p -> samples_q"
    )

    kld = -np.log(r / s).sum() * d / n + np.log(m / (n - 1.0))
    return max(0.0, float(kld))


def compute_pairwise_workload_kld(
    metric_df: pd.DataFrame,
    *,
    run_info: dict[str, Any],
    run_key: str,
    metric_col: str = DEFAULT_METRIC_COL,
) -> pd.DataFrame:
    """Compute pairwise workload KLD values for one run."""

    label = f"{run_key} | workload-kld"
    _validate_required_columns(
        metric_df,
        required_cols={"workload_id", "config_id", metric_col},
        label=label,
    )
    _ensure_no_nans(metric_df, cols=["workload_id", "config_id", metric_col], label=label)

    workloads = sorted(metric_df["workload_id"].astype(str).unique().tolist())
    samples_by_workload: dict[str, np.ndarray] = {}
    for workload_id in workloads:
        samples = (
            metric_df.loc[
                metric_df["workload_id"].astype(str) == workload_id,
                metric_col,
            ]
            .to_numpy(dtype=float)
        )
        if np.isnan(samples).any():
            raise ValueError(f"{label}: NaNs found in samples for workload {workload_id!r}.")
        samples_by_workload[workload_id] = samples

    rows: list[dict[str, Any]] = []
    meta = run_info["meta"]
    for workload_a in workloads:
        for workload_b in workloads:
            kld = estimate_kl_divergence(
                samples_by_workload[workload_a],
                samples_by_workload[workload_b],
            )
            rows.append(
                {
                    "run_key": run_key,
                    "system": meta["system"],
                    "target_col": meta["target_col"],
                    "model": meta["model"],
                    "cp_method": meta["cp_method"],
                    "metric_col": metric_col,
                    "workload_a": workload_a,
                    "workload_b": workload_b,
                    "n_samples_workload_a": int(len(samples_by_workload[workload_a])),
                    "n_samples_workload_b": int(len(samples_by_workload[workload_b])),
                    "kld": float(kld),
                }
            )

    return pd.DataFrame(rows)


def build_kld_matrix(pairwise_df: pd.DataFrame) -> pd.DataFrame:
    """Pivot long pairwise KLD results into a workload x workload matrix."""

    if pairwise_df.empty:
        return pd.DataFrame()

    required_cols = {"workload_a", "workload_b", "kld"}
    _validate_required_columns(
        pairwise_df,
        required_cols=required_cols,
        label="build_kld_matrix",
    )
    matrix_df = pairwise_df.pivot(index="workload_a", columns="workload_b", values="kld")
    if matrix_df.isna().any().any():
        missing = int(matrix_df.isna().sum().sum())
        raise ValueError(f"KLD matrix contains {missing} NaN cells after pivot.")
    return matrix_df.sort_index(axis=0).sort_index(axis=1)


def get_kld_output_dir(
    output_root: Path, *, run_key: str, run_info: dict[str, Any]
) -> Path:
    """Return the artifact directory for one run."""

    return Path(output_root) / build_run_slug(run_key, run_info)


def _build_metadata(
    *,
    run_key: str,
    run_info: dict[str, Any],
    metric_col: str,
    output_dir: Path,
    n_workloads: int,
    n_workloads_before_exclusion: int,
    n_rows_input: int,
    excluded_constant_workloads: dict[str, str],
) -> dict[str, Any]:
    """Build reproducibility metadata for one persisted KLD analysis."""

    meta = run_info["meta"]
    run_dir = run_info["paths"]["run_dir"]
    return {
        "run_key": run_key,
        "system": meta["system"],
        "target_col": meta["target_col"],
        "model": meta["model"],
        "cp_method": meta["cp_method"],
        "metric_col": metric_col,
        "n_input_rows": int(n_rows_input),
        "n_workloads_before_exclusion": int(n_workloads_before_exclusion),
        "n_workloads": int(n_workloads),
        "n_excluded_constant_workloads": int(len(excluded_constant_workloads)),
        "excluded_constant_workloads": excluded_constant_workloads,
        "source_run_dir": str(run_dir),
        "output_dir": str(output_dir),
        "kld_direction": "D(P||Q) with workload_a as P and workload_b as Q",
        "kld_estimator": "continuous nearest-neighbour sample estimator",
        "kld_estimator_reference": "Perez-Cruz 2008 style estimator; conceptually aligned with Dorn companion code",
        "kld_threshold_default_plot": DEFAULT_KLD_THRESHOLD,
        "workload_axis": "all workload_id values of the run",
        "xz_duplicate_policy": "deduplicate can/sil duplicate workload_id x config_id rows after validation",
        "nan_policy": "raise error",
        "constant_workload_policy": "exclude workloads with <= 1 unique metric value and record them in metadata",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "pandas_version": pd.__version__,
    }


def persist_kld_artifacts_for_run(
    run_info: dict[str, Any],
    *,
    run_key: str,
    output_root: Path,
    metric_col: str = DEFAULT_METRIC_COL,
) -> dict[str, Any]:
    """Compute and persist KLD artifacts for one run."""

    sample_df = run_info["data"]["metrics_per_sample_df"]
    system = str(run_info["meta"]["system"])
    prepared_df = prepare_workload_metric_df(
        sample_df,
        system=system,
        metric_col=metric_col,
        run_key=run_key,
    )
    n_workloads_before_exclusion = int(
        prepared_df["workload_id"].astype(str).nunique()
    )
    prepared_df, excluded_constant_workloads = exclude_constant_workloads(
        prepared_df,
        metric_col=metric_col,
        run_key=run_key,
    )
    pairwise_df = compute_pairwise_workload_kld(
        prepared_df,
        run_info=run_info,
        run_key=run_key,
        metric_col=metric_col,
    )
    matrix_df = build_kld_matrix(pairwise_df)

    output_dir = get_kld_output_dir(output_root, run_key=run_key, run_info=run_info)
    output_dir.mkdir(parents=True, exist_ok=True)

    pairwise_csv = output_dir / "pairwise_kld_long.csv"
    matrix_csv = output_dir / "pairwise_kld_matrix.csv"
    metadata_json = output_dir / "pairwise_kld_metadata.json"

    pairwise_df.to_csv(pairwise_csv, index=False)
    matrix_df.to_csv(matrix_csv)

    metadata = _build_metadata(
        run_key=run_key,
        run_info=run_info,
        metric_col=metric_col,
        output_dir=output_dir,
        n_workloads=int(matrix_df.shape[0]),
        n_workloads_before_exclusion=n_workloads_before_exclusion,
        n_rows_input=int(len(prepared_df)),
        excluded_constant_workloads=excluded_constant_workloads,
    )
    with metadata_json.open("w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2)

    return {
        **{key: run_info["meta"][key] for key in _RUN_META_KEYS},
        "run_key": run_key,
        "metric_col": metric_col,
        "n_workloads_before_exclusion": n_workloads_before_exclusion,
        "n_workloads": int(matrix_df.shape[0]),
        "n_excluded_constant_workloads": int(len(excluded_constant_workloads)),
        "excluded_constant_workloads": ", ".join(sorted(excluded_constant_workloads)),
        "output_dir": str(output_dir),
        "pairwise_csv": str(pairwise_csv),
        "matrix_csv": str(matrix_csv),
        "metadata_json": str(metadata_json),
    }


def persist_kld_artifacts_for_runs(
    runs: dict[str, dict[str, Any]],
    *,
    output_root: Path,
    metric_col: str = DEFAULT_METRIC_COL,
) -> pd.DataFrame:
    """Compute and persist KLD artifacts for all runs in the notebook."""

    records = []
    for run_key, run_info in sorted(runs.items()):
        record = persist_kld_artifacts_for_run(
            run_info,
            run_key=run_key,
            output_root=output_root,
            metric_col=metric_col,
        )
        records.append(record)

    manifest_df = pd.DataFrame(records)
    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    manifest_csv = output_root / "kld_manifest.csv"
    manifest_df.to_csv(manifest_csv, index=False)
    return manifest_df


def load_kld_manifest(output_root: Path) -> pd.DataFrame:
    """Load the persisted KLD manifest."""

    manifest_csv = Path(output_root) / "kld_manifest.csv"
    if not manifest_csv.exists():
        raise FileNotFoundError(f"Missing KLD manifest: {manifest_csv}")
    return pd.read_csv(manifest_csv)


def _round_pct(value: float) -> int | float:
    """Round a percentage to a whole number; keep NaN unchanged."""

    if value != value:  # NaN
        return value
    return int(round(float(value)))


def _ordered_square_kld_matrix(matrix_df: pd.DataFrame) -> pd.DataFrame:
    """Return a str-labeled square KLD matrix sorted by workload id."""

    labels = sorted(str(label) for label in matrix_df.index.astype(str).tolist())
    ordered = matrix_df.copy()
    ordered.index = ordered.index.astype(str)
    ordered.columns = ordered.columns.astype(str)
    return ordered.loc[labels, labels]


def summarize_kld_matrix(
    matrix_df: pd.DataFrame,
    *,
    symmetry_tolerance: float = 0.2,
    pair_scope: str = KLD_PAIR_SCOPE_ALL,
) -> dict[str, Any]:
    """Summarize one asymmetric KLD matrix (bins + pair symmetry).

    Directed entries feed the KLD bins ``<= 0.5``, ``(0.5, 1.0]``, and ``> 1.0``.

    ``pair_scope``:
    - ``all``: all directed off-diagonal entries (``n*(n-1)``) and all unordered
      pairs (``n*(n-1)/2``) for symmetry (default, RQ1.1).
    - ``adj``: consecutive neighbors in sorted workload-id order; directed
      count is ``2*(n-1)`` (A→B and B→A), unordered neighbor pairs ``n-1``.

    Unordered pairs are classified as symmetric when
    ``|KLD(A→B) - KLD(B→A)| <= symmetry_tolerance``, otherwise asymmetric.
    The diagonal is excluded from both analyses.
    """

    if matrix_df.empty:
        raise ValueError("Cannot summarize an empty KLD matrix.")
    if matrix_df.shape[0] != matrix_df.shape[1]:
        raise ValueError(
            f"KLD matrix is not square: shape={matrix_df.shape}."
        )
    if list(matrix_df.index.astype(str)) != list(matrix_df.columns.astype(str)):
        raise ValueError("KLD matrix index and columns do not match.")
    if matrix_df.isna().any().any():
        missing = int(matrix_df.isna().sum().sum())
        raise ValueError(f"Cannot summarize KLD matrix with {missing} NaN cells.")
    if symmetry_tolerance < 0:
        raise ValueError(
            f"symmetry_tolerance must be >= 0, got {symmetry_tolerance}."
        )
    if pair_scope not in KLD_PAIR_SCOPES:
        raise ValueError(
            f"Unknown pair_scope={pair_scope!r}. "
            f"Expected one of {sorted(KLD_PAIR_SCOPES)}."
        )

    if pair_scope == KLD_PAIR_SCOPE_ADJ:
        working_df = _ordered_square_kld_matrix(matrix_df)
    else:
        working_df = matrix_df.copy()
        working_df.index = working_df.index.astype(str)
        working_df.columns = working_df.columns.astype(str)

    values = working_df.to_numpy(dtype=float)
    n_workloads = int(values.shape[0])

    if pair_scope == KLD_PAIR_SCOPE_ALL:
        off_diag_mask = ~np.eye(n_workloads, dtype=bool)
        directed = values[off_diag_mask]
        iu, ju = np.triu_indices(n_workloads, k=1)
    else:
        # Adjacent directed pairs: (i -> i+1) and (i+1 -> i).
        directed_list: list[float] = []
        iu_list: list[int] = []
        ju_list: list[int] = []
        for i in range(n_workloads - 1):
            directed_list.append(float(values[i, i + 1]))
            directed_list.append(float(values[i + 1, i]))
            iu_list.append(i)
            ju_list.append(i + 1)
        directed = np.asarray(directed_list, dtype=float)
        iu = np.asarray(iu_list, dtype=int)
        ju = np.asarray(ju_list, dtype=int)

    n_directed = int(directed.size)
    if n_directed == 0:
        pct_le_0_5 = float("nan")
        pct_gt_0_5_le_1_0 = float("nan")
        pct_gt_1_0 = float("nan")
    else:
        pct_le_0_5 = 100.0 * float(np.mean(directed <= 0.5))
        pct_gt_0_5_le_1_0 = 100.0 * float(
            np.mean((directed > 0.5) & (directed <= 1.0))
        )
        pct_gt_1_0 = 100.0 * float(np.mean(directed > 1.0))

    n_pairs = int(iu.size)
    if n_pairs == 0:
        pct_symmetric = float("nan")
        pct_asymmetric = float("nan")
    else:
        abs_diff = np.abs(values[iu, ju] - values[ju, iu])
        is_symmetric = abs_diff <= symmetry_tolerance
        pct_symmetric = 100.0 * float(np.mean(is_symmetric))
        pct_asymmetric = 100.0 * float(np.mean(~is_symmetric))

    return {
        "n_workloads": n_workloads,
        "n_directed_off_diag": n_directed,
        "n_unordered_pairs": n_pairs,
        "pct_kld_le_0_5": pct_le_0_5,
        "pct_kld_gt_0_5_le_1_0": pct_gt_0_5_le_1_0,
        "pct_kld_gt_1_0": pct_gt_1_0,
        "pct_symmetric_pairs": pct_symmetric,
        "pct_asymmetric_pairs": pct_asymmetric,
        "symmetry_tolerance": float(symmetry_tolerance),
        "pair_scope": str(pair_scope),
    }


def summarize_persisted_kld_matrices(
    output_root: Path,
    *,
    symmetry_tolerance: float = 0.2,
    systems: list[str] | tuple[str, ...] | None = None,
    save_path: Path | None = None,
) -> pd.DataFrame:
    """Build a systematic KLD summary table from persisted matrix CSVs.

    One row per manifest combination ``system × target_col × model × cp_method``.
    Percentage columns are rounded to whole percentages. If ``save_path`` is set,
    the table is written as CSV.
    """

    manifest_df = load_kld_manifest(output_root)
    if systems is not None:
        allowed = {str(system) for system in systems}
        manifest_df = manifest_df.loc[
            manifest_df["system"].astype(str).isin(allowed)
        ].copy()
        if manifest_df.empty:
            raise ValueError(
                f"No persisted KLD runs found for systems={sorted(allowed)!r}."
            )

    sort_cols = ["system", "target_col", "model", "cp_method"]
    manifest_df = manifest_df.sort_values(sort_cols).reset_index(drop=True)

    records: list[dict[str, Any]] = []
    for row in manifest_df.itertuples(index=False):
        matrix_df = _load_kld_matrix_csv(Path(row.matrix_csv))
        summary = summarize_kld_matrix(
            matrix_df,
            symmetry_tolerance=symmetry_tolerance,
        )
        records.append(
            {
                "system": str(row.system),
                "target_col": str(row.target_col),
                "model": str(row.model),
                "cp_method": str(row.cp_method),
                "n_workloads": summary["n_workloads"],
                "pct_kld_le_0_5": _round_pct(summary["pct_kld_le_0_5"]),
                "pct_kld_gt_0_5_le_1_0": _round_pct(
                    summary["pct_kld_gt_0_5_le_1_0"]
                ),
                "pct_kld_gt_1_0": _round_pct(summary["pct_kld_gt_1_0"]),
                "pct_asymmetric_pairs": _round_pct(
                    summary["pct_asymmetric_pairs"]
                ),
                "pct_symmetric_pairs": _round_pct(
                    summary["pct_symmetric_pairs"]
                ),
                "n_directed_off_diag": summary["n_directed_off_diag"],
                "n_unordered_pairs": summary["n_unordered_pairs"],
            }
        )

    summary_df = pd.DataFrame.from_records(records)
    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        summary_df.to_csv(save_path, index=False)
    return summary_df


_KLD_BIN_PCT_COLS: tuple[str, ...] = (
    "pct_kld_le_0_5",
    "pct_kld_gt_0_5_le_1_0",
    "pct_kld_gt_1_0",
)


def _cp_method_group_label(cp_method: str) -> str:
    """Collapse split_localized* variants into one display label."""

    method = str(cp_method)
    if method == "cv_plus":
        return "CV+"
    if method == "split_localized" or method.startswith("split_localized_"):
        return "Split-Localized"
    return method


def _model_group_label(model: str) -> str:
    """Map model keys to short display labels."""

    labels = {
        "lasso_regression": "Lasso-Regression",
        "random_forest": "Random Forest",
    }
    return labels.get(str(model), str(model))


def aggregate_kld_bin_shares(
    summary_df: pd.DataFrame,
    *,
    group_cols: list[str] | tuple[str, ...],
) -> pd.DataFrame:
    """Mean KLD bin shares over summary rows, grouped by ``group_cols``.

    Means are rounded to whole percentages. Adds ``n_combinations`` for the
    number of summarized rows in each group.
    """

    if summary_df.empty:
        raise ValueError("Cannot aggregate an empty KLD summary table.")
    missing_group = [c for c in group_cols if c not in summary_df.columns]
    if missing_group:
        raise ValueError(f"Missing group columns in summary: {missing_group}")
    missing_bins = [c for c in _KLD_BIN_PCT_COLS if c not in summary_df.columns]
    if missing_bins:
        raise ValueError(f"Missing bin columns in summary: {missing_bins}")

    grouped = (
        summary_df.groupby(list(group_cols), dropna=False, sort=True)[
            list(_KLD_BIN_PCT_COLS)
        ]
        .mean()
        .reset_index()
    )
    counts = (
        summary_df.groupby(list(group_cols), dropna=False, sort=True)
        .size()
        .rename("n_combinations")
        .reset_index()
    )
    aggregated = grouped.merge(counts, on=list(group_cols), how="left")
    for col in _KLD_BIN_PCT_COLS:
        aggregated[col] = aggregated[col].map(_round_pct)
    return aggregated


def build_kld_bin_share_aggregations(
    summary_df: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Build mean bin-share tables for CP, model, system×target, and system."""

    working_df = summary_df.copy()
    working_df["cp_method_group"] = working_df["cp_method"].map(
        _cp_method_group_label
    )
    working_df["model_group"] = working_df["model"].map(_model_group_label)

    return {
        "cp_method": aggregate_kld_bin_shares(
            working_df, group_cols=["cp_method_group"]
        ),
        "model": aggregate_kld_bin_shares(
            working_df, group_cols=["model_group"]
        ),
        "system_target": aggregate_kld_bin_shares(
            working_df, group_cols=["system", "target_col"]
        ),
        "system": aggregate_kld_bin_shares(working_df, group_cols=["system"]),
    }


_KLD_SCOPE_DISPLAY_ORDER: dict[str, int] = {
    KLD_SUMMARY_LADDER_ALL_WORKLOADS: 0,
    KLD_PAIR_SCOPE_ALL: 1,
    KLD_PAIR_SCOPE_ADJ: 2,
}


def _sort_kld_aggregation_by_scope(
    aggregated_df: pd.DataFrame,
    *,
    group_cols: Sequence[str],
) -> pd.DataFrame:
    """Stable sort: ``all_workloads``, then ``all``, then ``adj`` within groups."""

    if aggregated_df.empty:
        return aggregated_df.reset_index(drop=True)

    working = aggregated_df.assign(
        _scope_order=aggregated_df["Scope"].map(_KLD_SCOPE_DISPLAY_ORDER).fillna(99)
        if "Scope" in aggregated_df.columns
        else 0
    )
    sort_cols = [
        "_scope_order" if col == "Scope" else col for col in group_cols
    ]
    return (
        working.sort_values(sort_cols)
        .drop(columns=["_scope_order"])
        .reset_index(drop=True)
    )


def build_kld_ladder_bin_share_aggregations(
    summary_df: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """RQ2.1 mean bin-share tables, always crossed with ``Scope``.

    Aggregations:
    - CP-Methode × Scope
    - ML-Modell × Scope
    - System × Target × Scope
    - System × Scope
    - System × Workload-Familie (``analysis_workload_ladder``) × Scope

    System-wide ``all_workloads`` rows are excluded so each workload family
    contributes once (no double-counting with the full-matrix summary row).
    Within each aggregation, ``Scope=all`` and ``Scope=adj`` stay separate.
    """

    required = {"Scope", "analysis_workload_ladder", "cp_method", "model", "system"}
    missing = sorted(required.difference(summary_df.columns))
    if missing:
        raise ValueError(
            "kld_ladder_summary_df missing columns for aggregations: "
            f"{missing}."
        )

    # Keep only per-ladder rows; all_workloads would re-count the same families.
    working_df = summary_df.loc[
        summary_df["analysis_workload_ladder"].astype(str)
        != KLD_SUMMARY_LADDER_ALL_WORKLOADS
    ].copy()
    if working_df.empty:
        raise ValueError(
            "No per-ladder KLD summary rows left after excluding "
            f"'{KLD_SUMMARY_LADDER_ALL_WORKLOADS}'."
        )

    working_df["cp_method_group"] = working_df["cp_method"].map(
        _cp_method_group_label
    )
    working_df["model_group"] = working_df["model"].map(_model_group_label)

    specs: dict[str, list[str]] = {
        "cp_method_scope": ["cp_method_group", "Scope"],
        "model_scope": ["model_group", "Scope"],
        "system_target_scope": ["system", "target_col", "Scope"],
        "system_scope": ["system", "Scope"],
        "system_ladder_scope": ["system", "analysis_workload_ladder", "Scope"],
    }
    return {
        key: _sort_kld_aggregation_by_scope(
            aggregate_kld_bin_shares(working_df, group_cols=group_cols),
            group_cols=group_cols,
        )
        for key, group_cols in specs.items()
    }


def merge_rq1_1_into_kld_ladder_aggregations(
    ladder_aggregations: dict[str, pd.DataFrame],
    *,
    rq1_1_summary_df: pd.DataFrame,
    systems: Sequence[str] | None = None,
) -> dict[str, pd.DataFrame]:
    """Attach RQ1.1 full-matrix aggregations as ``Scope=all_workloads``.

    Uses the persisted RQ1.1 systematic summary (one row per combo), not the
    RQ2.1 ``all_workloads`` ladder-table rows. Only merges into aggregations
    without a workload-family dimension (CP / model / system×target / system).
    ``system_ladder_scope`` is left unchanged.
    """

    working = rq1_1_summary_df.copy()
    if systems is not None:
        allowed = {str(system) for system in systems}
        working = working.loc[working["system"].astype(str).isin(allowed)].copy()
    if working.empty:
        raise ValueError(
            "RQ1.1 KLD summary is empty after system filtering; "
            "cannot merge all_workloads reference aggregations."
        )

    rq1_aggs = build_kld_bin_share_aggregations(working)
    key_map = {
        "cp_method_scope": ("cp_method", ["cp_method_group", "Scope"]),
        "model_scope": ("model", ["model_group", "Scope"]),
        "system_target_scope": ("system_target", ["system", "target_col", "Scope"]),
        "system_scope": ("system", ["system", "Scope"]),
    }

    merged: dict[str, pd.DataFrame] = dict(ladder_aggregations)
    for ladder_key, (rq1_key, group_cols) in key_map.items():
        if ladder_key not in merged:
            continue
        reference_df = rq1_aggs[rq1_key].copy()
        reference_df["Scope"] = KLD_SUMMARY_LADDER_ALL_WORKLOADS
        combined = pd.concat([reference_df, merged[ladder_key]], ignore_index=True)
        # Align column order to the ladder aggregation frame.
        preferred = [
            col
            for col in merged[ladder_key].columns
            if col in combined.columns
        ]
        remaining = [col for col in combined.columns if col not in preferred]
        merged[ladder_key] = _sort_kld_aggregation_by_scope(
            combined.loc[:, preferred + remaining],
            group_cols=group_cols,
        )
    return merged


def _format_bin_share_clause(
    *,
    entity_label: str,
    pct_le_0_5: float,
    pct_gt_0_5_le_1_0: float,
    pct_gt_1_0: float,
    lead_in: str | None = None,
) -> str:
    """One German clause for mean KLD bin shares of a group."""

    lead = lead_in if lead_in is not None else f"Bei {entity_label} liegen"
    return (
        f"{lead} im Mittel etwa {int(pct_le_0_5)}% der gerichteten "
        f"KLD-Werte bei höchstens 0.5, etwa {int(pct_gt_0_5_le_1_0)}% "
        f"zwischen 0.5 und 1.0, und etwa {int(pct_gt_1_0)}% über 1.0"
    )


def format_kld_bin_share_aggregation_texts(
    aggregations: dict[str, pd.DataFrame],
) -> dict[str, str]:
    """Build short German prose summaries for the four aggregations."""

    texts: dict[str, str] = {}

    cp_parts: list[str] = []
    for row in aggregations["cp_method"].itertuples(index=False):
        label = str(row.cp_method_group)
        entity = "Split-Localized-CP" if label == "Split-Localized" else label
        lead_in = None
        if cp_parts and label == "Split-Localized":
            lead_in = "Dagegen liegen bei Split-Localized-CP"
        cp_parts.append(
            _format_bin_share_clause(
                entity_label=entity,
                pct_le_0_5=row.pct_kld_le_0_5,
                pct_gt_0_5_le_1_0=row.pct_kld_gt_0_5_le_1_0,
                pct_gt_1_0=row.pct_kld_gt_1_0,
                lead_in=lead_in,
            )
        )
    texts["cp_method"] = ". ".join(cp_parts) + ("." if cp_parts else "")

    model_parts = [
        _format_bin_share_clause(
            entity_label=str(row.model_group),
            pct_le_0_5=row.pct_kld_le_0_5,
            pct_gt_0_5_le_1_0=row.pct_kld_gt_0_5_le_1_0,
            pct_gt_1_0=row.pct_kld_gt_1_0,
        )
        for row in aggregations["model"].itertuples(index=False)
    ]
    texts["model"] = ". ".join(model_parts) + ("." if model_parts else "")

    system_target_parts = [
        _format_bin_share_clause(
            entity_label=f"{row.system} / {row.target_col}",
            pct_le_0_5=row.pct_kld_le_0_5,
            pct_gt_0_5_le_1_0=row.pct_kld_gt_0_5_le_1_0,
            pct_gt_1_0=row.pct_kld_gt_1_0,
        )
        for row in aggregations["system_target"].itertuples(index=False)
    ]
    texts["system_target"] = (
        ". ".join(system_target_parts) + ("." if system_target_parts else "")
    )

    system_parts = [
        _format_bin_share_clause(
            entity_label=str(row.system),
            pct_le_0_5=row.pct_kld_le_0_5,
            pct_gt_0_5_le_1_0=row.pct_kld_gt_0_5_le_1_0,
            pct_gt_1_0=row.pct_kld_gt_1_0,
        )
        for row in aggregations["system"].itertuples(index=False)
    ]
    texts["system"] = ". ".join(system_parts) + ("." if system_parts else "")

    return texts


def format_kld_ladder_bin_share_aggregation_texts(
    aggregations: dict[str, pd.DataFrame],
) -> dict[str, str]:
    """German prose summaries for RQ2.1 Scope-crossed KLD aggregations."""

    def _parts_from_rows(
        frame: pd.DataFrame,
        *,
        entity_from_row,
    ) -> str:
        clauses = [
            _format_bin_share_clause(
                entity_label=entity_from_row(row),
                pct_le_0_5=row.pct_kld_le_0_5,
                pct_gt_0_5_le_1_0=row.pct_kld_gt_0_5_le_1_0,
                pct_gt_1_0=row.pct_kld_gt_1_0,
            )
            for row in frame.itertuples(index=False)
        ]
        return ". ".join(clauses) + ("." if clauses else "")

    return {
        "cp_method_scope": _parts_from_rows(
            aggregations["cp_method_scope"],
            entity_from_row=lambda row: (
                f"{'Split-Localized-CP' if str(row.cp_method_group) == 'Split-Localized' else row.cp_method_group}"
                f" / Scope={row.Scope}"
            ),
        ),
        "model_scope": _parts_from_rows(
            aggregations["model_scope"],
            entity_from_row=lambda row: f"{row.model_group} / Scope={row.Scope}",
        ),
        "system_target_scope": _parts_from_rows(
            aggregations["system_target_scope"],
            entity_from_row=lambda row: (
                f"{row.system} / {row.target_col} / Scope={row.Scope}"
            ),
        ),
        "system_scope": _parts_from_rows(
            aggregations["system_scope"],
            entity_from_row=lambda row: f"{row.system} / Scope={row.Scope}",
        ),
        "system_ladder_scope": _parts_from_rows(
            aggregations["system_ladder_scope"],
            entity_from_row=lambda row: (
                f"{row.system} / {row.analysis_workload_ladder} / Scope={row.Scope}"
            ),
        ),
    }


def _load_json(path: Path) -> dict[str, Any]:
    """Load one JSON file."""

    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _build_coverage_unit_label(row: pd.Series) -> str:
    """Build the Dorn-analogue unit label for one KLD run combination."""

    return (
        f"{row['target_col']} | {row['model']} | {row['cp_method']}"
    )


def _extract_workload_ladder_map(
    sample_csv: Path,
    *,
    system: str,
    metric_col: str,
    run_key: str,
    required: bool = True,
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Extract a workload -> analysis_workload_ladder map from one run input."""

    sample_df = pd.read_csv(sample_csv)
    prepared_df = prepare_workload_metric_df(
        sample_df,
        system=system,
        metric_col=metric_col,
        run_key=run_key,
    )
    if "analysis_workload_ladder" not in prepared_df.columns:
        if required:
            raise ValueError(
                f"{run_key}: column 'analysis_workload_ladder' is required for ladder-aware "
                "coverage-set building."
            )
        return {}, {}

    ladder_df = prepared_df.loc[:, ["workload_id", "analysis_workload_ladder"]].copy()
    _ensure_no_nans(
        ladder_df,
        cols=["workload_id", "analysis_workload_ladder"],
        label=f"{run_key} | workload-ladder-map",
    )
    ladder_df["workload_id"] = ladder_df["workload_id"].astype(str)
    ladder_df["analysis_workload_ladder"] = ladder_df["analysis_workload_ladder"].astype(str)

    ladder_values = ladder_df.groupby("workload_id")["analysis_workload_ladder"].unique()
    workload_to_ladder: dict[str, str] = {}
    ambiguous_workloads: dict[str, list[str]] = {}
    for workload_id, values in ladder_values.items():
        unique_values = sorted(str(value) for value in values)
        if len(unique_values) == 1:
            workload_to_ladder[str(workload_id)] = unique_values[0]
        else:
            ambiguous_workloads[str(workload_id)] = unique_values
    return workload_to_ladder, ambiguous_workloads


def load_system_kld_coverage_frame(
    output_root: Path,
    *,
    system: str,
    require_ladder_map: bool = True,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load and combine persisted KLD artifacts for one system.

    Each run combination (``target_col x model x cp_method``) acts like one
    Dorn-style matrix/option. Workloads excluded in any combination are removed
    globally from the combined coverage frame.
    """

    manifest_df = load_kld_manifest(output_root)
    system_manifest_df = (
        manifest_df.loc[manifest_df["system"].astype(str) == str(system)]
        .copy()
        .reset_index(drop=True)
    )
    if system_manifest_df.empty:
        raise ValueError(f"No persisted KLD runs found for system={system!r}.")

    pairwise_frames: list[pd.DataFrame] = []
    metadata_by_unit: dict[str, dict[str, Any]] = {}
    available_workload_sets: list[set[str]] = []
    globally_excluded_workloads: set[str] = set()
    workload_to_ladder: dict[str, str] = {}
    ambiguous_ladder_workloads: dict[str, list[str]] = {}

    for row in system_manifest_df.to_dict(orient="records"):
        row_series = pd.Series(row)
        coverage_unit = _build_coverage_unit_label(row_series)
        metadata = _load_json(Path(row["metadata_json"]))
        pairwise_df = pd.read_csv(Path(row["pairwise_csv"]))
        run_key = str(row["run_key"])
        unit_workload_to_ladder, unit_ambiguous_workloads = _extract_workload_ladder_map(
            Path(metadata["source_run_dir"]) / "metrics_per_sample.csv",
            system=str(system),
            metric_col=str(metadata.get("metric_col", DEFAULT_METRIC_COL)),
            run_key=run_key,
            required=require_ladder_map,
        )

        if pairwise_df.empty:
            raise ValueError(
                f"{system} | {coverage_unit}: persisted pairwise KLD table is empty."
            )

        excluded_here = {
            str(workload_id)
            for workload_id in metadata.get("excluded_constant_workloads", {}).keys()
        }
        globally_excluded_workloads.update(excluded_here)
        for workload_id, ladder_values in unit_ambiguous_workloads.items():
            ambiguous_ladder_workloads.setdefault(workload_id, [])
            ambiguous_ladder_workloads[workload_id] = sorted(
                set(ambiguous_ladder_workloads[workload_id]).union(ladder_values)
            )
        for workload_id, ladder_value in unit_workload_to_ladder.items():
            previous = workload_to_ladder.get(workload_id)
            if previous is None:
                workload_to_ladder[workload_id] = ladder_value
            elif previous != ladder_value:
                ambiguous_ladder_workloads[workload_id] = sorted(
                    {previous, ladder_value, *ambiguous_ladder_workloads.get(workload_id, [])}
                )
                workload_to_ladder.pop(workload_id, None)

        workloads_here = (
            set(pairwise_df["workload_a"].astype(str).unique())
            .intersection(set(pairwise_df["workload_b"].astype(str).unique()))
        )
        available_workload_sets.append(workloads_here)

        unit_df = pairwise_df.rename(
            columns={
                "workload_a": "workload_to_cover",
                "workload_b": "candidate_workload",
            }
        ).copy()
        unit_df["coverage_unit"] = coverage_unit
        pairwise_frames.append(unit_df)
        metadata_by_unit[coverage_unit] = metadata

    shared_workloads = set.intersection(*available_workload_sets) if available_workload_sets else set()
    ambiguous_workload_ids = set(ambiguous_ladder_workloads)
    globally_excluded_workloads.update(ambiguous_workload_ids)
    eligible_workloads = sorted(shared_workloads.difference(globally_excluded_workloads))
    if len(eligible_workloads) < 2:
        raise ValueError(
            f"{system}: after global exclusion and workload intersection only "
            f"{len(eligible_workloads)} workload(s) remain."
        )

    combined_df = pd.concat(pairwise_frames, ignore_index=True)
    combined_df["workload_to_cover"] = combined_df["workload_to_cover"].astype(str)
    combined_df["candidate_workload"] = combined_df["candidate_workload"].astype(str)
    combined_df = combined_df.loc[
        combined_df["workload_to_cover"].isin(eligible_workloads)
        & combined_df["candidate_workload"].isin(eligible_workloads)
    ].copy()

    if combined_df.empty:
        raise ValueError(f"{system}: combined coverage frame is empty after filtering.")

    expected_rows = (
        len(metadata_by_unit)
        * len(eligible_workloads)
        * len(eligible_workloads)
    )
    if len(combined_df) != expected_rows:
        raise ValueError(
            f"{system}: expected {expected_rows} rows after workload intersection, "
            f"but found {len(combined_df)}."
        )

    ladder_map_for_eligible = {
        workload_id: workload_to_ladder[workload_id]
        for workload_id in eligible_workloads
        if workload_id in workload_to_ladder
    }
    meta = {
        "system": str(system),
        "coverage_units": sorted(metadata_by_unit),
        "n_coverage_units": int(len(metadata_by_unit)),
        "shared_workloads_before_global_exclusion": sorted(shared_workloads),
        "n_shared_workloads_before_global_exclusion": int(len(shared_workloads)),
        "globally_excluded_workloads": sorted(globally_excluded_workloads),
        "n_globally_excluded_workloads": int(len(globally_excluded_workloads)),
        "ambiguous_ladder_workloads": ambiguous_ladder_workloads,
        "n_ambiguous_ladder_workloads": int(len(ambiguous_ladder_workloads)),
        "eligible_workloads": eligible_workloads,
        "n_eligible_workloads": int(len(eligible_workloads)),
        "workload_to_ladder": ladder_map_for_eligible,
        "require_ladder_map": bool(require_ladder_map),
        "metadata_by_unit": metadata_by_unit,
    }
    return combined_df, meta


def _coverage_remaining_loss(
    coverage_df: pd.DataFrame,
    *,
    selected_workloads: list[str],
) -> float:
    """Sum the minimum KLD per coverage unit and covered workload."""

    if not selected_workloads:
        return float("inf")

    selected_df = coverage_df.loc[
        coverage_df["candidate_workload"].isin(selected_workloads)
    ].copy()
    if selected_df.empty:
        return float("inf")

    return float(
        selected_df.groupby(["coverage_unit", "workload_to_cover"])["kld"].min().sum()
    )


def coverage_frame_from_kld_matrix(
    matrix_df: pd.DataFrame,
    *,
    coverage_unit: str = "matrix",
) -> pd.DataFrame:
    """Convert one square KLD matrix into a long Dorn-style coverage frame."""

    if matrix_df.empty:
        raise ValueError("Cannot build a coverage frame from an empty KLD matrix.")
    if matrix_df.isna().any().any():
        missing = int(matrix_df.isna().sum().sum())
        raise ValueError(f"KLD matrix contains {missing} NaN cells.")

    work_df = matrix_df.copy()
    work_df.index = work_df.index.astype(str)
    work_df.columns = work_df.columns.astype(str)
    index_set = set(work_df.index)
    column_set = set(work_df.columns)
    if index_set != column_set:
        raise ValueError(
            "KLD matrix index/columns must contain the same workloads for coverage sets."
        )

    long_df = (
        work_df.stack()
        .rename("kld")
        .rename_axis(index=["workload_to_cover", "candidate_workload"])
        .reset_index()
    )
    long_df["coverage_unit"] = str(coverage_unit)
    long_df["kld"] = long_df["kld"].astype(float)
    return long_df.loc[
        :,
        ["coverage_unit", "workload_to_cover", "candidate_workload", "kld"],
    ].copy()


def build_dorn_coverage_set(
    coverage_df: pd.DataFrame,
    *,
    threshold: float = DEFAULT_KLD_THRESHOLD,
    max_set_size: int | None = None,
    workload_to_ladder: dict[str, str] | None = None,
    use_ladder_constraint: bool = False,
    saturation_fraction: float = DEFAULT_SATURATION_FRACTION,
) -> dict[str, Any]:
    """Build Dorn-style greedy coverage sets from a combined coverage table.

    Mirrors ``greedy_representation_set_generation`` from the HyPerf companion
    (Dorn et al.): greedily add the workload that minimizes remaining information
    loss; remove cells covered at ``kld < threshold``; stop when nothing remains
    coverable below the threshold.

    Returns both:
    - ``complete_set`` / ``S•``: full greedy sequence until stopping
    - ``practical_set`` / ``S◦``: prefix whose size is set by the companion
      saturation rule (reduction falls below ``saturation_fraction`` of the
      remaining loss after the first selected workload)

    Note: the companion sets the practical size to the iteration that *triggers*
    saturation (including that workload), while the paper text says "previous
    iteration". This implementation follows the companion code.

    Parameters
    ----------
    max_set_size:
        Optional hard cap (previous BA behaviour). ``None`` runs until the
        companion stop condition.
    use_ladder_constraint:
        If True, at most one workload per ``analysis_workload_ladder`` may enter
        the set (BA extension; not in the companion). Requires ``workload_to_ladder``.
    """

    required_cols = {"coverage_unit", "workload_to_cover", "candidate_workload", "kld"}
    _validate_required_columns(
        coverage_df,
        required_cols=required_cols,
        label="build_dorn_coverage_set",
    )
    _ensure_no_nans(
        coverage_df,
        cols=["coverage_unit", "workload_to_cover", "candidate_workload", "kld"],
        label="build_dorn_coverage_set",
    )
    if saturation_fraction < 0:
        raise ValueError(
            f"saturation_fraction must be >= 0, got {saturation_fraction}"
        )

    all_workloads = sorted(
        coverage_df["candidate_workload"].astype(str).unique().tolist()
    )
    if use_ladder_constraint:
        if not workload_to_ladder:
            raise ValueError(
                "use_ladder_constraint=True requires a non-empty workload_to_ladder map."
            )
        missing_ladders = sorted(set(all_workloads).difference(workload_to_ladder))
        if missing_ladders:
            raise ValueError(
                "Missing analysis_workload_ladder mapping for candidate workloads: "
                f"{missing_ladders}"
            )
        ladder_map = {str(k): str(v) for k, v in workload_to_ladder.items()}
    else:
        ladder_map = {}

    effective_max = len(all_workloads) if max_set_size is None else int(max_set_size)
    if effective_max < 1:
        raise ValueError(f"max_set_size must be >= 1, got {max_set_size}")

    remaining_df = coverage_df.copy()
    selected_workloads: list[str] = []
    results: list[dict[str, Any]] = [
        {
            "step": 0,
            "selected_workload": "No workloads",
            "selected_ladder": None,
            "n_selected_workloads": 0,
            "n_covered_cells_this_step": None,
            "information_loss_within_remaining": float("inf"),
            "information_loss": float("inf"),
            "information_loss_reduction": None,
            "saturation_triggered": False,
            "unfinished_coverage_units": int(
                remaining_df["coverage_unit"].astype(str).nunique()
            ),
            "unfinished_workloads": int(
                remaining_df["workload_to_cover"].astype(str).nunique()
            ),
        }
    ]
    prev_remaining_loss = float("inf")
    loss_after_first_env: float | None = None
    practical_set_size: int | None = None
    id_cols = ["coverage_unit", "workload_to_cover"]

    while (not remaining_df.empty) and (len(selected_workloads) < effective_max):
        # Companion early-stop: no remaining cell is coverable below threshold.
        coverable = remaining_df.loc[remaining_df["kld"] < threshold]
        if coverable.empty:
            break

        covered_ladders = {
            ladder_map[workload_id]
            for workload_id in selected_workloads
            if use_ladder_constraint
        }
        remaining_losses: dict[str, float] = {}
        for workload in all_workloads:
            if workload in selected_workloads:
                continue
            if use_ladder_constraint and ladder_map[workload] in covered_ladders:
                continue
            remaining_losses[workload] = _coverage_remaining_loss(
                remaining_df,
                selected_workloads=[*selected_workloads, workload],
            )

        if not remaining_losses:
            break

        best_workload = min(remaining_losses, key=remaining_losses.get)
        selected_workloads.append(best_workload)

        covered_df = remaining_df.loc[
            (remaining_df["candidate_workload"].astype(str) == best_workload)
            & (remaining_df["kld"] < threshold),
            id_cols,
        ].drop_duplicates()
        n_covered = int(len(covered_df))

        if not covered_df.empty:
            merged = remaining_df.merge(
                covered_df,
                on=id_cols,
                how="left",
                indicator=True,
            )
            remaining_df = (
                merged.loc[merged["_merge"] == "left_only"]
                .drop(columns=["_merge"])
                .reset_index(drop=True)
            )

        if remaining_df.empty:
            loss_within_remaining = 0.0
        else:
            loss_within_remaining = _coverage_remaining_loss(
                remaining_df,
                selected_workloads=selected_workloads,
            )
        loss_whole = _coverage_remaining_loss(
            coverage_df,
            selected_workloads=selected_workloads,
        )

        saturation_triggered = False
        if prev_remaining_loss == float("inf"):
            loss_reduction = None
            loss_after_first_env = float(loss_within_remaining)
            practical_set_size = 1
        else:
            loss_reduction = float(prev_remaining_loss - loss_within_remaining)
            # Companion: mark practical size on the triggering iteration (incl. that WL).
            if (
                practical_set_size == 1
                and loss_after_first_env is not None
                and loss_reduction < float(loss_after_first_env) * float(saturation_fraction)
            ):
                practical_set_size = int(len(selected_workloads))
                saturation_triggered = True
        prev_remaining_loss = float(loss_within_remaining)

        results.append(
            {
                "step": int(len(selected_workloads)),
                "selected_workload": best_workload,
                "selected_ladder": (
                    ladder_map.get(best_workload) if use_ladder_constraint else None
                ),
                "n_selected_workloads": int(len(selected_workloads)),
                "n_covered_cells_this_step": n_covered,
                "information_loss_within_remaining": float(loss_within_remaining),
                "information_loss": float(loss_whole),
                "information_loss_reduction": loss_reduction,
                "saturation_triggered": bool(saturation_triggered),
                "unfinished_coverage_units": int(
                    remaining_df["coverage_unit"].astype(str).nunique()
                )
                if not remaining_df.empty
                else 0,
                "unfinished_workloads": int(
                    remaining_df["workload_to_cover"].astype(str).nunique()
                )
                if not remaining_df.empty
                else 0,
            }
        )

    if not selected_workloads:
        practical_set_size = 0
    elif practical_set_size is None:
        practical_set_size = 1
    practical_set_size = int(min(practical_set_size, len(selected_workloads)))

    complete_set = list(selected_workloads)
    practical_set = complete_set[:practical_set_size]
    selection_log_df = pd.DataFrame(results)
    coverage_completed = bool(
        remaining_df.empty
        or (
            not selection_log_df.empty
            and int(selection_log_df.iloc[-1]["unfinished_coverage_units"]) == 0
        )
    )

    return {
        "complete_set": complete_set,
        "practical_set": practical_set,
        "selected_workloads": complete_set,
        "selection_log_df": selection_log_df,
        "practical_set_size": int(practical_set_size),
        "n_complete": int(len(complete_set)),
        "n_practical": int(len(practical_set)),
        "threshold": float(threshold),
        "max_set_size": int(max_set_size) if max_set_size is not None else None,
        "use_ladder_constraint": bool(use_ladder_constraint),
        "saturation_fraction": float(saturation_fraction),
        "coverage_completed": coverage_completed,
    }


def build_coverage_sets_from_kld_matrix(
    matrix_df: pd.DataFrame,
    *,
    threshold: float = DEFAULT_KLD_THRESHOLD,
    max_set_size: int | None = None,
    workload_to_ladder: dict[str, str] | None = None,
    use_ladder_constraint: bool = False,
    saturation_fraction: float = DEFAULT_SATURATION_FRACTION,
    coverage_unit: str = "matrix",
) -> dict[str, Any]:
    """Build Dorn-style coverage sets from one square KLD heatmap matrix."""

    coverage_df = coverage_frame_from_kld_matrix(
        matrix_df,
        coverage_unit=coverage_unit,
    )
    result = build_dorn_coverage_set(
        coverage_df,
        threshold=threshold,
        max_set_size=max_set_size,
        workload_to_ladder=workload_to_ladder,
        use_ladder_constraint=use_ladder_constraint,
        saturation_fraction=saturation_fraction,
    )
    result["coverage_df"] = coverage_df
    result["coverage_unit"] = str(coverage_unit)
    return result


def format_coverage_set_summary(
    result: dict[str, Any],
    *,
    label: str | None = None,
) -> str:
    """Format complete/practical coverage sets for notebook printing."""

    prefix = f"{label}: " if label else ""
    complete = list(result.get("complete_set", result.get("selected_workloads", [])))
    practical = list(result.get("practical_set", []))
    lines = [
        f"{prefix}S• complete (n={len(complete)}): {complete}",
        f"{prefix}S◦ practical (n={len(practical)}): {practical}",
    ]
    return "\n".join(lines)


def persist_system_coverage_set(
    output_root: Path,
    *,
    system: str,
    threshold: float = DEFAULT_KLD_THRESHOLD,
    max_set_size: int | None = None,
    use_ladder_constraint: bool = False,
    saturation_fraction: float = DEFAULT_SATURATION_FRACTION,
    require_ladder_map: bool | None = None,
    artifact_tag: str | None = None,
) -> dict[str, Any]:
    """Build and persist one Dorn-style system coverage set from persisted KLD artifacts."""

    if require_ladder_map is None:
        require_ladder_map = bool(use_ladder_constraint)

    coverage_df, coverage_meta = load_system_kld_coverage_frame(
        output_root,
        system=system,
        require_ladder_map=require_ladder_map,
    )
    coverage_result = build_dorn_coverage_set(
        coverage_df,
        threshold=threshold,
        max_set_size=max_set_size,
        workload_to_ladder=coverage_meta.get("workload_to_ladder") or None,
        use_ladder_constraint=use_ladder_constraint,
        saturation_fraction=saturation_fraction,
    )
    complete_set = list(coverage_result["complete_set"])
    practical_set = list(coverage_result["practical_set"])
    selection_log_df = coverage_result["selection_log_df"]

    coverage_root = Path(output_root) / "coverage_sets" / slugify_path_part(system)
    if artifact_tag:
        coverage_root = coverage_root / slugify_path_part(artifact_tag)
    coverage_root.mkdir(parents=True, exist_ok=True)

    coverage_csv = coverage_root / "coverage_input.csv"
    selection_log_csv = coverage_root / "coverage_selection_log.csv"
    selected_json = coverage_root / "coverage_selected_workloads.json"
    complete_json = coverage_root / "coverage_complete_set.json"
    practical_json = coverage_root / "coverage_practical_set.json"
    metadata_json = coverage_root / "coverage_metadata.json"

    coverage_df.to_csv(coverage_csv, index=False)
    selection_log_df.to_csv(selection_log_csv, index=False)
    with selected_json.open("w", encoding="utf-8") as handle:
        json.dump(complete_set, handle, indent=2)
    with complete_json.open("w", encoding="utf-8") as handle:
        json.dump(complete_set, handle, indent=2)
    with practical_json.open("w", encoding="utf-8") as handle:
        json.dump(practical_set, handle, indent=2)

    ladder_map = coverage_meta.get("workload_to_ladder", {})
    metadata = {
        "system": str(system),
        "artifact_tag": str(artifact_tag) if artifact_tag is not None else None,
        "threshold": float(threshold),
        "max_set_size": (
            int(max_set_size) if max_set_size is not None else None
        ),
        "use_ladder_constraint": bool(use_ladder_constraint),
        "saturation_fraction": float(saturation_fraction),
        "selected_workloads": complete_set,
        "complete_set": complete_set,
        "practical_set": practical_set,
        "n_selected_workloads": int(len(complete_set)),
        "n_complete": int(len(complete_set)),
        "n_practical": int(len(practical_set)),
        "practical_set_size": int(coverage_result["practical_set_size"]),
        "selected_ladders": [
            ladder_map[workload_id]
            for workload_id in complete_set
            if workload_id in ladder_map
        ],
        "coverage_completed": bool(coverage_result["coverage_completed"]),
        **{
            key: value
            for key, value in coverage_meta.items()
            if key != "metadata_by_unit"
        },
        "coverage_input_csv": str(coverage_csv),
        "coverage_selection_log_csv": str(selection_log_csv),
        "coverage_selected_workloads_json": str(selected_json),
        "coverage_complete_set_json": str(complete_json),
        "coverage_practical_set_json": str(practical_json),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    with metadata_json.open("w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2)

    return {
        "system": str(system),
        "complete_set": complete_set,
        "practical_set": practical_set,
        "selected_workloads": complete_set,
        "selection_log_df": selection_log_df,
        "coverage_df": coverage_df,
        "coverage_result": coverage_result,
        "metadata": metadata,
        "coverage_root": coverage_root,
        "coverage_csv": coverage_csv,
        "selection_log_csv": selection_log_csv,
        "selected_json": selected_json,
        "complete_json": complete_json,
        "practical_json": practical_json,
        "metadata_json": metadata_json,
    }


def _dorn_style_kld_cmap() -> LinearSegmentedColormap:
    """Diverging red/blue colormap with white center, matching Dorn et al."""

    reds_blues = sns.diverging_palette(240, 10, n=5, as_cmap=False)
    colors = [reds_blues[0], reds_blues[1], "white", reds_blues[3], reds_blues[4]]
    return LinearSegmentedColormap.from_list("CustomRedBlue", colors)


def kld_label_fontsize(fig_width: float) -> float:
    """Scale label fontsize with figure width relative to the 7-workload reference."""

    width = float(fig_width)
    if not np.isfinite(width) or width <= 0.0:
        raise ValueError(f"fig_width must be a positive finite number, got {fig_width!r}.")
    return float(KLD_REF_FONTSIZE * (width / KLD_REF_FIG_WIDTH))


def add_kld_colorbar(
    fig: Any,
    mappable: Any,
    ax: Any,
    *,
    fontsize: float,
    shrink: float = KLD_CBAR_SHRINK,
    fraction: float = KLD_CBAR_FRACTION,
    pad: float = KLD_CBAR_PAD,
) -> Any:
    """Attach a short top-right KLD colorbar with scaled tick/label fonts.

    ``shrink`` defaults to about one quarter of the parent axes height; the bar
    stays on the right and is anchored at the top.
    """

    cbar = fig.colorbar(
        mappable,
        ax=ax,
        fraction=float(fraction),
        pad=float(pad),
        shrink=float(shrink),
        anchor=(0.0, 1.0),
        panchor=(1.0, 1.0),
    )
    cbar.set_label("KLD", fontsize=float(fontsize))
    cbar.ax.tick_params(labelsize=float(fontsize))
    return cbar


def _pixel_offsets_in_data(ax: Any, *, pixels: float = 1.0) -> tuple[float, float]:
    """Return ``(|dx|, |dy|)`` data units corresponding to ``pixels`` screen px."""

    inv = ax.transData.inverted()
    origin_disp = ax.transData.transform((0.0, 0.0))
    dx = abs(
        inv.transform((origin_disp[0] + pixels, origin_disp[1]))[0]
        - inv.transform(origin_disp)[0]
    )
    dy = abs(
        inv.transform((origin_disp[0], origin_disp[1] + pixels))[1]
        - inv.transform(origin_disp)[1]
    )
    return float(dx), float(dy)


def _draw_kld_group_rectangles(
    ax: Any,
    spans: Sequence[tuple[int, int]],
    *,
    color: str = "black",
    linewidth: float = 1.0,
    zorder: float = 4,
) -> None:
    """Draw group rectangles on a seaborn KLD heatmap (cell ``i`` in ``[i, i+1]``).

    Spans are half-open ``[start, end)`` in the plotted row/column order. Sides
    that lie on the map border are inset by ~1 screen pixel so the stroke stays
    visible inside the axes.
    """

    x_max = float(max(ax.get_xlim()))
    y_max = float(max(ax.get_ylim()))
    n_edge = max(x_max, y_max)
    dx_px, dy_px = _pixel_offsets_in_data(ax, pixels=1.0)

    for start, end in spans:
        if end <= start:
            continue
        x0 = float(start)
        y0 = float(start)
        x1 = float(end)
        y1 = float(end)
        if start == 0:
            x0 += dx_px
            y0 += dy_px
        if abs(float(end) - n_edge) < 1e-9:
            x1 -= dx_px
            y1 -= dy_px
        width = x1 - x0
        height = y1 - y0
        if width <= 0.0 or height <= 0.0:
            continue
        ax.add_patch(
            Rectangle(
                (x0, y0),
                width,
                height,
                fill=False,
                edgecolor=color,
                linewidth=linewidth,
                linestyle="-",
                zorder=zorder,
                clip_on=True,
            )
        )


def plot_kld_heatmap(
    matrix_df: pd.DataFrame,
    *,
    title: str | None = None,
    threshold: float = DEFAULT_KLD_THRESHOLD,
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
    group_spans: Sequence[tuple[int, int]] | None = None,
    group_overlays: Sequence[Mapping[str, Any]] | None = None,
    annot: bool = True,
    show_xticklabels: bool = False,
    show_yticklabels: bool = False,
    group_linewidth: float = 2.0,
) -> Path | None:
    """Plot one workload KLD heatmap from a precomputed matrix.

    Visual encoding follows Dorn et al. (threshold-centered TwoSlopeNorm with
    saturated high values, custom diverging colormap). Row/column order of
    ``matrix_df`` is left unchanged.

    Thesis figures omit plot titles and workload tick labels (captions live in
    the written work; IDs are unreadable at thesis scale). ``title`` is accepted
    for call-site compatibility but never drawn. Tick labels default to off;
    pass ``show_xticklabels`` / ``show_yticklabels`` only for exploratory use.

    Optional ``group_spans`` draws black rectangles around contiguous workload
    blocks. Optional ``group_overlays`` draws multiple span sets (each mapping
    needs ``spans``; optional ``color``, ``linewidth``, ``zorder``) and takes
    precedence over ``group_spans``. ``annot`` controls cell value numbers.
    """

    _ = title  # kept for API compatibility; thesis captions replace plot titles
    if matrix_df.empty:
        raise ValueError("Cannot plot an empty KLD matrix.")
    if matrix_df.isna().any().any():
        missing = int(matrix_df.isna().sum().sum())
        raise ValueError(f"Cannot plot KLD matrix with {missing} NaN cells.")
    if group_overlays is not None and group_spans is not None:
        raise ValueError(
            "Pass either group_overlays or group_spans, not both."
        )

    fig_width = max(7.0, 0.5 * matrix_df.shape[1])
    fig_height = max(6.0, 0.45 * matrix_df.shape[0])
    label_fontsize = kld_label_fontsize(fig_width)
    # Saturate all values above the threshold (Dorn et al. paper style).
    vmax = threshold * (1 + 10**-10)
    norm = TwoSlopeNorm(vmin=0.0, vcenter=threshold, vmax=vmax)

    cell_linewidths = 0.5 if annot else 0.0
    fig = plt.figure(figsize=(fig_width, fig_height))
    ax = sns.heatmap(
        matrix_df,
        cmap=_dorn_style_kld_cmap(),
        norm=norm,
        annot=annot,
        fmt=".1f",
        linewidths=cell_linewidths,
        linecolor="white",
        xticklabels=bool(show_xticklabels),
        yticklabels=bool(show_yticklabels),
        cbar=False,
        square=True,
    )
    ax.set_box_aspect(1)
    if group_overlays is not None:
        for overlay_idx, overlay in enumerate(group_overlays):
            spans = overlay["spans"]
            _draw_kld_group_rectangles(
                ax,
                spans,
                color=str(overlay.get("color", "black")),
                linewidth=float(overlay.get("linewidth", group_linewidth)),
                zorder=float(overlay.get("zorder", 4 + overlay_idx)),
            )
    elif group_spans is not None:
        _draw_kld_group_rectangles(
            ax,
            group_spans,
            linewidth=float(group_linewidth),
        )
    ax.set_xlabel("")
    ax.set_ylabel("")
    if show_xticklabels:
        plt.xticks(rotation=60, ha="right")
    else:
        ax.set_xticklabels([])
        ax.tick_params(axis="x", which="both", length=0)
    if show_yticklabels:
        plt.yticks(rotation=0)
    else:
        ax.set_yticklabels([])
        ax.tick_params(axis="y", which="both", length=0)
    add_kld_colorbar(
        fig,
        ax.collections[0],
        ax,
        fontsize=label_fontsize,
    )
    plt.tight_layout()

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(save_path, dpi=dpi, bbox_inches="tight")

    if show:
        plt.show()
    plt.close()
    return save_path


def plot_persisted_kld_heatmaps(
    output_root: Path,
    *,
    threshold: float = DEFAULT_KLD_THRESHOLD,
    show: bool = True,
    save: bool = True,
    figure_root: Path | None = None,
    systems: list[str] | tuple[str, ...] | None = None,
    compute_coverage_sets: bool = False,
    coverage_max_set_size: int | None = None,
    coverage_use_ladder_constraint: bool = False,
    coverage_saturation_fraction: float = DEFAULT_SATURATION_FRACTION,
) -> list[Path] | tuple[list[Path], list[dict[str, Any]]]:
    """Load persisted KLD matrices from the manifest and render all heatmaps.

    If ``figure_root`` is set, PNGs are written there with unique names
    ``pairwise_kld_heatmap_{system}_{target_col}_{model}_{cp_method}.png``.
    Otherwise (default) each figure is stored as ``pairwise_kld_heatmap.png``
    inside the corresponding run ``output_dir``.

    If ``systems`` is set, only matching manifest rows are plotted.

    When ``compute_coverage_sets`` is True, Dorn-style S•/S◦ sets are computed
    per heatmap matrix (no ladder constraint by default) and returned alongside
    the figure paths. Summaries are printed after each plot.
    """

    manifest_df = load_kld_manifest(output_root)
    if systems is not None:
        allowed = {str(system) for system in systems}
        manifest_df = manifest_df.loc[
            manifest_df["system"].astype(str).isin(allowed)
        ].copy()
        if manifest_df.empty:
            raise ValueError(
                f"No persisted KLD runs found for systems={sorted(allowed)!r}."
            )

    figure_paths: list[Path] = []
    coverage_results: list[dict[str, Any]] = []

    for row in manifest_df.itertuples(index=False):
        matrix_csv = Path(row.matrix_csv)
        if not matrix_csv.exists():
            raise FileNotFoundError(f"Missing persisted KLD matrix: {matrix_csv}")

        matrix_df = pd.read_csv(matrix_csv, index_col=0)
        if matrix_df.empty:
            raise ValueError(f"Persisted KLD matrix is empty: {matrix_csv}")

        figure_path = None
        if save:
            if figure_root is not None:
                figure_path = (
                    Path(figure_root)
                    / (
                        f"pairwise_kld_heatmap_{row.system}_{row.target_col}_"
                        f"{row.model}_{row.cp_method}.png"
                    )
                )
            else:
                figure_path = Path(row.output_dir) / "pairwise_kld_heatmap.png"

        title = (
            "KLD Heatmap (Inter)\n"
            f"{row.system} | {row.target_col} | {row.model} | {row.cp_method}"
        )
        saved_path = plot_kld_heatmap(
            matrix_df,
            title=title,
            threshold=threshold,
            save_path=figure_path,
            show=show,
        )
        if saved_path is not None:
            figure_paths.append(saved_path)

        if compute_coverage_sets:
            unit_label = (
                f"{row.system} | {row.target_col} | {row.model} | {row.cp_method}"
            )
            coverage_result = build_coverage_sets_from_kld_matrix(
                matrix_df,
                threshold=threshold,
                max_set_size=coverage_max_set_size,
                use_ladder_constraint=coverage_use_ladder_constraint,
                saturation_fraction=coverage_saturation_fraction,
                coverage_unit=unit_label,
            )
            coverage_result["system"] = str(row.system)
            coverage_result["target_col"] = str(row.target_col)
            coverage_result["model"] = str(row.model)
            coverage_result["cp_method"] = str(row.cp_method)
            coverage_result["matrix_csv"] = str(matrix_csv)
            coverage_result["figure_path"] = (
                str(saved_path) if saved_path is not None else None
            )
            coverage_results.append(coverage_result)
            print(format_coverage_set_summary(coverage_result, label=unit_label))
            print()

    if compute_coverage_sets:
        return figure_paths, coverage_results
    return figure_paths


def _resolve_split_localized_cp(cp_methods: pd.Series) -> str:
    """Pick the dominant ``split_localized*`` label from a manifest subset."""

    split_methods = sorted(
        {
            str(method)
            for method in cp_methods.dropna().astype(str)
            if str(method) == "split_localized"
            or str(method).startswith("split_localized_")
        }
    )
    if not split_methods:
        raise ValueError("No split_localized* cp_method found in KLD manifest subset")
    if len(split_methods) == 1:
        return split_methods[0]

    chosen = max(
        split_methods,
        key=lambda method: int((cp_methods.astype(str) == method).sum()),
    )
    print(
        f"Mehrere split_localized-Varianten gefunden: {split_methods}. "
        f"Verwende: {chosen}"
    )
    return chosen


def load_kld_matrix_csv(matrix_csv: Path) -> pd.DataFrame:
    """Load one persisted KLD matrix with string index/columns."""

    if not matrix_csv.exists():
        raise FileNotFoundError(f"Missing persisted KLD matrix: {matrix_csv}")
    matrix_df = pd.read_csv(matrix_csv, index_col=0)
    if matrix_df.empty:
        raise ValueError(f"Persisted KLD matrix is empty: {matrix_csv}")
    matrix_df.index = matrix_df.index.astype(str)
    matrix_df.columns = matrix_df.columns.astype(str)
    return matrix_df


# Backwards-compatible alias used by older call sites in this module.
_load_kld_matrix_csv = load_kld_matrix_csv


def plot_persisted_kld_heatmap_grids(
    output_root: Path,
    *,
    threshold: float = DEFAULT_KLD_THRESHOLD,
    show: bool = True,
    save: bool = True,
    figure_root: Path | None = None,
    systems: list[str] | tuple[str, ...] | None = None,
    compute_coverage_sets: bool = False,
    coverage_max_set_size: int | None = None,
    coverage_use_ladder_constraint: bool = False,
    coverage_saturation_fraction: float = DEFAULT_SATURATION_FRACTION,
    dpi: int = 200,
) -> list[Path] | tuple[list[Path], list[dict[str, Any]]]:
    """Render 2x2 Model×CP KLD grids for all workloads from persisted matrices.

    Layout per ``system × target_col`` figure (same labeling as RQ1.1 violin
    grids, without a metric y-label):
    - rows: Lasso-Regression (top), Random Forest (bottom), vertical left labels
    - cols: CV+ (left), Split-Localized-CP (right), column headers on top
    - no figure suptitle; no workload tick labels; no cell annotations

    One shared colorbar is attached per figure.

    If ``figure_root`` is set, PNGs are written there as
    ``pairwise_kld_heatmap_grid_{system}_{target_col}.png``. Otherwise they are
    written under ``output_root``.

    When ``compute_coverage_sets`` is True, Dorn-style S•/S◦ sets are computed
    per panel matrix and returned alongside the figure paths.
    """

    manifest_df = load_kld_manifest(output_root)
    if systems is not None:
        allowed = {str(system) for system in systems}
        manifest_df = manifest_df.loc[
            manifest_df["system"].astype(str).isin(allowed)
        ].copy()
        if manifest_df.empty:
            raise ValueError(
                f"No persisted KLD runs found for systems={sorted(allowed)!r}."
            )

    out_dir = Path(figure_root) if figure_root is not None else Path(output_root)
    if save:
        out_dir.mkdir(parents=True, exist_ok=True)

    cmap = _dorn_style_kld_cmap()
    vmax = threshold * (1 + 10**-10)
    norm = TwoSlopeNorm(vmin=0.0, vcenter=threshold, vmax=vmax)

    figure_paths: list[Path] = []
    coverage_results: list[dict[str, Any]] = []

    system_values = sorted(manifest_df["system"].dropna().astype(str).unique())
    for system in system_values:
        system_manifest_df = manifest_df[
            manifest_df["system"].astype(str) == system
        ].copy()
        target_cols = sorted(
            system_manifest_df["target_col"].dropna().astype(str).unique()
        )

        for target_col in target_cols:
            target_manifest_df = system_manifest_df[
                system_manifest_df["target_col"].astype(str) == target_col
            ].copy()
            split_localized_method = _resolve_split_localized_cp(
                target_manifest_df["cp_method"]
            )
            cp_cols = [
                ("cv_plus", "CV+"),
                (split_localized_method, "Split-Localized"),
            ]

            panel_matrices: dict[tuple[str, str], pd.DataFrame | None] = {}
            common_workloads: list[str] | None = None

            for model_key, _model_label in _KLD_GRID_MODEL_ROWS:
                for cp_key, _cp_label in cp_cols:
                    match_df = target_manifest_df[
                        (target_manifest_df["model"].astype(str) == model_key)
                        & (target_manifest_df["cp_method"].astype(str) == cp_key)
                    ]
                    if match_df.empty:
                        panel_matrices[(model_key, cp_key)] = None
                        continue

                    matrix_df = _load_kld_matrix_csv(Path(match_df.iloc[0].matrix_csv))
                    if matrix_df.shape[0] < 2:
                        panel_matrices[(model_key, cp_key)] = None
                        continue

                    panel_matrices[(model_key, cp_key)] = matrix_df
                    available = list(matrix_df.index)
                    if common_workloads is None:
                        common_workloads = available
                    else:
                        # Keep intersection so all panels share the same order.
                        common_workloads = [
                            w for w in common_workloads if w in available
                        ]

            print(f"{system} | {target_col}")
            print(f"  Split-Localized-Variante: {split_localized_method}")
            if common_workloads is None or len(common_workloads) < 2:
                print(
                    "  Uebersprungen: weniger als 2 gemeinsame Workloads "
                    "ueber alle Panel-Kombinationen."
                )
                print()
                continue

            for key, matrix_df in list(panel_matrices.items()):
                if matrix_df is None:
                    continue
                panel_matrices[key] = matrix_df.loc[
                    common_workloads, common_workloads
                ].copy()

            n_wl = len(common_workloads)
            # Dense matrices without labels: keep panels compact.
            fig_width = max(10.0, min(0.35 * n_wl * 2, 22.0))
            fig_height = max(8.0, min(0.3 * n_wl * 2, 20.0))
            fig, axes = plt.subplots(
                nrows=2,
                ncols=2,
                figsize=(fig_width, fig_height),
                constrained_layout=True,
            )

            heatmap_mappable = None
            panel_coverage_results: list[dict[str, Any]] = []
            for row_idx, (model_key, model_label) in enumerate(_KLD_GRID_MODEL_ROWS):
                for col_idx, (cp_key, cp_label) in enumerate(cp_cols):
                    ax = axes[row_idx, col_idx]
                    matrix_df = panel_matrices.get((model_key, cp_key))

                    if matrix_df is None or matrix_df.empty:
                        ax.text(
                            0.5,
                            0.5,
                            "Keine Daten",
                            ha="center",
                            va="center",
                            transform=ax.transAxes,
                        )
                        ax.set_xticks([])
                        ax.set_yticks([])
                        continue

                    hm = sns.heatmap(
                        matrix_df,
                        cmap=cmap,
                        norm=norm,
                        annot=False,
                        xticklabels=False,
                        yticklabels=False,
                        linewidths=0.0,
                        cbar=False,
                        square=True,
                        ax=ax,
                    )
                    heatmap_mappable = hm.collections[0]
                    ax.set_box_aspect(1)
                    ax.set_xlabel("")
                    ax.set_ylabel("")
                    ax.tick_params(axis="both", which="both", length=0)

                    if compute_coverage_sets:
                        coverage_result = build_coverage_sets_from_kld_matrix(
                            matrix_df,
                            threshold=threshold,
                            max_set_size=coverage_max_set_size,
                            use_ladder_constraint=coverage_use_ladder_constraint,
                            saturation_fraction=coverage_saturation_fraction,
                            coverage_unit=(
                                f"{system} | {target_col} | {model_key} | {cp_key}"
                            ),
                        )
                        coverage_result["system"] = system
                        coverage_result["target_col"] = target_col
                        coverage_result["model"] = model_key
                        coverage_result["cp_method"] = cp_key
                        panel_coverage_results.append(coverage_result)
                        print(
                            format_coverage_set_summary(
                                coverage_result,
                                label=f"  {model_label} | {cp_label}",
                            )
                        )

            label_fontsize = kld_label_fontsize(fig_width)
            label_model_cp_violin_grid_2x2(
                axes,
                fig=fig,
                metric_label=None,
                fontsize=label_fontsize,
            )

            if heatmap_mappable is not None:
                add_kld_colorbar(
                    fig,
                    heatmap_mappable,
                    axes,
                    fontsize=label_fontsize,
                )

            saved_path: Path | None = None
            if save:
                saved_path = (
                    out_dir / f"pairwise_kld_heatmap_grid_{system}_{target_col}.png"
                )
                fig.savefig(saved_path, dpi=dpi, bbox_inches="tight")
                figure_paths.append(saved_path)
                print(f"  Plot gespeichert unter: {saved_path}")

            for coverage_result in panel_coverage_results:
                coverage_result["figure_path"] = (
                    str(saved_path) if saved_path is not None else None
                )
            coverage_results.extend(panel_coverage_results)

            print(f"  Gemeinsame Workloads: {n_wl}")
            print()
            if show:
                plt.show()
            plt.close(fig)

    if compute_coverage_sets:
        return figure_paths, coverage_results
    return figure_paths


def ensure_persisted_kld_artifacts_available(output_root: Path) -> Path:
    """Return ``output_root`` if a KLD manifest exists; else raise with a hint.

    RQ2.1 reuses matrices persisted by RQ1.1. If the manifest is missing, the
    caller should run the KLD computation cells in ``RQ1_1_uq_differences.ipynb``
    first.
    """

    output_root = Path(output_root)
    manifest_csv = output_root / "kld_manifest.csv"
    if not manifest_csv.exists():
        raise FileNotFoundError(
            f"Keine persistierten KLD-Artefakte unter {output_root} "
            f"(fehlt: {manifest_csv}). "
            "Bitte zuerst die KLD-Berechnung in RQ1_1_uq_differences.ipynb "
            "ausfuehren und die Matrizen persistieren."
        )
    return output_root


def _normalize_ladder_membership(
    workload_to_ladder: dict[str, str | Sequence[str]],
) -> dict[str, tuple[str, ...]]:
    """Normalize single- or multi-ladder membership to sorted ladder tuples."""

    normalized: dict[str, tuple[str, ...]] = {}
    for workload_id, raw_value in workload_to_ladder.items():
        if isinstance(raw_value, str):
            ladders = (str(raw_value),)
        else:
            ladders = tuple(sorted({str(value) for value in raw_value}))
        if not ladders:
            raise ValueError(
                f"Empty analysis_workload_ladder membership for workload '{workload_id}'."
            )
        normalized[str(workload_id)] = ladders
    return normalized


def _primary_ladder(ladders: Sequence[str]) -> str:
    """Display/order ladder: lexicographic first membership entry."""

    return sorted({str(value) for value in ladders})[0]


def order_workloads_by_ladder(
    workloads: Sequence[str],
    workload_to_ladder: dict[str, str | Sequence[str]],
) -> tuple[list[str], list[tuple[int, int]], list[str]]:
    """Sort workloads by primary ladder then id; return order, spans, span labels.

    ``workload_to_ladder`` may map each workload to one ladder string or to a
    sequence of ladders (xz shared base corpora). Ordering/spans use the
    lexicographic primary ladder. Spans are half-open ``[start, end)`` ranges
    suitable for ``plot_kld_heatmap(..., group_spans=...)``.
    """

    membership = _normalize_ladder_membership(workload_to_ladder)
    workload_list = [str(w) for w in workloads]
    missing = sorted({w for w in workload_list if w not in membership})
    if missing:
        raise ValueError(
            "Missing analysis_workload_ladder mapping for workloads: "
            f"{missing[:20]}"
            + (" ..." if len(missing) > 20 else "")
        )

    # Stable sort: primary ladder label, then workload_id.
    ordered = sorted(
        workload_list,
        key=lambda workload_id: (
            _primary_ladder(membership[workload_id]),
            workload_id,
        ),
    )
    if not ordered:
        return [], [], []

    spans: list[tuple[int, int]] = []
    span_labels: list[str] = []
    start = 0
    current_ladder = _primary_ladder(membership[ordered[0]])
    for idx in range(1, len(ordered)):
        ladder = _primary_ladder(membership[ordered[idx]])
        if ladder != current_ladder:
            spans.append((start, idx))
            span_labels.append(current_ladder)
            start = idx
            current_ladder = ladder
    spans.append((start, len(ordered)))
    span_labels.append(current_ladder)
    return ordered, spans, span_labels


def extract_kld_ladder_submatrix(
    matrix_df: pd.DataFrame,
    *,
    ladder: str,
    workload_to_ladder: dict[str, str | Sequence[str]],
) -> pd.DataFrame:
    """Return the square KLD submatrix of workloads belonging to ``ladder``.

    Workloads with multi-ladder membership (e.g. xz ``sil``) are included in
    every ladder they belong to.
    """

    membership = _normalize_ladder_membership(workload_to_ladder)
    ladder_key = str(ladder)
    members = [
        str(workload_id)
        for workload_id in matrix_df.index.astype(str).tolist()
        if ladder_key in membership.get(str(workload_id), ())
    ]
    if len(members) < 2:
        raise ValueError(
            f"Ladder '{ladder_key}' has fewer than 2 workloads in the KLD matrix "
            f"(found {len(members)})."
        )
    return matrix_df.loc[members, members].copy()


def _kld_ladder_summary_sort_key(ladder_value: object) -> tuple[int, str]:
    """Sort key: system-wide ``all_workloads`` first, then ladders alphabetically."""

    ladder = str(ladder_value)
    if ladder == KLD_SUMMARY_LADDER_ALL_WORKLOADS:
        return (0, ladder)
    return (1, ladder)


def _slice_kld_ladder_summary_for_plot(
    summary_df: pd.DataFrame,
    *,
    system: str,
    target_col: str,
    model: str,
    cp_method: str,
) -> pd.DataFrame:
    """Return ladder-summary rows for one system×target×model×cp plot."""

    required = {
        "system",
        "target_col",
        "model",
        "cp_method",
        "analysis_workload_ladder",
    }
    missing = sorted(required.difference(summary_df.columns))
    if missing:
        raise ValueError(
            "kld_ladder_summary_df missing columns: "
            f"{missing}. Bitte zuerst die KLD-Tabelle berechnen."
        )

    subset_df = summary_df.loc[
        (summary_df["system"].astype(str) == str(system))
        & (summary_df["target_col"].astype(str) == str(target_col))
        & (summary_df["model"].astype(str) == str(model))
        & (summary_df["cp_method"].astype(str) == str(cp_method))
    ].copy()
    if subset_df.empty:
        return subset_df

    # all_workloads first; within each ladder: Scope=all before Scope=adj.
    subset_df = subset_df.assign(
        _ladder_order=subset_df["analysis_workload_ladder"].map(
            lambda value: _kld_ladder_summary_sort_key(value)[0]
        ),
        _ladder_name=subset_df["analysis_workload_ladder"].astype(str),
    )
    sort_cols = ["_ladder_order", "_ladder_name"]
    drop_cols = ["_ladder_order", "_ladder_name"]
    if "Scope" in subset_df.columns:
        scope_order = {KLD_PAIR_SCOPE_ALL: 0, KLD_PAIR_SCOPE_ADJ: 1}
        subset_df = subset_df.assign(
            _scope_order=subset_df["Scope"].map(scope_order).fillna(99)
        )
        sort_cols = ["_ladder_order", "_ladder_name", "_scope_order"]
        drop_cols = ["_ladder_order", "_ladder_name", "_scope_order"]
    return (
        subset_df.sort_values(sort_cols)
        .drop(columns=drop_cols)
        .reset_index(drop=True)
    )


def plot_persisted_kld_heatmap_grids_by_ladder(
    output_root: Path,
    *,
    workload_to_ladder_by_system: dict[str, dict[str, str | Sequence[str]]],
    threshold: float = DEFAULT_KLD_THRESHOLD,
    show: bool = True,
    save: bool = True,
    figure_root: Path | None = None,
    systems: list[str] | tuple[str, ...] | None = None,
    dpi: int = 200,
    group_linewidth: float = 8.0,
    summary_df: pd.DataFrame | None = None,
) -> list[Path]:
    """One all-workload KLD heatmap per system×target×model×cp (ladder-ordered).

    Reuses persisted RQ1.1 matrices. Workloads are ordered by
    ``analysis_workload_ladder`` with black rectangles around ladder blocks.
    Multi-ladder workloads (xz ``sil``) use their primary ladder for placement.

    If ``summary_df`` is provided, matching ladder rows for the current
    ``system × target_col × model × cp_method`` are displayed before each plot.

    Note: the historical name ``..._grids_by_ladder`` is kept for RQ2.1 callers;
    figures are emitted individually (not as 2×2 grids).
    """

    ensure_persisted_kld_artifacts_available(output_root)
    manifest_df = load_kld_manifest(output_root)
    if systems is not None:
        allowed = {str(system) for system in systems}
        manifest_df = manifest_df.loc[
            manifest_df["system"].astype(str).isin(allowed)
        ].copy()
        if manifest_df.empty:
            raise ValueError(
                f"No persisted KLD runs found for systems={sorted(allowed)!r}."
            )

    out_dir = Path(figure_root) if figure_root is not None else Path(output_root)
    if save:
        out_dir.mkdir(parents=True, exist_ok=True)

    figure_paths: list[Path] = []
    sort_cols = ["system", "target_col", "model", "cp_method"]
    manifest_df = manifest_df.sort_values(sort_cols).reset_index(drop=True)

    for row in manifest_df.itertuples(index=False):
        system = str(row.system)
        target_col = str(row.target_col)
        model_key = str(row.model)
        cp_key = str(row.cp_method)

        if system not in workload_to_ladder_by_system:
            raise ValueError(
                f"No workload→ladder map provided for system '{system}'."
            )
        workload_to_ladder = dict(workload_to_ladder_by_system[system])

        matrix_df = load_kld_matrix_csv(Path(row.matrix_csv))
        if matrix_df.shape[0] < 2:
            print(
                f"Uebersprungen: {system} | {target_col} | {model_key} | {cp_key} "
                "(weniger als 2 Workloads)."
            )
            continue

        matrix_df.index = matrix_df.index.astype(str)
        matrix_df.columns = matrix_df.columns.astype(str)
        ordered_workloads, group_spans, span_labels = order_workloads_by_ladder(
            matrix_df.index.tolist(),
            workload_to_ladder,
        )
        ordered_matrix_df = matrix_df.loc[ordered_workloads, ordered_workloads].copy()

        model_label = _model_group_label(model_key)
        cp_label = _cp_method_group_label(cp_key)
        print(f"{system} | {target_col} | {model_label} | {cp_label}")
        print(
            "  Ladder-Bloecke: "
            + ", ".join(
                f"{label}[{start}:{end})"
                for (start, end), label in zip(group_spans, span_labels)
            )
        )

        if summary_df is not None:
            plot_summary_df = _slice_kld_ladder_summary_for_plot(
                summary_df,
                system=system,
                target_col=target_col,
                model=model_key,
                cp_method=cp_key,
            )
            display(plot_summary_df)

        save_path: Path | None = None
        if save:
            save_path = (
                out_dir
                / (
                    "pairwise_kld_heatmap_ladder_"
                    f"{slugify_path_part(system)}_{slugify_path_part(target_col)}_"
                    f"{slugify_path_part(model_key)}_{slugify_path_part(cp_key)}.png"
                )
            )

        # Dense all-workload look: no cell annotations / tick labels.
        plotted_path = plot_kld_heatmap(
            ordered_matrix_df,
            title=(
                "KLD Heatmap (Inter / alle Workloads, Ladder-Order) | "
                f"{system} | {target_col} | {model_label} | {cp_label}"
            ),
            threshold=threshold,
            save_path=save_path,
            show=show,
            dpi=dpi,
            group_spans=group_spans,
            annot=False,
            show_xticklabels=False,
            show_yticklabels=False,
            group_linewidth=float(group_linewidth),
        )
        if plotted_path is not None:
            figure_paths.append(Path(plotted_path))
            print(f"  Plot gespeichert unter: {plotted_path}")
        print(f"  Workloads: {len(ordered_workloads)}")
        print()

    return figure_paths


def _append_kld_summary_record(
    records: list[dict[str, Any]],
    *,
    system: str,
    target_col: str,
    model: str,
    cp_method: str,
    analysis_workload_ladder: str,
    scope: str,
    summary: dict[str, Any],
) -> None:
    """Append one rounded KLD summary row to ``records``."""

    records.append(
        {
            "system": system,
            "target_col": target_col,
            "model": model,
            "cp_method": cp_method,
            "analysis_workload_ladder": analysis_workload_ladder,
            "Scope": scope,
            "n_workloads": summary["n_workloads"],
            "pct_kld_le_0_5": _round_pct(summary["pct_kld_le_0_5"]),
            "pct_kld_gt_0_5_le_1_0": _round_pct(summary["pct_kld_gt_0_5_le_1_0"]),
            "pct_kld_gt_1_0": _round_pct(summary["pct_kld_gt_1_0"]),
            "pct_asymmetric_pairs": _round_pct(summary["pct_asymmetric_pairs"]),
            "pct_symmetric_pairs": _round_pct(summary["pct_symmetric_pairs"]),
            "n_directed_off_diag": summary["n_directed_off_diag"],
            "n_unordered_pairs": summary["n_unordered_pairs"],
        }
    )


def summarize_persisted_kld_matrices_by_ladder(
    output_root: Path,
    *,
    workload_to_ladder_by_system: dict[str, dict[str, str | Sequence[str]]],
    symmetry_tolerance: float = 0.2,
    systems: list[str] | tuple[str, ...] | None = None,
    save_path: Path | None = None,
) -> pd.DataFrame:
    """Systematic KLD summary on full matrices and ladder submatrices.

    Per ``system × target_col × model × cp_method``:

    - one system-wide row with ``analysis_workload_ladder=all_workloads`` and
      ``Scope=all`` (full persisted matrix; same values as RQ1.1
      ``summarize_persisted_kld_matrices``)
    - two rows per ``analysis_workload_ladder``: ``Scope=all`` (ladder
      submatrix) and ``Scope=adj`` (directed neighbor pairs in sorted
      ``workload_id`` order, both directions)

    Ladders with fewer than two workloads in a matrix are skipped with a warning.
    Multi-ladder workloads are included in every member-ladder submatrix.
    """

    ensure_persisted_kld_artifacts_available(output_root)
    manifest_df = load_kld_manifest(output_root)
    if systems is not None:
        allowed = {str(system) for system in systems}
        manifest_df = manifest_df.loc[
            manifest_df["system"].astype(str).isin(allowed)
        ].copy()
        if manifest_df.empty:
            raise ValueError(
                f"No persisted KLD runs found for systems={sorted(allowed)!r}."
            )

    sort_cols = ["system", "target_col", "model", "cp_method"]
    manifest_df = manifest_df.sort_values(sort_cols).reset_index(drop=True)

    records: list[dict[str, Any]] = []
    for row in manifest_df.itertuples(index=False):
        system = str(row.system)
        if system not in workload_to_ladder_by_system:
            raise ValueError(
                f"No workload→ladder map provided for system '{system}'."
            )
        workload_to_ladder = dict(workload_to_ladder_by_system[system])
        membership = _normalize_ladder_membership(workload_to_ladder)
        matrix_df = load_kld_matrix_csv(Path(row.matrix_csv))
        matrix_df.index = matrix_df.index.astype(str)
        matrix_df.columns = matrix_df.columns.astype(str)

        # System-wide full matrix (RQ1.1 systematic overview equivalent).
        full_summary = summarize_kld_matrix(
            matrix_df,
            symmetry_tolerance=symmetry_tolerance,
            pair_scope=KLD_PAIR_SCOPE_ALL,
        )
        _append_kld_summary_record(
            records,
            system=system,
            target_col=str(row.target_col),
            model=str(row.model),
            cp_method=str(row.cp_method),
            analysis_workload_ladder=KLD_SUMMARY_LADDER_ALL_WORKLOADS,
            scope=KLD_PAIR_SCOPE_ALL,
            summary=full_summary,
        )

        ladders_in_matrix = sorted(
            {
                ladder
                for workload_id in matrix_df.index.tolist()
                for ladder in membership.get(workload_id, ())
            }
        )
        for ladder in ladders_in_matrix:
            try:
                submatrix_df = extract_kld_ladder_submatrix(
                    matrix_df,
                    ladder=ladder,
                    workload_to_ladder=workload_to_ladder,
                )
            except ValueError as exc:
                print(
                    f"Uebersprungen: {system} | {row.target_col} | {row.model} | "
                    f"{row.cp_method} | {ladder}: {exc}"
                )
                continue

            for scope in (KLD_PAIR_SCOPE_ALL, KLD_PAIR_SCOPE_ADJ):
                summary = summarize_kld_matrix(
                    submatrix_df,
                    symmetry_tolerance=symmetry_tolerance,
                    pair_scope=scope,
                )
                _append_kld_summary_record(
                    records,
                    system=system,
                    target_col=str(row.target_col),
                    model=str(row.model),
                    cp_method=str(row.cp_method),
                    analysis_workload_ladder=ladder,
                    scope=scope,
                    summary=summary,
                )

    summary_df = pd.DataFrame.from_records(records)
    if not summary_df.empty:
        scope_order = {KLD_PAIR_SCOPE_ALL: 0, KLD_PAIR_SCOPE_ADJ: 1}
        summary_df = summary_df.assign(
            _ladder_order=summary_df["analysis_workload_ladder"].map(
                lambda value: _kld_ladder_summary_sort_key(value)[0]
            ),
            _ladder_name=summary_df["analysis_workload_ladder"].astype(str),
            _scope_order=summary_df["Scope"].map(scope_order).fillna(99),
        )
        summary_df = (
            summary_df.sort_values(
                [
                    "system",
                    "target_col",
                    "model",
                    "cp_method",
                    "_ladder_order",
                    "_ladder_name",
                    "_scope_order",
                ]
            )
            .drop(columns=["_ladder_order", "_ladder_name", "_scope_order"])
            .reset_index(drop=True)
        )

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        summary_df.to_csv(save_path, index=False)
    return summary_df
