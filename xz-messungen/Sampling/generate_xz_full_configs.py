"""Enumerate the full XZ configuration space from FeatureModel.xml.

This helper mirrors the PostgreSQL full-enumeration tooling, but is tailored to
the current XZ feature model:

- all modeled options are binary features
- mandatory mutually-exclusive groups are encoded via
  `optional=False` + `excludedOptions`
- optional toggles are encoded via `optional=True`

The script derives all valid configurations implied by that structure and
writes them as a CSV with one column per feature plus a trailing `config_id`.
"""

from __future__ import annotations

import argparse
import csv
import itertools
from dataclasses import dataclass
from pathlib import Path
import xml.etree.ElementTree as ET


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_FEATURE_MODEL_PATH = SCRIPT_DIR / "FeatureModel.xml"
DEFAULT_OUTPUT_PATH = SCRIPT_DIR / "xz-configs-all.csv"


@dataclass(frozen=True)
class BinaryOption:
    """Binary option parsed from the feature model."""

    name: str
    optional: bool
    excluded: tuple[str, ...]


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the command line interface for the generator."""

    parser = argparse.ArgumentParser(
        description="Enumerate all XZ configurations from FeatureModel.xml."
    )
    parser.add_argument(
        "--feature-model",
        type=Path,
        default=DEFAULT_FEATURE_MODEL_PATH,
        help="Path to the XZ FeatureModel.xml.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Target CSV path for the full configuration space.",
    )
    return parser


def parse_feature_model(xml_path: Path) -> list[BinaryOption]:
    """Parse the XZ feature model into ordered binary options."""

    root = ET.parse(xml_path).getroot()
    options: list[BinaryOption] = []

    for option in root.findall("./binaryOptions/configurationOption"):
        name = require_text(option.find("name"), "Binary option without a name found.")
        if name == "root":
            continue

        optional_text = require_text(
            option.find("optional"),
            f"Binary option '{name}' is missing the optional flag.",
        )
        if optional_text not in {"True", "False"}:
            raise ValueError(
                f"Binary option '{name}' has unsupported optional value: {optional_text!r}"
            )

        parent_text = text_or_empty(option.find("parent"))
        if parent_text and parent_text != "root":
            raise ValueError(
                f"Unsupported non-root parent {parent_text!r} for option '{name}'."
            )

        if option.find("impliedOptions") is not None and list(option.find("impliedOptions") or []):
            raise ValueError(
                f"Unsupported impliedOptions for option '{name}'. "
                "The XZ enumerator currently supports only exclusions and optional flags."
            )

        excluded_parent = option.find("excludedOptions")
        excluded = tuple(
            require_text(child, f"Empty excluded option entry in '{name}'.")
            for child in (excluded_parent.findall("option") if excluded_parent is not None else [])
        )

        options.append(
            BinaryOption(
                name=name,
                optional=(optional_text == "True"),
                excluded=excluded,
            )
        )

    if not options:
        raise ValueError("No binary options found in the XZ feature model.")
    return options


def require_text(element: ET.Element | None, message: str) -> str:
    """Return non-empty element text or raise a descriptive error."""

    if element is None or element.text is None:
        raise ValueError(message)
    return element.text.strip()


def text_or_empty(element: ET.Element | None) -> str:
    """Return stripped element text or an empty string."""

    if element is None or element.text is None:
        return ""
    return element.text.strip()


def build_exclusion_components(options: list[BinaryOption]) -> list[list[str]]:
    """Build connected components of mandatory options linked by exclusions."""

    mandatory = {option.name: option for option in options if not option.optional}
    adjacency = {name: set() for name in mandatory}

    for option in mandatory.values():
        for excluded in option.excluded:
            if excluded not in mandatory:
                raise ValueError(
                    f"Mandatory option '{option.name}' excludes unknown or optional option '{excluded}'."
                )
            adjacency[option.name].add(excluded)
            adjacency[excluded].add(option.name)

    components: list[list[str]] = []
    seen: set[str] = set()
    for name in mandatory:
        if name in seen:
            continue
        stack = [name]
        component: list[str] = []
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            component.append(current)
            stack.extend(sorted(adjacency[current] - seen))
        components.append(component)

    return components


def validate_components(
    components: list[list[str]],
    options_by_name: dict[str, BinaryOption],
) -> None:
    """Ensure mandatory exclusion components behave like XOR groups."""

    for component in components:
        if len(component) == 1:
            option = options_by_name[component[0]]
            if option.excluded:
                raise ValueError(
                    f"Option '{option.name}' has exclusions but no matching exclusion component."
                )
            continue

        expected = set(component)
        for name in component:
            option = options_by_name[name]
            actual = set(option.excluded)
            if actual != expected - {name}:
                raise ValueError(
                    "The XZ enumerator currently expects mandatory exclusion groups "
                    f"to be full XOR groups. Option '{name}' excludes {sorted(actual)}, "
                    f"expected {sorted(expected - {name})}."
                )


def enumerate_config_rows(options: list[BinaryOption]) -> list[dict[str, int]]:
    """Enumerate the full valid XZ configuration space."""

    options_by_name = {option.name: option for option in options}
    components = build_exclusion_components(options)
    validate_components(components, options_by_name)

    mandatory_groups = [sorted(component) for component in components]
    optional_flags = [option.name for option in options if option.optional]
    feature_columns = [option.name for option in options]

    group_choices = [group for group in mandatory_groups]
    optional_choices = [[0, 1] for _ in optional_flags]

    rows: list[dict[str, int]] = []
    for config_id, combination in enumerate(
        itertools.product(*group_choices, *optional_choices),
        start=1,
    ):
        selected_group_options = set(combination[: len(group_choices)])
        optional_values = combination[len(group_choices) :]

        row = {column: 0 for column in feature_columns}
        for selected in selected_group_options:
            row[selected] = 1
        for option_name, enabled in zip(optional_flags, optional_values):
            row[option_name] = int(enabled)

        row["config_id"] = config_id
        rows.append(row)

    return rows


def write_config_csv(
    rows: list[dict[str, int]],
    output_path: Path,
    feature_columns: list[str],
) -> None:
    """Write the generated rows using the feature-model order."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*feature_columns, "config_id"])
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Generate the full XZ configuration CSV and print a compact summary."""

    args = build_argument_parser().parse_args()
    options = parse_feature_model(args.feature_model)
    rows = enumerate_config_rows(options)
    feature_columns = [option.name for option in options]
    write_config_csv(rows, args.output, feature_columns)

    print(f"Feature model: {args.feature_model}")
    print(f"Output CSV: {args.output}")
    print(f"Binary feature columns: {len(feature_columns)}")
    print(f"Generated configurations: {len(rows)}")


if __name__ == "__main__":
    main()
