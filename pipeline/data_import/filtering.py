"""Shared row/workload filtering helpers for processed import datasets.

This module centralizes import-time data cleaning so all importers enforce the
same contract before writing processed CSV artefacts:
- keep only complete measurements (ids + metrics + features)
- keep only workloads with a minimum number of valid measurements
- expose structured filtering metadata for provenance
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from utils.schema import COL_WORKLOAD_ID


@dataclass(frozen=True)
class FilteringResult:
    """Container for a filtered dataframe and machine-readable provenance."""

    df: pd.DataFrame
    metadata: dict[str, Any]


def filter_complete_measurements(
    *,
    df: pd.DataFrame,
    required_columns: list[str],
    min_measurements_per_workload: int = 25,
) -> FilteringResult:
    """Drop incomplete rows and undersized workloads from an importer dataframe.

    Args:
        df: Canonical importer dataframe before final filtering.
        required_columns: Columns that must be non-missing for a row to be kept.
        min_measurements_per_workload: Minimum number of valid rows required per
            workload after row-level filtering.

    Returns:
        Filtering result containing the cleaned dataframe and structured
        filtering provenance for metadata JSON outputs.
    """

    missing_required_columns = [col for col in required_columns if col not in df.columns]
    if missing_required_columns:
        raise ValueError(
            "Filtering requires all required columns to exist in the dataframe. "
            f"Missing: {missing_required_columns}"
        )

    rows_before = int(len(df))
    workload_counts_before = df.groupby(COL_WORKLOAD_ID, dropna=False).size()

    complete_mask = ~df[required_columns].isna().any(axis=1)
    filtered_rows = df.loc[complete_mask].copy()
    incomplete_rows = df.loc[~complete_mask].copy()

    dropped_rows_per_workload = {
        str(workload_id): int(count)
        for workload_id, count in incomplete_rows.groupby(COL_WORKLOAD_ID, dropna=False).size().items()
    }
    workloads_with_dropped_measurements = sorted(dropped_rows_per_workload.keys())

    workload_counts_after_row_filter = filtered_rows.groupby(COL_WORKLOAD_ID, dropna=False).size()
    undersized_workloads = sorted(
        str(workload_id)
        for workload_id, count in workload_counts_after_row_filter.items()
        if int(count) < min_measurements_per_workload
    )

    if undersized_workloads:
        filtered_rows = filtered_rows[~filtered_rows[COL_WORKLOAD_ID].astype(str).isin(undersized_workloads)].copy()

    workload_counts_after_workload_filter = filtered_rows.groupby(COL_WORKLOAD_ID, dropna=False).size()

    return FilteringResult(
        df=filtered_rows,
        metadata={
            "required_non_missing_columns": required_columns,
            "min_measurements_per_workload_required": int(min_measurements_per_workload),
            "rows_before_filtering": rows_before,
            "rows_after_row_filtering": int(complete_mask.sum()),
            "rows_dropped_incomplete_measurements": int((~complete_mask).sum()),
            "rows_after_workload_filtering": int(len(filtered_rows)),
            "rows_dropped_by_workload_threshold": int(complete_mask.sum() - len(filtered_rows)),
            "workloads_before_filtering": int(workload_counts_before.shape[0]),
            "workloads_after_row_filtering": int(workload_counts_after_row_filter.shape[0]),
            "workloads_after_workload_filtering": int(workload_counts_after_workload_filter.shape[0]),
            "workloads_with_dropped_measurements": workloads_with_dropped_measurements,
            "dropped_measurements_per_workload": dropped_rows_per_workload,
            "workloads_dropped_below_min_samples": undersized_workloads,
            "measurements_per_workload_before_filtering": {
                str(workload_id): int(count) for workload_id, count in workload_counts_before.items()
            },
            "measurements_per_workload_after_row_filtering": {
                str(workload_id): int(count) for workload_id, count in workload_counts_after_row_filter.items()
            },
            "measurements_per_workload_after_workload_filtering": {
                str(workload_id): int(count) for workload_id, count in workload_counts_after_workload_filter.items()
            },
        },
    )
