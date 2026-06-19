"""Extend an existing XZ configuration baseline with new samples.

This module wraps the existing sampling generator under `generator-code/` to
produce only *new* configurations relative to an existing `configs.csv`
baseline. It keeps the original offline sampling approach intact and adds an
iterative refill strategy that aims for an approximately balanced split between
random and distribution-aware samples.

Inputs:
- an existing baseline CSV in the same schema as `Sampling/samplings/configs.csv`
- the existing `Sampling/sampling-config.json`
- the requested extension size `n`

Outputs:
- a CSV containing only the newly added configurations
- a metadata JSON describing seeds, rounds, duplicate filtering and stop reasons
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import sys
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
GENERATOR_CODE_DIR = SCRIPT_DIR.parent / "generator-code"
if str(GENERATOR_CODE_DIR) not in sys.path:
    sys.path.insert(0, str(GENERATOR_CODE_DIR))

from final_result_builder import _row_key  # type: ignore  # noqa: E402
from models import CanonicalSampleTable, FeatureModelContext, SamplingConfig  # type: ignore  # noqa: E402
from paths import ARTIFACT_ROOT, CONFIG_PATH  # type: ignore  # noqa: E402
from preprocess import Preprocessor  # type: ignore  # noqa: E402
from preview_utils import PreviewUtils  # type: ignore  # noqa: E402
from random_sampling import XzRandomSampler  # type: ignore  # noqa: E402
from splc_sampling import SplcSampler  # type: ignore  # noqa: E402


MAX_ROUNDS = 10
MAX_STALLED_ROUNDS = 3


@dataclass(frozen=True)
class ExtensionRoundSummary:
    """Store one collection round for reproducibility and debugging."""

    strategy: str
    round_index: int
    seed: int
    requested_count: int
    unique_candidates_before_filter: int
    duplicate_against_baseline_or_extension: int
    accepted_new_count: int
    collected_total_after_round: int


@dataclass(frozen=True)
class StrategyCollectionResult:
    """Store the collected rows and stopping state of one strategy."""

    strategy: str
    target_count: int
    collected_rows: list[dict[str, int | float]]
    rounds: list[ExtensionRoundSummary]
    stop_reason: str
    stalled_rounds_at_stop: int
    reached_target: bool


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the baseline-aware extension run."""

    parser = argparse.ArgumentParser(
        description=(
            "Extend an existing XZ configs.csv baseline with new random and "
            "distribution-aware samples."
        )
    )
    parser.add_argument(
        "--baseline-csv",
        type=Path,
        required=True,
        help="Path to the existing baseline configs.csv file.",
    )
    parser.add_argument(
        "--extend-by",
        type=int,
        required=True,
        help="Number of additional configurations to generate.",
    )
    parser.add_argument(
        "--sampling-config",
        type=Path,
        default=CONFIG_PATH,
        help="Path to the existing sampling-config.json.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=SCRIPT_DIR / "extended-configs.csv",
        help="Path for the CSV containing only the new configurations.",
    )
    parser.add_argument(
        "--output-meta",
        type=Path,
        default=SCRIPT_DIR / "extended-configs.meta.json",
        help="Path for the metadata JSON of the extension run.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the baseline-aware extension workflow and write the new artifacts."""

    args = parse_args()
    if args.extend_by <= 0:
        raise ValueError("--extend-by must be > 0.")

    config = Preprocessor.load_config(args.sampling_config)
    feature_model_context = Preprocessor.load_feature_model_context(config)

    baseline_table, baseline_max_config_id = load_existing_configs_csv(
        args.baseline_csv,
        feature_model_context,
    )
    ordered_columns = list(baseline_table.columns)
    seen_keys = {_row_key(row, ordered_columns) for row in baseline_table.rows}

    target_random = args.extend_by // 2
    target_distance = args.extend_by - target_random

    print("Extension run summary:")
    print(f"  baseline_csv: {args.baseline_csv}")
    print(f"  baseline_row_count: {len(baseline_table.rows)}")
    print(f"  extend_by: {args.extend_by}")
    print(f"  random_target: {target_random}")
    print(f"  distribution_aware_target: {target_distance}")
    print()

    random_result = collect_random_extension_rows(
        base_config=config,
        feature_model_context=feature_model_context,
        ordered_columns=ordered_columns,
        seen_keys=seen_keys,
        target_count=target_random,
    )
    seen_keys.update(_row_key(row, ordered_columns) for row in random_result.collected_rows)
    distance_result = collect_distribution_aware_extension_rows(
        base_config=config,
        feature_model_context=feature_model_context,
        ordered_columns=ordered_columns,
        seen_keys=seen_keys,
        target_count=target_distance,
    )

    all_new_rows = list(random_result.collected_rows) + list(distance_result.collected_rows)
    sorted_new_rows = sorted(all_new_rows, key=lambda row: _row_key(row, ordered_columns))

    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    args.output_meta.parent.mkdir(parents=True, exist_ok=True)

    export_extension_csv(
        output_csv_path=args.output_csv,
        ordered_columns=ordered_columns,
        rows=sorted_new_rows,
        starting_config_id=baseline_max_config_id + 1,
    )
    export_extension_metadata(
        output_meta_path=args.output_meta,
        baseline_csv_path=args.baseline_csv,
        baseline_row_count=len(baseline_table.rows),
        baseline_max_config_id=baseline_max_config_id,
        base_sampling_config_path=args.sampling_config,
        full_configs_csv_path=config.full_configs_csv_path,
        output_csv_path=args.output_csv,
        extend_by=args.extend_by,
        random_result=random_result,
        distance_result=distance_result,
        actual_extension_count=len(sorted_new_rows),
        ordered_columns=ordered_columns,
    )

    print_collection_summary(random_result)
    print_collection_summary(distance_result)
    print("Final extension preview:")
    PreviewUtils.print_preview_rows(PreviewUtils.preview_rows(sorted_new_rows))
    print()
    print(f"Wrote extension CSV: {args.output_csv}")
    print(f"Wrote extension metadata: {args.output_meta}")


def load_existing_configs_csv(
    baseline_csv_path: Path,
    feature_model_context: FeatureModelContext,
) -> tuple[CanonicalSampleTable, int]:
    """Load an existing baseline CSV into the canonical row format."""

    if not baseline_csv_path.exists():
        raise FileNotFoundError(f"Baseline CSV does not exist: {baseline_csv_path}")

    expected_columns = list(feature_model_context.binary_options) + list(
        feature_model_context.numeric_options
    )
    rows: list[dict[str, int | float]] = []
    max_config_id = 0

    with baseline_csv_path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None:
            raise ValueError(f"Baseline CSV has no header: {baseline_csv_path}")

        fieldnames = list(reader.fieldnames)
        missing_columns = [column for column in expected_columns if column not in fieldnames]
        if missing_columns:
            missing = ", ".join(missing_columns)
            raise ValueError(f"Baseline CSV is missing required option columns: {missing}")

        for row_index, input_row in enumerate(reader, start=2):
            canonical_row: dict[str, int | float] = {}
            for option_name in feature_model_context.binary_options:
                canonical_row[option_name] = parse_binary_csv_value(
                    input_row.get(option_name),
                    option_name,
                    row_index,
                )
            for option_name in feature_model_context.numeric_options:
                canonical_row[option_name] = parse_numeric_csv_value(
                    input_row.get(option_name),
                    option_name,
                    row_index,
                )
            rows.append(canonical_row)

            config_id_text = input_row.get("config_id")
            if config_id_text is not None and config_id_text.strip():
                max_config_id = max(max_config_id, int(config_id_text))

    return CanonicalSampleTable(columns=expected_columns, rows=rows), max_config_id


def parse_binary_csv_value(value: str | None, option_name: str, row_index: int) -> int:
    """Parse a binary CSV cell into a canonical 0/1 integer."""

    if value is None:
        raise ValueError(f"Missing binary value for '{option_name}' in CSV row {row_index}.")
    stripped = value.strip()
    if stripped not in {"0", "1"}:
        raise ValueError(
            f"Binary value for '{option_name}' in CSV row {row_index} must be 0 or 1, got {value!r}."
        )
    return int(stripped)


def parse_numeric_csv_value(value: str | None, option_name: str, row_index: int) -> float:
    """Parse a numeric CSV cell into a canonical float."""

    if value is None:
        raise ValueError(f"Missing numeric value for '{option_name}' in CSV row {row_index}.")
    try:
        return float(value.strip())
    except ValueError as error:
        raise ValueError(
            f"Numeric value for '{option_name}' in CSV row {row_index} is invalid: {value!r}."
        ) from error


def collect_random_extension_rows(
    base_config: SamplingConfig,
    feature_model_context: FeatureModelContext,
    ordered_columns: list[str],
    seen_keys: set[tuple[int | float, ...]],
    target_count: int,
) -> StrategyCollectionResult:
    """Collect new random configurations while filtering baseline duplicates."""

    if target_count == 0:
        return StrategyCollectionResult(
            strategy="random",
            target_count=0,
            collected_rows=[],
            rounds=[],
            stop_reason="target-zero",
            stalled_rounds_at_stop=0,
            reached_target=True,
        )

    collected_rows: list[dict[str, int | float]] = []
    local_seen_keys = set(seen_keys)
    rounds: list[ExtensionRoundSummary] = []
    stalled_rounds = 0

    for round_index in range(1, MAX_ROUNDS + 1):
        remaining = target_count - len(collected_rows)
        if remaining <= 0:
            break

        requested_count = math.ceil(remaining * 1.2)
        round_seed = base_config.random_seed + round_index
        round_config = replace(
            base_config,
            random_seed=round_seed,
            random_count=requested_count,
        )
        random_table, _ = XzRandomSampler.run(round_config, feature_model_context)
        accepted_rows, duplicate_count = filter_new_rows(
            random_table.rows,
            ordered_columns,
            local_seen_keys,
            remaining,
        )
        collected_rows.extend(accepted_rows)
        rounds.append(
            ExtensionRoundSummary(
                strategy="random",
                round_index=round_index,
                seed=round_seed,
                requested_count=requested_count,
                unique_candidates_before_filter=len(random_table.rows),
                duplicate_against_baseline_or_extension=duplicate_count,
                accepted_new_count=len(accepted_rows),
                collected_total_after_round=len(collected_rows),
            )
        )

        if accepted_rows:
            stalled_rounds = 0
        else:
            stalled_rounds += 1

        if len(collected_rows) >= target_count:
            return StrategyCollectionResult(
                strategy="random",
                target_count=target_count,
                collected_rows=collected_rows[:target_count],
                rounds=rounds,
                stop_reason="target-reached",
                stalled_rounds_at_stop=stalled_rounds,
                reached_target=True,
            )
        if stalled_rounds >= MAX_STALLED_ROUNDS:
            return StrategyCollectionResult(
                strategy="random",
                target_count=target_count,
                collected_rows=collected_rows,
                rounds=rounds,
                stop_reason="no-progress-3-rounds",
                stalled_rounds_at_stop=stalled_rounds,
                reached_target=False,
            )

    return StrategyCollectionResult(
        strategy="random",
        target_count=target_count,
        collected_rows=collected_rows,
        rounds=rounds,
        stop_reason="max-rounds-reached",
        stalled_rounds_at_stop=stalled_rounds,
        reached_target=len(collected_rows) >= target_count,
    )


def collect_distribution_aware_extension_rows(
    base_config: SamplingConfig,
    feature_model_context: FeatureModelContext,
    ordered_columns: list[str],
    seen_keys: set[tuple[int | float, ...]],
    target_count: int,
) -> StrategyCollectionResult:
    """Collect new distribution-aware configurations via progressive oversampling."""

    if target_count == 0:
        return StrategyCollectionResult(
            strategy="distribution-aware",
            target_count=0,
            collected_rows=[],
            rounds=[],
            stop_reason="target-zero",
            stalled_rounds_at_stop=0,
            reached_target=True,
        )

    collected_rows: list[dict[str, int | float]] = []
    local_seen_keys = set(seen_keys)
    rounds: list[ExtensionRoundSummary] = []
    stalled_rounds = 0

    for round_index in range(1, MAX_ROUNDS + 1):
        remaining = target_count - len(collected_rows)
        if remaining <= 0:
            break

        growth_factor = 1.0 + (0.2 * (round_index - 1))
        requested_count = math.ceil(target_count * growth_factor)
        round_seed = base_config.distance_seed + round_index
        round_config = replace(
            base_config,
            distance_seed=round_seed,
            distance_count=requested_count,
        )
        splc_results = SplcSampler.run(round_config, feature_model_context)
        canonical_table = SplcSampler.normalize_distribution_aware_samples(
            splc_results,
            feature_model_context,
        )
        accepted_rows, duplicate_count = filter_new_rows(
            canonical_table.rows,
            ordered_columns,
            local_seen_keys,
            remaining,
        )
        collected_rows.extend(accepted_rows)
        rounds.append(
            ExtensionRoundSummary(
                strategy="distribution-aware",
                round_index=round_index,
                seed=round_seed,
                requested_count=requested_count,
                unique_candidates_before_filter=len(canonical_table.rows),
                duplicate_against_baseline_or_extension=duplicate_count,
                accepted_new_count=len(accepted_rows),
                collected_total_after_round=len(collected_rows),
            )
        )

        if accepted_rows:
            stalled_rounds = 0
        else:
            stalled_rounds += 1

        if len(collected_rows) >= target_count:
            return StrategyCollectionResult(
                strategy="distribution-aware",
                target_count=target_count,
                collected_rows=collected_rows[:target_count],
                rounds=rounds,
                stop_reason="target-reached",
                stalled_rounds_at_stop=stalled_rounds,
                reached_target=True,
            )
        if stalled_rounds >= MAX_STALLED_ROUNDS:
            return StrategyCollectionResult(
                strategy="distribution-aware",
                target_count=target_count,
                collected_rows=collected_rows,
                rounds=rounds,
                stop_reason="no-progress-3-rounds",
                stalled_rounds_at_stop=stalled_rounds,
                reached_target=False,
            )

    return StrategyCollectionResult(
        strategy="distribution-aware",
        target_count=target_count,
        collected_rows=collected_rows,
        rounds=rounds,
        stop_reason="max-rounds-reached",
        stalled_rounds_at_stop=stalled_rounds,
        reached_target=len(collected_rows) >= target_count,
    )


def filter_new_rows(
    candidate_rows: list[dict[str, int | float]],
    ordered_columns: list[str],
    seen_keys: set[tuple[int | float, ...]],
    limit: int,
) -> tuple[list[dict[str, int | float]], int]:
    """Keep only new rows that are not already part of baseline or extension."""

    accepted_rows: list[dict[str, int | float]] = []
    duplicate_count = 0

    for row in candidate_rows:
        row_key = _row_key(row, ordered_columns)
        if row_key in seen_keys:
            duplicate_count += 1
            continue

        seen_keys.add(row_key)
        accepted_rows.append(dict(row))
        if len(accepted_rows) >= limit:
            break

    return accepted_rows, duplicate_count


def export_extension_csv(
    output_csv_path: Path,
    ordered_columns: list[str],
    rows: list[dict[str, int | float]],
    starting_config_id: int,
) -> None:
    """Write only the new extension rows as a configs.csv-compatible artifact."""

    fieldnames = list(ordered_columns) + ["config_id"]
    with output_csv_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames, extrasaction="raise")
        writer.writeheader()
        for offset, row in enumerate(rows, start=0):
            output_row: dict[str, int | float] = dict(row)
            output_row["config_id"] = starting_config_id + offset
            writer.writerow(output_row)


