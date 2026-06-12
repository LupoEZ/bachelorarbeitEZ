"""Utilities for enumerating PostgreSQL configurations from a feature model.

This module centralizes the small amount of shared logic needed by the
standalone helper scripts in `Sampling/full-enumeration/`.

Inputs:
- `FeatureModel.xml` with binary and numeric configuration options.

Outputs:
- Ordered rows that match the CSV schema already used by PostgreSQL
  configuration lists in this repository.

The module is intentionally stdlib-only so the helpers remain easy to run in
cluster-adjacent environments.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import csv
import itertools
import xml.etree.ElementTree as ET


CSV_COLUMNS = [
    "root",
    "fsync",
    "synchronousCommit",
    "fullPageWrites",
    "trackActivities",
    "trackCounts",
    "sharedBuffers",
    "tempBuffers",
    "workMem",
    "config_id",
]

FEATURE_COLUMNS = CSV_COLUMNS[:-1]


@dataclass(frozen=True)
class NumericOption:
    """Represents one numeric option and its discrete values."""

    name: str
    values: tuple[float, ...]


@dataclass(frozen=True)
class FeatureModelDefinition:
    """Stores the parsed feature model in CSV-ready order."""

    binary_columns: tuple[str, ...]
    numeric_options: tuple[NumericOption, ...]


def parse_feature_model(xml_path: Path) -> FeatureModelDefinition:
    """Parse the PostgreSQL feature model and derive all discrete domains."""

    root = ET.parse(xml_path).getroot()

    binary_names = []
    for option in root.findall("./binaryOptions/configurationOption"):
        name_element = option.find("name")
        if name_element is None or name_element.text is None:
            raise ValueError("Binary option without a name found in feature model.")
        binary_names.append(name_element.text)

    numeric_options = []
    for option in root.findall("./numericOptions/configurationOption"):
        name_element = option.find("name")
        min_element = option.find("minValue")
        max_element = option.find("maxValue")
        step_element = option.find("stepFunction")

        if None in (name_element, min_element, max_element, step_element):
            raise ValueError("Numeric option is missing required XML fields.")
        if (
            name_element.text is None
            or min_element.text is None
            or max_element.text is None
            or step_element.text is None
        ):
            raise ValueError("Numeric option contains empty XML fields.")

        values = tuple(
            derive_numeric_values(
                option_name=name_element.text,
                min_value=float(min_element.text),
                max_value=float(max_element.text),
                step_function=step_element.text,
            )
        )
        numeric_options.append(NumericOption(name=name_element.text, values=values))

    parsed = FeatureModelDefinition(
        binary_columns=tuple(binary_names),
        numeric_options=tuple(numeric_options),
    )
    validate_expected_schema(parsed)
    return parsed


def derive_numeric_values(
    option_name: str,
    min_value: float,
    max_value: float,
    step_function: str,
) -> list[float]:
    """Expand the discrete numeric domain described by a SPLConqueror step function."""

    multiplier = parse_multiplier(option_name=option_name, step_function=step_function)
    values = []
    current_value = float(min_value)
    while current_value <= max_value:
        values.append(float(current_value))
        current_value *= multiplier
    return values


def parse_multiplier(option_name: str, step_function: str) -> float:
    """Parse simple multiplicative step functions such as `workMem * 4`."""

    expected_prefix = f"{option_name} * "
    if not step_function.startswith(expected_prefix):
        raise ValueError(
            f"Unsupported step function '{step_function}' for option '{option_name}'."
        )

    multiplier_text = step_function[len(expected_prefix) :].strip()
    try:
        multiplier = float(multiplier_text)
    except ValueError as error:
        raise ValueError(
            f"Unsupported multiplier '{multiplier_text}' in step function '{step_function}'."
        ) from error

    if multiplier <= 1:
        raise ValueError(
            f"Step function multiplier must be > 1, got {multiplier} for '{option_name}'."
        )
    return multiplier


def validate_expected_schema(feature_model: FeatureModelDefinition) -> None:
    """Ensure the parsed XML still matches the expected PostgreSQL CSV schema."""

    parsed_columns = list(feature_model.binary_columns) + [
        option.name for option in feature_model.numeric_options
    ]
    if parsed_columns != FEATURE_COLUMNS:
        raise ValueError(
            "Parsed feature order does not match expected PostgreSQL CSV schema. "
            f"Expected {FEATURE_COLUMNS}, got {parsed_columns}."
        )


def enumerate_all_config_rows(feature_model: FeatureModelDefinition) -> list[dict[str, object]]:
    """Enumerate the full PostgreSQL configuration space as CSV-ready rows."""

    binary_value_lists = [
        [1] if column == "root" else [0, 1] for column in feature_model.binary_columns
    ]
    numeric_value_lists = [list(option.values) for option in feature_model.numeric_options]
    value_lists = binary_value_lists + numeric_value_lists

    rows = []
    for config_id, combination in enumerate(itertools.product(*value_lists), start=1):
        row = dict(zip(FEATURE_COLUMNS, combination))
        row["config_id"] = config_id
        rows.append(row)
    return rows


def write_config_csv(rows: list[dict[str, object]], output_path: Path) -> None:
    """Write rows using the repository's established CSV header order."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def read_config_csv(csv_path: Path) -> list[dict[str, str]]:
    """Read a configuration CSV into memory."""

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader)


def feature_vector_key(row: dict[str, object]) -> tuple[str, ...]:
    """Build a comparable key without `config_id`."""

    return tuple(str(row[column]) for column in FEATURE_COLUMNS)
