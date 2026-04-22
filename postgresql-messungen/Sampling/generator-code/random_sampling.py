"""PostgreSQL-specific random sampling over the full 32×27 configuration space."""

from __future__ import annotations

import itertools
import random
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence

from models import CanonicalSampleTable, FeatureModelContext, SamplingConfig
from preview_utils import PreviewUtils


class PostgresqlRandomSampler:
    @staticmethod
    def run(
        config: SamplingConfig,
        feature_model_context: FeatureModelContext,
    ) -> tuple[CanonicalSampleTable, dict[str, list[float]], int, int, int]:
        binary_configurations = _build_postgresql_binary_configurations(
            feature_model_context.binary_options,
        )
        numeric_value_map = _extract_postgresql_numeric_value_map(
            feature_model_context.xml_tree,
            feature_model_context.numeric_options,
        )
        numeric_tuples = _build_numeric_tuples(
            feature_model_context.numeric_options,
            numeric_value_map,
        )

        if not binary_configurations:
            raise RuntimeError("Random sampling found no valid binary configurations.")

        if not numeric_tuples:
            raise RuntimeError("Random sampling found no valid numeric tuples.")

        configuration_space_size = len(binary_configurations) * len(numeric_tuples)
        if config.random_count > configuration_space_size:
            raise ValueError(
                "Requested random_count exceeds the available full configuration space: "
                f"{config.random_count} > {configuration_space_size}."
            )

        rng = random.Random(config.random_seed)
        selected_indices = rng.sample(range(configuration_space_size), config.random_count)

        random_rows: list[dict[str, int | float]] = []
        numeric_tuple_count = len(numeric_tuples)
        for index in selected_indices:
            binary_index, numeric_index = divmod(index, numeric_tuple_count)
            random_rows.append(
                _build_canonical_row(
                    feature_model_context.binary_options,
                    feature_model_context.numeric_options,
                    binary_configurations[binary_index],
                    numeric_tuples[numeric_index],
                )
            )

        return (
            CanonicalSampleTable(
                columns=list(feature_model_context.binary_options)
                + list(feature_model_context.numeric_options),
                rows=random_rows,
            ),
            numeric_value_map,
            configuration_space_size,
            len(binary_configurations),
            len(numeric_tuples),
        )

    @staticmethod
    def print_summary(
        random_table: CanonicalSampleTable,
        numeric_value_map: dict[str, list[float]],
        configuration_space_size: int,
        binary_configuration_count: int,
        numeric_tuple_count: int,
    ) -> None:
        print("Random sampling summary:")
        print(f"  binary_configuration_count: {binary_configuration_count}")
        print(f"  numeric_tuple_count: {numeric_tuple_count}")
        print(f"  configuration_space_size: {configuration_space_size}")
        print(f"  numeric_value_map: {numeric_value_map}")
        print(f"  random_sample_count: {len(random_table.rows)}")
        print("  random_preview_head:")
        PreviewUtils.print_preview_rows(PreviewUtils.preview_rows(random_table.rows))
        print()


def _build_postgresql_binary_configurations(
    binary_option_names: list[str],
) -> list[dict[str, int]]:
    if "root" not in binary_option_names:
        raise ValueError("PostgreSQL binary options must contain 'root'.")

    optional_binary_options = [
        option_name for option_name in binary_option_names if option_name != "root"
    ]
    configurations: list[dict[str, int]] = []

    for option_values in itertools.product((0, 1), repeat=len(optional_binary_options)):
        configuration = {"root": 1}
        for option_name, option_value in zip(optional_binary_options, option_values):
            configuration[option_name] = option_value
        configurations.append(configuration)

    return configurations


def _extract_postgresql_numeric_value_map(
    xml_tree: ET.ElementTree,
    numeric_option_names: list[str],
) -> dict[str, list[float]]:
    root = xml_tree.getroot()
    if root is None:
        raise ValueError("Feature model XML has no root element.")

    numeric_section = root.find("numericOptions")
    if numeric_section is None:
        raise ValueError("Feature model is missing the 'numericOptions' section.")

    value_map: dict[str, list[float]] = {}
    for option_node in numeric_section.findall("configurationOption"):
        option_name = _require_child_text(option_node, "name")
        if option_name not in numeric_option_names:
            continue

        current_value = float(_require_child_text(option_node, "minValue"))
        max_value = float(_require_child_text(option_node, "maxValue"))
        step_multiplier = _extract_postgresql_step_multiplier(
            _require_child_text(option_node, "stepFunction"),
            option_name,
        )
        values = [current_value]

        while current_value < max_value:
            next_value = current_value * step_multiplier
            if next_value <= current_value:
                raise ValueError(
                    "Numeric step function must increase monotonically for option "
                    f"'{option_name}', got {next_value} after {current_value}."
                )
            if next_value > max_value:
                break

            values.append(next_value)
            current_value = next_value

        value_map[option_name] = values

    missing_option_names = [
        option_name for option_name in numeric_option_names if option_name not in value_map
    ]
    if missing_option_names:
        missing = ", ".join(missing_option_names)
        raise ValueError(f"Missing numeric domains for: {missing}")

    return value_map


def _extract_postgresql_step_multiplier(expression: str, option_name: str) -> float:
    normalized_expression = expression.replace(" ", "")
    prefix = f"{option_name}*"
    if not normalized_expression.startswith(prefix):
        raise ValueError(
            f"Unsupported step function for '{option_name}': {expression}"
        )

    multiplier_text = normalized_expression.removeprefix(prefix)
    try:
        return float(multiplier_text)
    except ValueError as error:
        raise ValueError(
            f"Unsupported step multiplier for '{option_name}': {expression}"
        ) from error


def _build_numeric_tuples(
    numeric_option_names: list[str],
    numeric_value_map: Mapping[str, Sequence[float]],
) -> list[dict[str, float]]:
    if not numeric_option_names:
        return [{}]

    value_lists = [list(numeric_value_map[option_name]) for option_name in numeric_option_names]
    return [
        {
            option_name: float(option_value)
            for option_name, option_value in zip(numeric_option_names, option_values)
        }
        for option_values in itertools.product(*value_lists)
    ]


def _build_canonical_row(
    binary_option_names: list[str],
    numeric_option_names: list[str],
    binary_values: Mapping[str, int],
    numeric_values: Mapping[str, float],
) -> dict[str, int | float]:
    row: dict[str, int | float] = {}

    for option_name in binary_option_names:
        row[option_name] = int(binary_values[option_name])

    for option_name in numeric_option_names:
        row[option_name] = float(numeric_values[option_name])

    return row


def _require_child_text(node: ET.Element, child_name: str) -> str:
    child = node.find(child_name)
    if child is None or child.text is None or not child.text.strip():
        raise ValueError(f"Missing required XML field '{child_name}'.")
    return child.text.strip()