def export_extension_metadata(
    output_meta_path: Path,
    baseline_csv_path: Path,
    baseline_row_count: int,
    baseline_max_config_id: int,
    base_sampling_config_path: Path,
    full_configs_csv_path: Path,
    output_csv_path: Path,
    extend_by: int,
    random_result: StrategyCollectionResult,
    distance_result: StrategyCollectionResult,
    actual_extension_count: int,
    ordered_columns: list[str],
) -> None:
    """Write reproducibility metadata for the extension run."""

    metadata = {
        "created_utc": utc_now_iso(),
        "run_type": "baseline-aware-extension",
        "system": "xz",
        "baseline_csv_path": path_for_metadata(baseline_csv_path),
        "baseline_row_count": baseline_row_count,
        "baseline_max_config_id": baseline_max_config_id,
        "base_sampling_config_path": path_for_metadata(base_sampling_config_path),
        "input_full_configs_csv_path": path_for_metadata(full_configs_csv_path),
        "output_csv_path": path_for_metadata(output_csv_path),
        "requested_extension_count": extend_by,
        "actual_extension_count": actual_extension_count,
        "targets": {
            "random": random_result.target_count,
            "distribution_aware": distance_result.target_count,
        },
        "stop_conditions": {
            "max_rounds": MAX_ROUNDS,
            "max_stalled_rounds": MAX_STALLED_ROUNDS,
        },
        "results": {
            "random": strategy_result_to_metadata(random_result),
            "distribution_aware": strategy_result_to_metadata(distance_result),
        },
        "output_columns": list(ordered_columns) + ["config_id"],
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "package_versions": {
            "docker": package_version_or_unknown("docker"),
            "splc2py": package_version_or_local_checkout("splc2py"),
        },
    }

    with output_meta_path.open("w", encoding="utf-8") as meta_file:
        json.dump(metadata, meta_file, indent=2)
        meta_file.write("\n")


