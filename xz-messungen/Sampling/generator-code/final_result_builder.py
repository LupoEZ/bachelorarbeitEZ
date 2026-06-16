"""Build the final hybrid configuration result for steps 7 to 10.

Currently implements:
- Step 7: union of distribution-aware and random canonical tables, deduplication,
  optional deterministic size limit.
- Steps 8+9: sequential config_id assignment (1..n in sorted order) and CSV export.

The same class is the extension point for step 10 (metadata export).
"""

from __future__ import annotations

import csv
import json
import platform
import sys
from datetime import datetime, timezone
from dataclasses import dataclass
from importlib import metadata as importlib_metadata
from pathlib import Path

from models import CanonicalSampleTable, SamplingConfig
from paths import ARTIFACT_ROOT
from preview_utils import PreviewUtils


@dataclass(frozen=True)
class HybridSamplingResult:
    final_table: CanonicalSampleTable
    dedup_columns: list[str]
    random_input_count: int
    distance_input_count: int
    union_count_before_dedup: int
    unique_count_after_dedup: int
    final_count_after_limit: int
    was_limited: bool
    configured_limit: int | None

@dataclass(frozen=True)
class CsvExportResult:
    csv_path: Path
    exported_row_count: int
    # Exact column order written to the CSV: binary options, numeric options, then config_id.
    column_order: list[str]


@dataclass(frozen=True)
class MetadataExportResult:
    meta_path: Path
    keys: list[str]


