"""Generate the full PostgreSQL configuration space as a CSV artifact.

This helper enumerates every valid configuration implied by the local
`FeatureModel.xml` and writes a CSV with the same structure as the existing
`postgresql-configs.csv` artifacts used for measurements.

Default output:
- `Sampling/full-enumeration/postgresql-configs-all.csv`

Run:
- `python Sampling/full-enumeration/generate_postgresql_full_configs.py`
"""

from __future__ import annotations

import argparse
from pathlib import Path

from feature_model_csv_utils import enumerate_all_config_rows, parse_feature_model, write_config_csv


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_FEATURE_MODEL_PATH = SCRIPT_DIR.parent / "FeatureModel.xml"
DEFAULT_OUTPUT_PATH = SCRIPT_DIR / "postgresql-configs-all.csv"


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the command line interface for the generator."""

    parser = argparse.ArgumentParser(
        description="Enumerate all PostgreSQL configurations from FeatureModel.xml."
    )
    parser.add_argument(
        "--feature-model",
        type=Path,
        default=DEFAULT_FEATURE_MODEL_PATH,
        help="Path to the PostgreSQL FeatureModel.xml.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Target CSV path for the full configuration space.",
    )
    return parser


def main() -> None:
    """Generate the full CSV and print a compact summary."""

    args = build_argument_parser().parse_args()
    feature_model = parse_feature_model(args.feature_model)
    all_rows = enumerate_all_config_rows(feature_model)
    write_config_csv(all_rows, args.output)

    print(f"Feature model: {args.feature_model}")
    print(f"Output CSV: {args.output}")
    print(f"Generated configurations: {len(all_rows)}")


if __name__ == "__main__":
    main()
