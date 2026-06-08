"""Build retry input files from aggregated measurement metadata.

This utility exists to remove the manual post-processing step after a ladder
experiment aggregation. It reads an `aggregated_measurements.meta.json`, the
original workload configuration JSON, and the original PostgreSQL config CSV.
From the failed run IDs recorded in the metadata, it creates reduced retry
inputs that keep the orchestrator-compatible schema and stable IDs.

Inputs:
- aggregated_measurements.meta.json with failed run lists
- workload-configuration.json in the orchestrator format
- postgresql-configs.csv with a `config_id` column

Outputs:
- postgresql-configs-runs-failed.csv with only affected config IDs
- workload-configuration-runs-failed.json with only affected
  benchmark/ladder/step combinations

How to run:
`python build_retry_configs_from_aggregation.py --meta ... --workload-config ... --postgres-configs ...`
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Set, Tuple


FAILED_RUN_LIST_KEYS: Tuple[str, ...] = (
    "failed_run_ids_missing_summary",
    "failed_run_ids_empty_measurement",
)

DEFAULT_POSTGRES_OUTPUT_NAME = "postgresql-configs-runs-failed.csv"
DEFAULT_WORKLOAD_OUTPUT_NAME = "workload-configuration-runs-failed.json"


@dataclass(frozen=True)
class WorkloadRef:
    """Reference a concrete workload step from the original workload config."""

    benchmark: str
    ladder_id: str
    step_id: str


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for retry file generation."""

    parser = argparse.ArgumentParser(
        description="Build reduced retry input files from aggregated measurement metadata."
    )
    parser.add_argument(
        "--meta",
        type=Path,
        required=True,
        help="Path to aggregated_measurements.meta.json.",
    )
    parser.add_argument(
        "--workload-config",
        type=Path,
        required=True,
        help="Path to the original workload-configuration.json.",
    )
    parser.add_argument(
        "--postgres-configs",
        type=Path,
        required=True,
        help="Path to the original postgresql-configs.csv.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Output directory for the retry files. Defaults to the metadata directory.",
    )
    parser.add_argument(
        "--postgres-output-name",
        default=DEFAULT_POSTGRES_OUTPUT_NAME,
        help=f"Filename for the reduced PostgreSQL config CSV. Default: {DEFAULT_POSTGRES_OUTPUT_NAME}",
    )
    parser.add_argument(
        "--workload-output-name",
        default=DEFAULT_WORKLOAD_OUTPUT_NAME,
        help=f"Filename for the reduced workload JSON. Default: {DEFAULT_WORKLOAD_OUTPUT_NAME}",
    )
    return parser.parse_args()


def _load_json(path: Path) -> Dict[str, Any]:
    """Load a JSON object from disk and validate the top-level type."""

    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected top-level JSON object in {path}")
    return data


def _collect_failed_run_ids(meta: Dict[str, Any]) -> List[str]:
    """Combine and deduplicate failed run IDs from the current metadata schema."""

    combined: List[str] = []
    seen: Set[str] = set()

    for key in FAILED_RUN_LIST_KEYS:
        value = meta.get(key, [])
        if not isinstance(value, list):
            raise TypeError(f"Metadata field {key!r} must be a list")
        for item in value:
            if not isinstance(item, str) or not item:
                raise ValueError(f"Metadata field {key!r} contains an invalid run ID: {item!r}")
            if item not in seen:
                seen.add(item)
                combined.append(item)

    if not combined:
        raise ValueError("No failed run IDs found in metadata")

    return combined


def _index_workload_steps(workload_config: Dict[str, Any]) -> Dict[str, WorkloadRef]:
    """Index workload IDs to their benchmark, ladder, and step references."""

    benchmarks = workload_config.get("benchmarks")
    if not isinstance(benchmarks, dict) or not benchmarks:
        raise ValueError("workload-configuration JSON must define a non-empty 'benchmarks' object")

    index: Dict[str, WorkloadRef] = {}
    for benchmark, benchmark_cfg in benchmarks.items():
        if not isinstance(benchmark_cfg, dict):
            raise TypeError(f"Benchmark config for {benchmark!r} must be an object")

        ladders = benchmark_cfg.get("ladders")
        if not isinstance(ladders, list) or not ladders:
            raise ValueError(f"Benchmark {benchmark!r} must define at least one ladder")

        for ladder_cfg in ladders:
            if not isinstance(ladder_cfg, dict):
                raise TypeError(f"Ladder config in benchmark {benchmark!r} must be an object")

            ladder_id = ladder_cfg.get("id")
            if not isinstance(ladder_id, str) or not ladder_id:
                raise ValueError(f"Benchmark {benchmark!r} contains a ladder without a valid id")

            steps = ladder_cfg.get("steps")
            if not isinstance(steps, list) or not steps:
                raise ValueError(f"Benchmark {benchmark!r} ladder {ladder_id!r} must define at least one step")

            for step_cfg in steps:
                if not isinstance(step_cfg, dict):
                    raise TypeError(
                        f"Benchmark {benchmark!r} ladder {ladder_id!r} contains a non-object step"
                    )

                step_id = step_cfg.get("id")
                if not isinstance(step_id, str) or not step_id:
                    raise ValueError(
                        f"Benchmark {benchmark!r} ladder {ladder_id!r} contains a step without a valid id"
                    )

                workload_id = f"{benchmark}_{ladder_id}_{step_id}"
                if workload_id in index:
                    raise ValueError(f"Duplicate workload ID detected: {workload_id}")

                index[workload_id] = WorkloadRef(
                    benchmark=benchmark,
                    ladder_id=ladder_id,
                    step_id=step_id,
                )

    return index


