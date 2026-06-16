"""Random sampling for XZ based on the precomputed full configuration CSV."""

from __future__ import annotations

import csv
import random

from models import CanonicalSampleTable, FeatureModelContext, SamplingConfig
from preview_utils import PreviewUtils


class XzRandomSampler:
    @staticmethod
    def run(
        config: SamplingConfig,
        feature_model_context: FeatureModelContext,
    ) -> tuple[CanonicalSampleTable, int]:
        """Draw reproducible random configurations from the full XZ space."""

        canonical_columns = list(feature_model_context.binary_options) + list(
            feature_model_context.numeric_options
        )
        full_rows = _load_full_configuration_rows(
            config=config,
            canonical_columns=canonical_columns,
        )

        configuration_space_size = len(full_rows)
        if configuration_space_size == 0:
            raise RuntimeError("Random sampling found no valid XZ configurations.")

        if config.random_count > configuration_space_size:
            raise ValueError(
                "Requested random_count exceeds the available full configuration space: "
                f"{config.random_count} > {configuration_space_size}."
            )

        rng = random.Random(config.random_seed)
        selected_indices = rng.sample(range(configuration_space_size), config.random_count)
        random_rows = [full_rows[index] for index in selected_indices]

        return (
            CanonicalSampleTable(columns=canonical_columns, rows=random_rows),
            configuration_space_size,
        )

    @staticmethod
    def print_summary(
        random_table: CanonicalSampleTable,
        configuration_space_size: int,
    ) -> None:
        """Print a compact summary for the random branch."""

        print("Random sampling summary:")
        print(f"  configuration_space_size: {configuration_space_size}")
        print(f"  random_sample_count: {len(random_table.rows)}")
        print("  random_preview_head:")
        PreviewUtils.print_preview_rows(PreviewUtils.preview_rows(random_table.rows))
        print()


def _load_full_configuration_rows(
    config: SamplingConfig,
    canonical_columns: list[str],
) -> list[dict[str, int | float]]:
    with config.full_configs_csv_path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None:
            raise ValueError(
                f"Full configuration CSV has no header: {config.full_configs_csv_path}"
            )

        fieldnames = list(reader.fieldnames)
        csv_columns_without_config_id = [
            column_name for column_name in fieldnames if column_name != "config_id"
        ]
        expected_columns_without_root = [
            column_name for column_name in canonical_columns if column_name != "root"
        ]
        if csv_columns_without_config_id != expected_columns_without_root:
            raise ValueError(
                "Full configuration CSV columns do not match the feature model order. "
                f"CSV columns: {csv_columns_without_config_id}; "
                f"expected: {expected_columns_without_root}."
            )

        rows: list[dict[str, int | float]] = []
        for row_index, csv_row in enumerate(reader, start=2):
            rows.append(
                _normalize_csv_row(
                    csv_row=csv_row,
                    canonical_columns=canonical_columns,
                    row_index=row_index,
                )
            )

    return rows


def _normalize_csv_row(
    csv_row: dict[str, str | None],
    canonical_columns: list[str],
    row_index: int,
) -> dict[str, int | float]:
    normalized_row: dict[str, int | float] = {}

    for column_name in canonical_columns:
        if column_name == "root":
            normalized_row[column_name] = 1
            continue

        raw_value = csv_row.get(column_name)
        if raw_value is None or raw_value.strip() == "":
            raise ValueError(
                f"Missing value for column '{column_name}' in CSV row {row_index}."
            )

        try:
            normalized_row[column_name] = int(raw_value)
        except ValueError as error:
            raise ValueError(
                f"CSV row {row_index} contains a non-integer value for '{column_name}': "
                f"{raw_value!r}."
            ) from error

    return normalized_row
