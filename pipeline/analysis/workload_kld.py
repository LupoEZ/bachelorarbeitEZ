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
"""

from __future__ import annotations

import json
import platform
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from scipy.spatial import cKDTree

DEFAULT_METRIC_COL = "Inter"
DEFAULT_KLD_THRESHOLD = 0.5
_XZ_BASE_CORPORA = frozenset({"can", "sil"})
_RUN_META_KEYS = ("system", "target_col", "model", "cp_method")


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


def _dorn_style_kld_cmap() -> LinearSegmentedColormap:
    """Diverging red/blue colormap with white center, matching Dorn et al."""

    reds_blues = sns.diverging_palette(240, 10, n=5, as_cmap=False)
    colors = [reds_blues[0], reds_blues[1], "white", reds_blues[3], reds_blues[4]]
    return LinearSegmentedColormap.from_list("CustomRedBlue", colors)


def plot_kld_heatmap(
    matrix_df: pd.DataFrame,
    *,
    title: str,
    threshold: float = DEFAULT_KLD_THRESHOLD,
    save_path: Path | None = None,
    show: bool = True,
    dpi: int = 200,
) -> Path | None:
    """Plot one workload KLD heatmap from a precomputed matrix.

    Visual encoding follows Dorn et al. (threshold-centered TwoSlopeNorm with
    saturated high values, annotated cells, custom diverging colormap). Row/column
    order of ``matrix_df`` is left unchanged.
    """

    if matrix_df.empty:
        raise ValueError("Cannot plot an empty KLD matrix.")
    if matrix_df.isna().any().any():
        missing = int(matrix_df.isna().sum().sum())
        raise ValueError(f"Cannot plot KLD matrix with {missing} NaN cells.")

    fig_width = max(7.0, 0.5 * matrix_df.shape[1])
    fig_height = max(6.0, 0.45 * matrix_df.shape[0])
    # Saturate all values above the threshold (Dorn et al. paper style).
    vmax = threshold * (1 + 10**-10)
    norm = TwoSlopeNorm(vmin=0.0, vcenter=threshold, vmax=vmax)

    plt.figure(figsize=(fig_width, fig_height))
    ax = sns.heatmap(
        matrix_df,
        cmap=_dorn_style_kld_cmap(),
        norm=norm,
        annot=True,
        fmt=".1f",
        linewidths=0.5,
        linecolor="white",
        cbar_kws={"label": "KLD"},
    )
    ax.set_title(title)
    ax.set_xlabel("workload_b")
    ax.set_ylabel("workload_a")
    plt.xticks(rotation=60, ha="right")
    plt.yticks(rotation=0)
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
) -> list[Path]:
    """Load persisted KLD matrices from the manifest and render all heatmaps."""

    manifest_df = load_kld_manifest(output_root)
    figure_paths: list[Path] = []

    for row in manifest_df.itertuples(index=False):
        matrix_csv = Path(row.matrix_csv)
        if not matrix_csv.exists():
            raise FileNotFoundError(f"Missing persisted KLD matrix: {matrix_csv}")

        matrix_df = pd.read_csv(matrix_csv, index_col=0)
        if matrix_df.empty:
            raise ValueError(f"Persisted KLD matrix is empty: {matrix_csv}")

        figure_path = None
        if save:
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

    return figure_paths