def _read_postgres_config_rows(csv_path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    """Read PostgreSQL config rows and preserve the original column order."""

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("PostgreSQL config CSV has no header")
        rows = list(reader)

    if "config_id" not in reader.fieldnames:
        raise ValueError("PostgreSQL config CSV must contain a 'config_id' column")

    return list(reader.fieldnames), rows


def _split_run_id(run_id: str) -> Tuple[str, str]:
    """Split a run ID into config ID and workload ID."""

    if "__" not in run_id:
        raise ValueError(f"Invalid run ID without '__' separator: {run_id}")

    config_id, workload_id = run_id.split("__", 1)
    if not config_id or not workload_id:
        raise ValueError(f"Invalid run ID with empty config/workload part: {run_id}")

    return config_id, workload_id


def _resolve_failed_targets(
    failed_run_ids: Sequence[str],
    workload_index: Dict[str, WorkloadRef],
    postgres_rows: Sequence[Dict[str, str]],
) -> Tuple[Set[str], Dict[str, Dict[str, Set[str]]]]:
    """Resolve failed run IDs to config IDs and workload step selections."""

    known_config_ids = {row["config_id"].strip() for row in postgres_rows}
    selected_config_ids: Set[str] = set()
    selected_steps: Dict[str, Dict[str, Set[str]]] = {}

    for run_id in failed_run_ids:
        config_id, workload_id = _split_run_id(run_id)

        if config_id not in known_config_ids:
            raise ValueError(
                "Run ID references an unknown config_id "
                f"{config_id!r}: {run_id}. The metadata file and PostgreSQL config CSV "
                "do not appear to belong to the same experiment."
            )

        workload_ref = workload_index.get(workload_id)
        if workload_ref is None:
            raise ValueError(
                "Run ID references an unknown workload_id "
                f"{workload_id!r}: {run_id}. The metadata file and workload "
                "configuration do not appear to belong to the same experiment."
            )

        selected_config_ids.add(config_id)
        benchmark_steps = selected_steps.setdefault(workload_ref.benchmark, {})
        ladder_steps = benchmark_steps.setdefault(workload_ref.ladder_id, set())
        ladder_steps.add(workload_ref.step_id)

    return selected_config_ids, selected_steps


def _filter_postgres_rows(
    fieldnames: Sequence[str],
    rows: Sequence[Dict[str, str]],
    selected_config_ids: Set[str],
) -> List[Dict[str, str]]:
    """Keep only PostgreSQL config rows referenced by failed runs."""

    filtered_rows = [row for row in rows if row["config_id"].strip() in selected_config_ids]
    if not filtered_rows:
        raise ValueError("Filtering removed all PostgreSQL config rows")

    missing = selected_config_ids.difference({row["config_id"].strip() for row in filtered_rows})
    if missing:
        raise ValueError(f"Some selected config IDs were not written: {sorted(missing)}")

    # The DictWriter uses this exact column order later.
    _ = fieldnames
    return filtered_rows


def _filter_workload_config(
    workload_config: Dict[str, Any],
    selected_steps: Dict[str, Dict[str, Set[str]]],
) -> Dict[str, Any]:
    """Create an orchestrator-compatible workload config containing only failed steps."""

    original_benchmarks = workload_config["benchmarks"]
    filtered_benchmarks: Dict[str, Any] = {}

    for benchmark, benchmark_cfg in original_benchmarks.items():
        if benchmark not in selected_steps:
            continue

        if not isinstance(benchmark_cfg, dict):
            raise TypeError(f"Benchmark config for {benchmark!r} must be an object")

        ladder_selection = selected_steps[benchmark]
        original_ladders = benchmark_cfg.get("ladders")
        if not isinstance(original_ladders, list):
            raise TypeError(f"Benchmark {benchmark!r} must define ladders as a list")

        filtered_ladders: List[Dict[str, Any]] = []
        seen_ladder_ids: Set[str] = set()

        for ladder_cfg in original_ladders:
            if not isinstance(ladder_cfg, dict):
                raise TypeError(f"Ladder config in benchmark {benchmark!r} must be an object")

            ladder_id = ladder_cfg.get("id")
            if ladder_id not in ladder_selection:
                continue

            if not isinstance(ladder_id, str) or not ladder_id:
                raise ValueError(f"Benchmark {benchmark!r} contains a ladder without a valid id")

            selected_step_ids = ladder_selection[ladder_id]
            original_steps = ladder_cfg.get("steps")
            if not isinstance(original_steps, list):
                raise TypeError(f"Benchmark {benchmark!r} ladder {ladder_id!r} must define a steps list")

            filtered_steps = [
                step_cfg
                for step_cfg in original_steps
                if isinstance(step_cfg, dict) and step_cfg.get("id") in selected_step_ids
            ]

            missing_step_ids = selected_step_ids.difference(
                {
                    step_cfg.get("id")
                    for step_cfg in filtered_steps
                    if isinstance(step_cfg.get("id"), str)
                }
            )
            if missing_step_ids:
                raise ValueError(
                    f"Benchmark {benchmark!r} ladder {ladder_id!r} is missing step IDs: {sorted(missing_step_ids)}"
                )

            filtered_ladder = dict(ladder_cfg)
            filtered_ladder["steps"] = filtered_steps
            filtered_ladders.append(filtered_ladder)
            seen_ladder_ids.add(ladder_id)

        missing_ladders = set(ladder_selection).difference(seen_ladder_ids)
        if missing_ladders:
            raise ValueError(f"Benchmark {benchmark!r} is missing ladder IDs: {sorted(missing_ladders)}")

        filtered_benchmark_cfg = dict(benchmark_cfg)
        filtered_benchmark_cfg["ladders"] = filtered_ladders
        filtered_benchmarks[benchmark] = filtered_benchmark_cfg

    missing_benchmarks = set(selected_steps).difference(set(filtered_benchmarks))
    if missing_benchmarks:
        raise ValueError(f"Missing benchmark(s) in workload configuration: {sorted(missing_benchmarks)}")

    return {
        "metadata": workload_config.get("metadata", {}),
        "benchmarks": filtered_benchmarks,
    }


def _write_postgres_csv(path: Path, fieldnames: Sequence[str], rows: Sequence[Dict[str, str]]) -> None:
    """Write the reduced PostgreSQL config CSV."""

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    """Write a pretty-printed JSON file."""

    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def _count_filtered_steps(filtered_workload_config: Dict[str, Any]) -> Tuple[int, int, int]:
    """Return counts for benchmarks, ladders, and steps in the reduced workload config."""

    benchmarks = filtered_workload_config["benchmarks"]
    benchmark_count = len(benchmarks)
    ladder_count = 0
    step_count = 0

    for benchmark_cfg in benchmarks.values():
        ladders = benchmark_cfg["ladders"]
        ladder_count += len(ladders)
        for ladder_cfg in ladders:
            step_count += len(ladder_cfg["steps"])

    return benchmark_count, ladder_count, step_count


def _ensure_output_dir(path: Path) -> Path:
    """Create the output directory if needed and return its absolute path."""

    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def _print_summary(
    failed_run_ids: Sequence[str],
    selected_config_ids: Set[str],
    filtered_workload_config: Dict[str, Any],
    postgres_output_path: Path,
    workload_output_path: Path,
) -> None:
    """Print a compact summary for manual inspection."""

    benchmark_count, ladder_count, step_count = _count_filtered_steps(filtered_workload_config)
    print(f"Failed runs combined: {len(failed_run_ids)}")
    print(f"Selected PostgreSQL config IDs: {len(selected_config_ids)}")
    print(f"Retry benchmarks: {benchmark_count}")
    print(f"Retry ladders: {ladder_count}")
    print(f"Retry steps: {step_count}")
    print(f"Wrote PostgreSQL retry CSV: {postgres_output_path}")
    print(f"Wrote workload retry JSON: {workload_output_path}")


def main() -> None:
    """Build reduced retry inputs from one aggregation metadata file."""

    args = _parse_args()

    meta_path = args.meta.resolve()
    workload_config_path = args.workload_config.resolve()
    postgres_configs_path = args.postgres_configs.resolve()
    output_dir = _ensure_output_dir((args.output_dir or meta_path.parent).resolve())

    meta = _load_json(meta_path)
    workload_config = _load_json(workload_config_path)
    fieldnames, postgres_rows = _read_postgres_config_rows(postgres_configs_path)

    failed_run_ids = _collect_failed_run_ids(meta)
    workload_index = _index_workload_steps(workload_config)
    selected_config_ids, selected_steps = _resolve_failed_targets(
        failed_run_ids=failed_run_ids,
        workload_index=workload_index,
        postgres_rows=postgres_rows,
    )

    filtered_postgres_rows = _filter_postgres_rows(
        fieldnames=fieldnames,
        rows=postgres_rows,
        selected_config_ids=selected_config_ids,
    )
    filtered_workload_config = _filter_workload_config(
        workload_config=workload_config,
        selected_steps=selected_steps,
    )

    postgres_output_path = output_dir / args.postgres_output_name
    workload_output_path = output_dir / args.workload_output_name

    _write_postgres_csv(postgres_output_path, fieldnames, filtered_postgres_rows)
    _write_json(workload_output_path, filtered_workload_config)
    _print_summary(
        failed_run_ids=failed_run_ids,
        selected_config_ids=selected_config_ids,
        filtered_workload_config=filtered_workload_config,
        postgres_output_path=postgres_output_path,
        workload_output_path=workload_output_path,
    )


if __name__ == "__main__":
    main()