class FinalResultBuilder:
    @staticmethod
    def build_hybrid_sampling_result(
        config: SamplingConfig,
        distribution_aware_table: CanonicalSampleTable,
        random_table: CanonicalSampleTable,
    ) -> HybridSamplingResult:
        """Build the hybrid table by union, deduplication and optional limiting."""

        if distribution_aware_table.columns != random_table.columns:
            raise ValueError(
                "Cannot build hybrid table because canonical column orders differ between "
                "distribution-aware and random tables."
            )

        dedup_columns = list(distribution_aware_table.columns)
        union_rows = list(distribution_aware_table.rows) + list(random_table.rows)

        unique_by_key: dict[tuple[int | float, ...], dict[str, int | float]] = {}
        for row in union_rows:
            key = _row_key(row, dedup_columns)
            if key not in unique_by_key:
                unique_by_key[key] = dict(row)

        sorted_unique_rows = sorted(
            unique_by_key.values(),
            key=lambda row: _row_key(row, dedup_columns),
        )

        configured_limit = config.limit_final_configs
        was_limited = False
        if configured_limit is not None and len(sorted_unique_rows) > configured_limit:
            sorted_unique_rows = sorted_unique_rows[:configured_limit]
            was_limited = True

        final_table = CanonicalSampleTable(
            columns=dedup_columns,
            rows=sorted_unique_rows,
        )

        return HybridSamplingResult(
            final_table=final_table,
            dedup_columns=dedup_columns,
            random_input_count=len(random_table.rows),
            distance_input_count=len(distribution_aware_table.rows),
            union_count_before_dedup=len(union_rows),
            unique_count_after_dedup=len(unique_by_key),
            final_count_after_limit=len(sorted_unique_rows),
            was_limited=was_limited,
            configured_limit=configured_limit,
        )

    @staticmethod
    def print_hybrid_result_summary(result: HybridSamplingResult) -> None:
        """Print a compact summary for step 7 progress tracking."""

        print("Step 7 summary (hybrid union + dedup):")
        print(f"  random_input_count: {result.random_input_count}")
        print(f"  distance_input_count: {result.distance_input_count}")
        print(f"  union_count_before_dedup: {result.union_count_before_dedup}")
        print(f"  unique_count_after_dedup: {result.unique_count_after_dedup}")
        print(f"  configured_limit: {result.configured_limit}")
        print(f"  was_limited: {result.was_limited}")
        print(f"  final_count_after_limit: {result.final_count_after_limit}")
        print(f"  dedup_columns: {result.dedup_columns}")
        print("  hybrid_preview_head:")
        PreviewUtils.print_preview_rows(PreviewUtils.preview_rows(result.final_table.rows))
        print()

    @staticmethod
    def export_csv_with_config_ids(
        config: SamplingConfig,
        hybrid_result: HybridSamplingResult,
    ) -> CsvExportResult:
        """Assign sequential config_ids and write configs.csv (steps 8 and 9).

        config_id is assigned as 1..n in the order established by step 7's
        deterministic sort, so no separate sorting pass is required here.
        Column order in the CSV: all binary options, all numeric options, config_id.
        """

        # option_columns already carries binary-then-numeric order from CanonicalSampleTable.
        option_columns = list(hybrid_result.final_table.columns)
        column_order = option_columns + ["config_id"]

        csv_path = config.output_csv_path
        with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=column_order, extrasaction="raise")
            writer.writeheader()
            for config_id, row in enumerate(hybrid_result.final_table.rows, start=1):
                output_row: dict[str, int | float] = dict(row)
                output_row["config_id"] = config_id
                writer.writerow(output_row)

        return CsvExportResult(
            csv_path=csv_path,
            exported_row_count=len(hybrid_result.final_table.rows),
            column_order=column_order,
        )

    @staticmethod
    def print_csv_export_summary(result: CsvExportResult) -> None:
        """Print a compact summary for steps 8+9 progress tracking."""

        print("Steps 8+9 summary (config_id assignment + CSV export):")
        print(f"  exported_row_count: {result.exported_row_count}")
        print(f"  csv_path: {result.csv_path}")
        print(f"  column_order: {result.column_order}")
        print()

    @staticmethod
    def export_metadata(
        config: SamplingConfig,
        hybrid_result: HybridSamplingResult,
        csv_export_result: CsvExportResult,
    ) -> MetadataExportResult:
        """Write configs.meta.json for step 10 with reproducibility-focused fields."""

        metadata: dict[str, object] = {
            "created_utc": _utc_now_iso(),
            "input_feature_model_path": _path_for_metadata(config.feature_model_path),
            "input_full_configs_csv_path": _path_for_metadata(config.full_configs_csv_path),
            "output_csv_path": _path_for_metadata(csv_export_result.csv_path),
            "strategies": {
                "random": {
                    "type": "seeded-row-sampling-from-full-xz-config-space",
                    "seed": config.random_seed,
                    "requested_num_configs": config.random_count,
                },
                "distribution_aware": {
                    "type": "splconqueror-distribution-aware",
                    "hybrid": "distribution-aware",
                    "seed": config.distance_seed,
                    "requested_num_configs": config.distance_count,
                },
            },
            "random_generation": {
                "summary": (
                    "Random branch samples rows from the precomputed full XZ configuration "
                    "CSV and injects the constant root feature during normalization."
                ),
            },
            "counts": {
                "random_input_count": hybrid_result.random_input_count,
                "distribution_aware_input_count": hybrid_result.distance_input_count,
                "union_count_before_dedup": hybrid_result.union_count_before_dedup,
                "unique_count_after_dedup": hybrid_result.unique_count_after_dedup,
                "final_count_after_optional_limit": hybrid_result.final_count_after_limit,
                "csv_exported_row_count": csv_export_result.exported_row_count,
                "limit_applied": hybrid_result.was_limited,
            },
            "option_columns": list(hybrid_result.final_table.columns),
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "package_versions": {
                "docker": _package_version_or_unknown("docker"),
                "splc2py": _package_version_or_local_checkout("splc2py"),
            },
            "seeds_and_budgets": {
                "random_seed": config.random_seed,
                "distance_seed": config.distance_seed,
                "random_count": config.random_count,
                "distance_count": config.distance_count,
                "limit_final_configs": config.limit_final_configs,
            },
        }

        meta_path = config.output_meta_path
        with meta_path.open("w", encoding="utf-8") as meta_file:
            json.dump(metadata, meta_file, indent=2)
            meta_file.write("\n")

        return MetadataExportResult(meta_path=meta_path, keys=sorted(metadata.keys()))

    @staticmethod
    def print_metadata_export_summary(result: MetadataExportResult) -> None:
        """Print a compact summary for step 10 progress tracking."""

        print("Step 10 summary (metadata export):")
        print(f"  meta_path: {result.meta_path}")
        print(f"  keys: {result.keys}")
        print()



def _row_key(row: dict[str, int | float], ordered_columns: list[str]) -> tuple[int | float, ...]:
    return tuple(row[column_name] for column_name in ordered_columns)


def _package_version_or_unknown(package_name: str) -> str:
    try:
        return importlib_metadata.version(package_name)
    except importlib_metadata.PackageNotFoundError:
        return "unknown"


def _package_version_or_local_checkout(package_name: str) -> str:
    try:
        return importlib_metadata.version(package_name)
    except importlib_metadata.PackageNotFoundError:
        return "local-workspace-checkout"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _path_for_metadata(path: Path) -> str:
    try:
        return str(path.relative_to(ARTIFACT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)
