"""Build the remaining PostgreSQL configurations after removing measured ones.

This helper subtracts an existing measured configuration list from a CSV that
contains the full PostgreSQL configuration space. It writes:

- one CSV with all remaining configurations
- several part files for easier batch execution on Slurm

Default inputs/outputs:
- all configs: `Sampling/full-enumeration/postgresql-configs-all.csv`
- measured configs: `job-liste/experimente/postgresql-configs.csv`
- remaining configs: `Sampling/full-enumeration/postgresql-configs-rest.csv`

Run:
- `python Sampling/full-enumeration/build_remaining_postgresql_configs.py`
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from feature_model_csv_utils import (
    FEATURE_COLUMNS,
    CSV_COLUMNS,
    feature_vector_key,
    read_config_csv,
    write_config_csv,
)


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ALL_CONFIGS_PATH = SCRIPT_DIR / "postgresql-configs-all.csv"
DEFAULT_MEASURED_CONFIGS_PATH = (
    SCRIPT_DIR.parent.parent / "job-liste" / "experimente" / "postgresql-configs.csv"
)
DEFAULT_OUTPUT_PATH = SCRIPT_DIR / "postgresql-configs-rest.csv"
DEFAULT_PART_PREFIX = "postgresql-configs-rest-part"
DEFAULT_PART_COUNT = 7


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the command line interface for the remaining-config builder."""

    parser = argparse.ArgumentParser(
        description="Subtract measured PostgreSQL configurations from the full set."
    )
    parser.add_argument(
        "--all-configs",
        type=Path,
        default=DEFAULT_ALL_CONFIGS_PATH,
        help="CSV with the full PostgreSQL configuration space.",
    )
    parser.add_argument(
        "--measured-configs",
        type=Path,
        default=DEFAULT_MEASURED_CONFIGS_PATH,
        help="CSV with already measured PostgreSQL configurations.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Target CSV path for the remaining configurations.",
    )
    parser.add_argument(
        "--part-count",
        type=int,
        default=DEFAULT_PART_COUNT,
        help="Number of part files to create.",
    )
    parser.add_argument(
        "--part-prefix",
        default=DEFAULT_PART_PREFIX,
        help="Filename prefix used for the part files.",
    )
    return parser


def validate_csv_schema(rows: list[dict[str, str]], csv_path: Path) -> None:
    """Validate that a configuration CSV matches the expected schema."""

    if not rows:
        raise ValueError(f"CSV is empty: {csv_path}")

    actual_columns = list(rows[0].keys())
    if actual_columns != CSV_COLUMNS:
        raise ValueError(
            f"Unexpected CSV schema in {csv_path}. "
            f"Expected {CSV_COLUMNS}, got {actual_columns}."
        )


def build_remaining_rows(
    all_rows: list[dict[str, str]],
    measured_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Subtract measured feature vectors from the full configuration space."""

    measured_keys = {feature_vector_key(row) for row in measured_rows}
    remaining_rows = [row for row in all_rows if feature_vector_key(row) not in measured_keys]
    return remaining_rows


def reassign_remaining_config_ids(
    rows: list[dict[str, str]],
    measured_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Renumber remaining rows so they continue after the measured ID range."""

    next_config_id = len(measured_rows) + 1
    renumbered_rows = []
    for offset, row in enumerate(rows):
        updated_row = dict(row)
        updated_row["config_id"] = str(next_config_id + offset)
        renumbered_rows.append(updated_row)
    return renumbered_rows


def build_part_path(output_path: Path, part_prefix: str, part_index: int) -> Path:
    """Create the output path for one part file."""

    return output_path.parent / f"{part_prefix}{part_index}.csv"


def write_part_files(
    rows: list[dict[str, str]],
    output_path: Path,
    part_prefix: str,
    part_count: int,
) -> list[tuple[Path, int]]:
    """Write the remaining rows into near-even chunks."""

    if part_count <= 0:
        raise ValueError(f"part_count must be positive, got {part_count}.")

    chunk_size = math.ceil(len(rows) / part_count) if rows else 0
    part_summaries = []

    for part_offset in range(part_count):
        start_index = part_offset * chunk_size
        end_index = min(start_index + chunk_size, len(rows))
        chunk_rows = rows[start_index:end_index]
        if not chunk_rows:
            continue

        part_index = part_offset + 1
        part_path = build_part_path(output_path, part_prefix, part_index)
        write_config_csv(chunk_rows, part_path)
        part_summaries.append((part_path, len(chunk_rows)))

    return part_summaries


def main() -> None:
    """Build the remaining configuration CSV and the split part files."""

    args = build_argument_parser().parse_args()
    all_rows = read_config_csv(args.all_configs)
    measured_rows = read_config_csv(args.measured_configs)

    validate_csv_schema(all_rows, args.all_configs)
    validate_csv_schema(measured_rows, args.measured_configs)

    remaining_rows = build_remaining_rows(all_rows=all_rows, measured_rows=measured_rows)
    remaining_rows = reassign_remaining_config_ids(
        rows=remaining_rows,
        measured_rows=measured_rows,
    )
    write_config_csv(remaining_rows, args.output)
    part_summaries = write_part_files(
        rows=remaining_rows,
        output_path=args.output,
        part_prefix=args.part_prefix,
        part_count=args.part_count,
    )

    print(f"All configurations: {len(all_rows)}")
    print(f"Measured configurations: {len(measured_rows)}")
    print(f"Remaining configurations: {len(remaining_rows)}")
    print(f"Remaining CSV: {args.output}")
    if remaining_rows:
        print(
            "Remaining config_id range: "
            f"{remaining_rows[0]['config_id']}..{remaining_rows[-1]['config_id']}"
        )
    print(f"Feature columns used for subtraction: {', '.join(FEATURE_COLUMNS)}")
    for part_path, row_count in part_summaries:
        print(f"Part file: {part_path} ({row_count} rows)")


if __name__ == "__main__":
    main()
