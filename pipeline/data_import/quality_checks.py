"""Shared import-time quality checks for processed measurement datasets.

These checks are intentionally non-destructive: they log findings to importer
metadata (and optional sidecar text reports) without changing which rows are
written to processed CSV artefacts.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

from utils.schema import COL_CONFIG_ID, COL_WORKLOAD_ID


def check_duplicate_feature_configs(
    *,
    df: pd.DataFrame,
    feature_cols: list[str],
    config_id_col: str = COL_CONFIG_ID,
) -> dict[str, Any]:
    """Detect different config_ids that map to the same feature tuple.

    Because measurements are generated as workload_id x config_id cross-products,
    each config_id only needs to be inspected once. The first row per config_id
    with complete feature values is used as the representative tuple.
  """

    missing_columns = [col for col in [config_id_col, *feature_cols] if col not in df.columns]
    if missing_columns:
        raise ValueError(
            "Duplicate feature-config check requires all config/feature columns. "
            f"Missing: {missing_columns}"
        )

    complete_rows = df.dropna(subset=feature_cols)
    representative_rows = complete_rows.drop_duplicates(subset=[config_id_col], keep="first")

    groups: dict[tuple[Any, ...], list[int]] = defaultdict(list)
    for row in representative_rows.itertuples(index=False):
        config_id = int(getattr(row, config_id_col))
        feature_tuple = tuple(getattr(row, col) for col in feature_cols)
        groups[feature_tuple].append(config_id)

    duplicate_groups = [sorted(config_ids) for config_ids in groups.values() if len(config_ids) > 1]
    duplicate_groups.sort()

    return {
        "rule": "config_feature_tuple_must_be_unique_per_config_id",
        "n_duplicate_groups": len(duplicate_groups),
        "n_config_ids_in_duplicate_groups": sum(len(group) for group in duplicate_groups),
        "duplicates": duplicate_groups,
    }


def check_positive_metrics(
    *,
    df: pd.DataFrame,
    metric_cols: list[str],
    report_path: Path,
    workload_id_col: str = COL_WORKLOAD_ID,
    config_id_col: str = COL_CONFIG_ID,
) -> dict[str, Any]:
    """Log workload/config pairs whose metric values are not strictly positive.

    Violations are written to `report_path` as one line per offending metric:
    `<workload_id>__<config_id>:<metric_name>`
    """

    missing_columns = [col for col in [workload_id_col, config_id_col, *metric_cols] if col not in df.columns]
    if missing_columns:
        raise ValueError(
            "Positive-metric check requires workload/config/metric columns. "
            f"Missing: {missing_columns}"
        )

    violations: set[tuple[str, int, str]] = set()
    violations_per_metric: dict[str, int] = {metric: 0 for metric in metric_cols}

    for row in df.itertuples(index=False):
        workload_id = str(getattr(row, workload_id_col))
        config_id = int(getattr(row, config_id_col))
        for metric in metric_cols:
            value = getattr(row, metric)
            if pd.isna(value) or float(value) <= 0.0:
                key = (workload_id, config_id, metric)
                if key not in violations:
                    violations.add(key)
                    violations_per_metric[metric] += 1

    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{workload_id}__{config_id}:{metric}" for workload_id, config_id, metric in sorted(violations)]
    report_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    return {
        "rule": "must_be_strictly_positive",
        "metric_columns_checked": metric_cols,
        "n_violations": len(lines),
        "violations_per_metric": violations_per_metric,
        "violations_report_path": str(report_path),
    }


def check_modified_zscore_outliers(
    *,
    df: pd.DataFrame,
    metric_cols: list[str],
    report_path: Path,
    modified_z_threshold: float = 7.0,
    consistency_constant: float = 0.6745,
    tail_quantile: float = 0.01,
    median_ratio_low: float = 0.1,
    median_ratio_high: float = 4.0,
    workload_id_col: str = COL_WORKLOAD_ID,
    config_id_col: str = COL_CONFIG_ID,
) -> dict[str, Any]:
    """Count combined outliers per workload and metric (logging-only).

    A measurement counts toward ``n_outliers`` only if it satisfies all three
    criteria within its workload/metric vector:

    1. Iglewicz-Hoaglin modified z-score with ``|M_i| > modified_z_threshold``
    2. Rank in the lowest or highest ``tail_quantile`` fraction
    3. Median ratio ``x/median < median_ratio_low`` or ``x/median > median_ratio_high``

    Each criterion is also counted separately. Combined outlier pairs are written
    to ``report_path`` as ``<workload_id>__<config_id>:<metric>``. Workload/metric
    pairs with ``MAD == 0`` or ``median == 0`` are skipped entirely and listed
    under ``workloads_with_zero_mad`` / ``workloads_with_zero_median``.
    """

    missing_columns = [
        col for col in [workload_id_col, config_id_col, *metric_cols] if col not in df.columns
    ]
    if missing_columns:
        raise ValueError(
            "Combined outlier check requires workload/config/metric columns. "
            f"Missing: {missing_columns}"
        )
    if modified_z_threshold <= 0.0:
        raise ValueError(f"modified_z_threshold must be > 0, got {modified_z_threshold}")
    if not 0.0 < tail_quantile < 0.5:
        raise ValueError(f"tail_quantile must be in (0, 0.5), got {tail_quantile}")
    if median_ratio_low <= 0.0 or median_ratio_high <= 1.0:
        raise ValueError(
            "median_ratio_low must be > 0 and median_ratio_high must be > 1, "
            f"got low={median_ratio_low}, high={median_ratio_high}"
        )

    n_outliers_per_metric: dict[str, int] = {metric: 0 for metric in metric_cols}
    n_outliers_modified_z_score = 0
    n_outliers_pct_quantile = 0
    n_outliers_median_ratio = 0
    workloads_with_outliers: set[str] = set()
    workloads_with_zero_mad: list[str] = []
    workloads_with_zero_median: list[str] = []
    outlier_pairs: set[tuple[str, int, str]] = set()

    for workload_id, group in df.groupby(workload_id_col, dropna=False):
        workload_key = str(workload_id)
        for metric in metric_cols:
            values = pd.to_numeric(group[metric], errors="coerce").dropna()
            if values.empty:
                continue

            median = float(values.median())
            if median == 0.0:
                workloads_with_zero_median.append(f"{workload_key}:{metric}")
                continue

            mad = float((values - median).abs().median())
            if mad == 0.0:
                workloads_with_zero_mad.append(f"{workload_key}:{metric}")
                continue

            # Iglewicz-Hoaglin modified z-score.
            modified_z = consistency_constant * (values - median) / mad
            z_mask = modified_z.abs() > modified_z_threshold

            # Extreme tails by rank fraction within the workload/metric vector.
            n = int(len(values))
            if n == 1:
                quantile_mask = pd.Series(False, index=values.index)
            else:
                rank_frac = (values.rank(method="first") - 1.0) / (n - 1.0)
                quantile_mask = (rank_frac <= tail_quantile) | (rank_frac >= 1.0 - tail_quantile)

            ratio = values / median
            ratio_mask = (ratio < median_ratio_low) | (ratio > median_ratio_high)

            combined_mask = z_mask & quantile_mask & ratio_mask

            n_z = int(z_mask.sum())
            n_q = int(quantile_mask.sum())
            n_r = int(ratio_mask.sum())
            n_combined = int(combined_mask.sum())

            n_outliers_modified_z_score += n_z
            n_outliers_pct_quantile += n_q
            n_outliers_median_ratio += n_r
            if n_combined > 0:
                n_outliers_per_metric[metric] += n_combined
                workloads_with_outliers.add(workload_key)
                for idx in values.index[combined_mask.to_numpy()]:
                    config_id = int(group.at[idx, config_id_col])
                    outlier_pairs.add((workload_key, config_id, metric))

    workloads_with_zero_mad.sort()
    workloads_with_zero_median.sort()

    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"{workload_id}__{config_id}:{metric}"
        for workload_id, config_id, metric in sorted(outlier_pairs)
    ]
    report_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    return {
        "rule": "combined_outlier_per_workload_metric",
        "metric_columns_checked": list(metric_cols),
        "config": {
            "modified_z_threshold": float(modified_z_threshold),
            "consistency_constant": float(consistency_constant),
            "tail_quantile": float(tail_quantile),
            "median_ratio_low": float(median_ratio_low),
            "median_ratio_high": float(median_ratio_high),
        },
        "n_outliers": int(sum(n_outliers_per_metric.values())),
        "n_outliers_modified_z_score": int(n_outliers_modified_z_score),
        "n_outliers_pct_quantile": int(n_outliers_pct_quantile),
        "n_outliers_median_ratio": int(n_outliers_median_ratio),
        "n_outliers_per_metric": n_outliers_per_metric,
        "n_workloads_with_outliers": len(workloads_with_outliers),
        "workloads_with_zero_mad": workloads_with_zero_mad,
        "workloads_with_zero_median": workloads_with_zero_median,
        "outliers_report_path": str(report_path),
    }