def strategy_result_to_metadata(result: StrategyCollectionResult) -> dict[str, object]:
    """Convert one strategy result into JSON-friendly metadata."""

    return {
        "target_count": result.target_count,
        "collected_count": len(result.collected_rows),
        "reached_target": result.reached_target,
        "stop_reason": result.stop_reason,
        "stalled_rounds_at_stop": result.stalled_rounds_at_stop,
        "rounds": [asdict(round_summary) for round_summary in result.rounds],
    }


def print_collection_summary(result: StrategyCollectionResult) -> None:
    """Print a compact summary of one extension strategy."""

    print(f"{result.strategy} extension summary:")
    print(f"  target_count: {result.target_count}")
    print(f"  collected_count: {len(result.collected_rows)}")
    print(f"  reached_target: {result.reached_target}")
    print(f"  stop_reason: {result.stop_reason}")
    print("  preview_head:")
    PreviewUtils.print_preview_rows(PreviewUtils.preview_rows(result.collected_rows))
    print()


def package_version_or_unknown(package_name: str) -> str:
    """Return an installed package version or 'unknown'."""

    try:
        return importlib_metadata.version(package_name)
    except importlib_metadata.PackageNotFoundError:
        return "unknown"


def package_version_or_local_checkout(package_name: str) -> str:
    """Return an installed package version or mark a local checkout."""

    try:
        return importlib_metadata.version(package_name)
    except importlib_metadata.PackageNotFoundError:
        return "local-workspace-checkout"


def utc_now_iso() -> str:
    """Return a compact UTC timestamp for metadata files."""

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def path_for_metadata(path: Path) -> str:
    """Prefer artifact-relative paths in metadata while keeping absolute fallbacks."""

    try:
        return str(path.resolve().relative_to(ARTIFACT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path.resolve())


if __name__ == "__main__":
    main()
