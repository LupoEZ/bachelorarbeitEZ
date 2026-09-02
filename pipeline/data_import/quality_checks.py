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
