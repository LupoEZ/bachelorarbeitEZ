"""Extend an existing XZ configuration baseline with new samples.

This module wraps the existing sampling generator under `generator-code/` to
produce only *new* configurations relative to an existing baseline. It keeps
the original offline sampling approach intact and adds an iterative refill
strategy that aims for an approximately balanced split between random and
distribution-aware samples.

Inputs:
- either one baseline CSV (`--baseline-csv`) or a directory of baseline CSVs
  (`--baseline-dir`), each in the same schema as `Sampling/samplings/configs.csv`
- the existing `Sampling/sampling-config.json`
- the requested extension size `n`

Outputs:
- a CSV containing only the newly added configurations
- a metadata JSON describing seeds, rounds, duplicate filtering and stop reasons

Example:
    python extend_xz_configs.py \\
      --baseline-dir ../../experimente/xz-configs \\
      --extend-by 500 \\
      --output-csv ../../experimente/xz-configs/xz-extended-configs2.csv \\
      --output-meta ../../experimente/xz-configs/xz-extended-configs2.meta.json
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


@dataclass(frozen=True)
class BaselineSourceSummary:
    """Describe one CSV that contributed to the merged baseline."""

    path: Path
    row_count: int
    max_config_id: int


@dataclass(frozen=True)
class MergedBaseline:
    """Merged baseline rows plus provenance for metadata and ID assignment."""

    table: CanonicalSampleTable
    max_config_id: int
    sources: list[BaselineSourceSummary]
    unique_row_count: int


@dataclass(frozen=True)
class StrategySeedState:
    """Store how one strategy resolved its starting seed for this run."""

    strategy: str
    configured_base_seed: int
    highest_used_seed: int | None
    round_1_seed: int


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the baseline-aware extension run."""

    parser = argparse.ArgumentParser(
        description=(
            "Extend an existing XZ configs baseline with new random and "
            "distribution-aware samples. Pass either --baseline-csv or "
            "--baseline-dir."
        )
    )
    baseline_group = parser.add_mutually_exclusive_group(required=True)
    baseline_group.add_argument(
        "--baseline-csv",
        type=Path,
        default=None,
        help="Path to a single existing baseline configs.csv file.",
    )
    baseline_group.add_argument(
        "--baseline-dir",
        type=Path,
        default=None,
        help=(
            "Directory whose top-level *.csv files are merged as the baseline "
            "(e.g. experimente/xz-configs)."
        ),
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

    if args.baseline_dir is not None:
        baseline = load_baseline_from_directory(
            args.baseline_dir,
            feature_model_context,
            exclude_csv_path=args.output_csv,
        )
    else:
        baseline = load_baseline_from_csv_files(
            [args.baseline_csv],
            feature_model_context,
        )

    ordered_columns = list(baseline.table.columns)
    seen_keys = {_row_key(row, ordered_columns) for row in baseline.table.rows}
    seed_states = resolve_strategy_seed_states(
        baseline_dir=args.baseline_dir,
        baseline_csv=args.baseline_csv,
        output_meta_path=args.output_meta,
        base_config=config,
    )

    target_random = args.extend_by // 2
    target_distance = args.extend_by - target_random

    print("Extension run summary:")
    if args.baseline_dir is not None:
        print(f"  baseline_dir: {args.baseline_dir}")
    print(f"  baseline_sources: {len(baseline.sources)}")
    for source in baseline.sources:
        print(
            f"    - {source.path} "
            f"(rows={source.row_count}, max_config_id={source.max_config_id})"
        )
    print(f"  baseline_row_count_loaded: {sum(s.row_count for s in baseline.sources)}")
    print(f"  baseline_unique_row_count: {baseline.unique_row_count}")
    print(f"  baseline_max_config_id: {baseline.max_config_id}")
    print(
        "  random_seed_start: "
        f"{seed_states['random'].round_1_seed} "
        f"(highest_used_seed={seed_states['random'].highest_used_seed})"
    )
    print(
        "  distribution_aware_seed_start: "
        f"{seed_states['distribution_aware'].round_1_seed} "
        f"(highest_used_seed={seed_states['distribution_aware'].highest_used_seed})"
    )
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
        round_1_seed=seed_states["random"].round_1_seed,
    )
    seen_keys.update(_row_key(row, ordered_columns) for row in random_result.collected_rows)
    distance_result = collect_distribution_aware_extension_rows(
        base_config=config,
        feature_model_context=feature_model_context,
        ordered_columns=ordered_columns,
        seen_keys=seen_keys,
        target_count=target_distance,
        round_1_seed=seed_states["distribution_aware"].round_1_seed,
    )

    all_new_rows = list(random_result.collected_rows) + list(distance_result.collected_rows)
    sorted_new_rows = sorted(all_new_rows, key=lambda row: _row_key(row, ordered_columns))

    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    args.output_meta.parent.mkdir(parents=True, exist_ok=True)

    export_extension_csv(
        output_csv_path=args.output_csv,
        ordered_columns=ordered_columns,
        rows=sorted_new_rows,
        starting_config_id=baseline.max_config_id + 1,
    )
    export_extension_metadata(
        output_meta_path=args.output_meta,
        baseline=baseline,
        baseline_dir=args.baseline_dir,
        base_sampling_config_path=args.sampling_config,
        full_configs_csv_path=config.full_configs_csv_path,
        output_csv_path=args.output_csv,
        extend_by=args.extend_by,
        random_result=random_result,
        distance_result=distance_result,
        seed_states=seed_states,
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


def discover_baseline_csv_paths(
    baseline_dir: Path,
    exclude_csv_path: Path | None = None,
) -> list[Path]:
    """Return sorted top-level *.csv paths in a baseline directory."""

    if not baseline_dir.exists():
        raise FileNotFoundError(f"Baseline directory does not exist: {baseline_dir}")
    if not baseline_dir.is_dir():
        raise NotADirectoryError(f"--baseline-dir is not a directory: {baseline_dir}")

    csv_paths = sorted(
        path for path in baseline_dir.iterdir() if path.is_file() and path.suffix.lower() == ".csv"
    )
    if exclude_csv_path is not None:
        exclude_resolved = exclude_csv_path.resolve()
        csv_paths = [path for path in csv_paths if path.resolve() != exclude_resolved]

    if not csv_paths:
        raise FileNotFoundError(
            f"No baseline *.csv files found in directory: {baseline_dir}"
        )
    return csv_paths


def load_baseline_from_directory(
    baseline_dir: Path,
    feature_model_context: FeatureModelContext,
    exclude_csv_path: Path | None = None,
) -> MergedBaseline:
    """Load and merge all top-level CSV baselines from a directory."""

    csv_paths = discover_baseline_csv_paths(baseline_dir, exclude_csv_path=exclude_csv_path)
    return load_baseline_from_csv_files(csv_paths, feature_model_context)


def discover_baseline_meta_paths(
    meta_dir: Path,
    exclude_meta_path: Path | None = None,
) -> list[Path]:
    """Return sorted top-level *.meta.json paths in a baseline directory."""

    if not meta_dir.exists():
        raise FileNotFoundError(f"Metadata directory does not exist: {meta_dir}")
    if not meta_dir.is_dir():
        raise NotADirectoryError(f"Metadata directory is not a directory: {meta_dir}")

    meta_paths = sorted(
        path
        for path in meta_dir.iterdir()
        if path.is_file() and path.name.endswith(".meta.json")
    )
    if exclude_meta_path is not None:
        exclude_resolved = exclude_meta_path.resolve()
        meta_paths = [path for path in meta_paths if path.resolve() != exclude_resolved]
    return meta_paths


def resolve_strategy_seed_states(
    baseline_dir: Path | None,
    baseline_csv: Path | None,
    output_meta_path: Path,
    base_config: SamplingConfig,
) -> dict[str, StrategySeedState]:
    """Resolve round-1 seeds from previous metadata, or fall back to config seeds."""

    meta_root = baseline_dir if baseline_dir is not None else baseline_csv.parent
    meta_paths = discover_baseline_meta_paths(meta_root, exclude_meta_path=output_meta_path)

    random_highest_seed = find_highest_used_seed(meta_paths, "random")
    distribution_highest_seed = find_highest_used_seed(meta_paths, "distribution_aware")

    return {
        "random": StrategySeedState(
            strategy="random",
            configured_base_seed=base_config.random_seed,
            highest_used_seed=random_highest_seed,
            round_1_seed=(
                random_highest_seed if random_highest_seed is not None else base_config.random_seed
            ),
        ),
        "distribution_aware": StrategySeedState(
            strategy="distribution_aware",
            configured_base_seed=base_config.distance_seed,
            highest_used_seed=distribution_highest_seed,
            round_1_seed=(
                distribution_highest_seed
                if distribution_highest_seed is not None
                else base_config.distance_seed
            ),
        ),
    }


def find_highest_used_seed(meta_paths: list[Path], strategy: str) -> int | None:
    """Return the highest documented round seed for one extension strategy."""

    highest_seed: int | None = None
    strategy_key = "distribution_aware" if strategy == "distribution_aware" else "random"

    for meta_path in meta_paths:
        with meta_path.open("r", encoding="utf-8") as meta_file:
            metadata = json.load(meta_file)

        results = metadata.get("results")
        if not isinstance(results, dict):
            continue

        strategy_result = results.get(strategy_key)
        if not isinstance(strategy_result, dict):
            continue

        rounds = strategy_result.get("rounds")
        if not isinstance(rounds, list):
            continue

        for round_summary in rounds:
            if not isinstance(round_summary, dict):
                continue
            seed = round_summary.get("seed")
            if isinstance(seed, int):
                highest_seed = seed if highest_seed is None else max(highest_seed, seed)

    return highest_seed


def load_baseline_from_csv_files(
    csv_paths: list[Path],
    feature_model_context: FeatureModelContext,
) -> MergedBaseline:
    """Load one or more baseline CSVs and merge rows after integrity checks.

    Raises if any feature vector or config_id appears more than once within or
    across the provided baseline CSVs.
    """

    if not csv_paths:
        raise ValueError("At least one baseline CSV path is required.")

    expected_columns = list(feature_model_context.binary_options) + list(
        feature_model_context.numeric_options
    )
    merged_rows: list[dict[str, int | float]] = []
    seen_feature_keys: dict[tuple[int | float, ...], tuple[Path, int]] = {}
    seen_config_ids: dict[int, tuple[Path, int]] = {}
    sources: list[BaselineSourceSummary] = []
    max_config_id = 0

    for csv_path in csv_paths:
        table, file_max_config_id, config_ids = load_existing_configs_csv(
            csv_path,
            feature_model_context,
        )
        if list(table.columns) != expected_columns:
            raise ValueError(
                f"Baseline CSV column order/schema mismatch in {csv_path}. "
                f"Expected {expected_columns}, got {list(table.columns)}."
            )
        if len(config_ids) != len(table.rows):
            raise ValueError(
                f"Internal error while loading {csv_path}: "
                "config_id list length does not match row count."
            )

        for row_index, (row, config_id) in enumerate(
            zip(table.rows, config_ids, strict=True),
            start=2,
        ):
            row_key = _row_key(row, expected_columns)

            previous_feature = seen_feature_keys.get(row_key)
            if previous_feature is not None:
                previous_path, previous_config_id = previous_feature
                raise ValueError(
                    "Duplicate configuration feature vector in baseline CSVs.\n"
                    f"  first:  {previous_path} (config_id={previous_config_id})\n"
                    f"  second: {csv_path.resolve()} (config_id={config_id}, csv_row={row_index})"
                )

            previous_id = seen_config_ids.get(config_id)
            if previous_id is not None:
                previous_path, previous_row_index = previous_id
                raise ValueError(
                    "Duplicate config_id in baseline CSVs.\n"
                    f"  config_id={config_id}\n"
                    f"  first:  {previous_path} (csv_row={previous_row_index})\n"
                    f"  second: {csv_path.resolve()} (csv_row={row_index})"
                )

            seen_feature_keys[row_key] = (csv_path.resolve(), config_id)
            seen_config_ids[config_id] = (csv_path.resolve(), row_index)
            merged_rows.append(dict(row))

        sources.append(
            BaselineSourceSummary(
                path=csv_path.resolve(),
                row_count=len(table.rows),
                max_config_id=file_max_config_id,
            )
        )
        max_config_id = max(max_config_id, file_max_config_id)

    return MergedBaseline(
        table=CanonicalSampleTable(columns=expected_columns, rows=merged_rows),
        max_config_id=max_config_id,
        sources=sources,
        unique_row_count=len(merged_rows),
    )


def load_existing_configs_csv(
    baseline_csv_path: Path,
    feature_model_context: FeatureModelContext,
) -> tuple[CanonicalSampleTable, int, list[int]]:
    """Load an existing baseline CSV into the canonical row format.

    Returns:
        Canonical table, maximum config_id, and one config_id per row (aligned).
    """

    if not baseline_csv_path.exists():
        raise FileNotFoundError(f"Baseline CSV does not exist: {baseline_csv_path}")

    expected_columns = list(feature_model_context.binary_options) + list(
        feature_model_context.numeric_options
    )
    rows: list[dict[str, int | float]] = []
    config_ids: list[int] = []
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
        if "config_id" not in fieldnames:
            raise ValueError(f"Baseline CSV is missing required column 'config_id': {baseline_csv_path}")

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
            if config_id_text is None or not str(config_id_text).strip():
                raise ValueError(
                    f"Missing config_id in {baseline_csv_path} at CSV row {row_index}."
                )
            try:
                config_id = int(str(config_id_text).strip())
            except ValueError as error:
                raise ValueError(
                    f"Invalid config_id in {baseline_csv_path} at CSV row {row_index}: "
                    f"{config_id_text!r}"
                ) from error
            if config_id <= 0:
                raise ValueError(
                    f"config_id must be a positive integer in {baseline_csv_path} "
                    f"at CSV row {row_index}, got {config_id}."
                )
            config_ids.append(config_id)
            max_config_id = max(max_config_id, config_id)

    return CanonicalSampleTable(columns=expected_columns, rows=rows), max_config_id, config_ids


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
    round_1_seed: int,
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
        round_seed = round_1_seed + (round_index - 1)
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
    round_1_seed: int,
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
        round_seed = round_1_seed + (round_index - 1)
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
    baseline: MergedBaseline,
    baseline_dir: Path | None,
    base_sampling_config_path: Path,
    full_configs_csv_path: Path,
    output_csv_path: Path,
    extend_by: int,
    random_result: StrategyCollectionResult,
    distance_result: StrategyCollectionResult,
    seed_states: dict[str, StrategySeedState],
    actual_extension_count: int,
    ordered_columns: list[str],
) -> None:
    """Write reproducibility metadata for the extension run."""

    metadata = {
        "created_utc": utc_now_iso(),
        "run_type": "baseline-aware-extension",
        "system": "xz",
        "baseline_dir": path_for_metadata(baseline_dir) if baseline_dir is not None else None,
        "baseline_sources": [
            {
                "path": path_for_metadata(source.path),
                "row_count": source.row_count,
                "max_config_id": source.max_config_id,
            }
            for source in baseline.sources
        ],
        "baseline_row_count_loaded": sum(source.row_count for source in baseline.sources),
        "baseline_unique_row_count": baseline.unique_row_count,
        "baseline_max_config_id": baseline.max_config_id,
        # Kept for compatibility with earlier single-CSV metadata readers.
        "baseline_csv_path": path_for_metadata(baseline.sources[0].path)
        if len(baseline.sources) == 1
        else None,
        "baseline_row_count": baseline.unique_row_count,
        "base_sampling_config_path": path_for_metadata(base_sampling_config_path),
        "input_full_configs_csv_path": path_for_metadata(full_configs_csv_path),
        "output_csv_path": path_for_metadata(output_csv_path),
        "requested_extension_count": extend_by,
        "actual_extension_count": actual_extension_count,
        "seed_resolution": {
            "random": strategy_seed_state_to_metadata(seed_states["random"]),
            "distribution_aware": strategy_seed_state_to_metadata(
                seed_states["distribution_aware"]
            ),
        },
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


def strategy_seed_state_to_metadata(seed_state: StrategySeedState) -> dict[str, int | None]:
    """Convert one seed resolution state into JSON-friendly metadata."""

    return {
        "configured_base_seed": seed_state.configured_base_seed,
        "highest_used_seed": seed_state.highest_used_seed,
        "round_1_seed": seed_state.round_1_seed,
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
