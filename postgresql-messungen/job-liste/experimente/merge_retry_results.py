"""Merge retry run folders into a fresh results root for re-aggregation.

This helper script keeps the existing aggregation workflow unchanged. It takes
an original Slurm results directory, a retry results directory, and the
`aggregated_measurements.meta.json` from the original aggregation. Based on the
failed run IDs recorded in the metadata, it creates a new merged results root
where failed runs from the base directory are replaced by their retry versions.

Inputs:
- base results root like `results_1870112`
- retry results root like `results_1870112_retries`
- aggregated_measurements.meta.json from the base aggregation

Output:
- a new merged results root like `results_1870112_merged`

How to run:
`python merge_retry_results.py --base-results ... --retry-results ... --meta ...`
"""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Sequence, Set, Tuple


FAILED_RUN_LIST_KEYS: Tuple[str, ...] = (
    "failed_run_ids_missing_summary",
    "failed_run_ids_empty_measurement",
)


@dataclass(frozen=True)
class MergeSummary:
    """Summarize what the merge operation did."""

    failed_runs_requested: int
    retries_replaced: int
    retries_missing: int
    base_runs_missing: int
    output_dir: Path


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for retry result merging."""

    parser = argparse.ArgumentParser(
        description="Merge retry result folders into a fresh results root for re-aggregation."
    )
    parser.add_argument(
        "--base-results",
        type=Path,
        required=True,
        help="Path to the original results root, e.g. results_1870112.",
    )
    parser.add_argument(
        "--retry-results",
        type=Path,
        required=True,
        help="Path to the retry results root, e.g. results_1870112_retries.",
    )
    parser.add_argument(
        "--meta",
        type=Path,
        required=True,
        help="Path to aggregated_measurements.meta.json from the base aggregation.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Path for the merged results root. Defaults to <base-results>_merged beside the base directory.",
    )
    parser.add_argument(
        "--overwrite-output",
        action="store_true",
        help="Delete an existing output directory before creating the merged results root.",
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
    """Collect failed run IDs from the current aggregation metadata schema."""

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


def _require_directory(path: Path, label: str) -> Path:
    """Validate that the path exists and is a directory."""

    resolved = path.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise ValueError(f"{label} not found or not a directory: {resolved}")
    return resolved


def _default_output_dir(base_results: Path) -> Path:
    """Build the default merged output directory beside the base directory."""

    return base_results.with_name(f"{base_results.name}_merged")


def _prepare_output_dir(output_dir: Path, overwrite_output: bool) -> Path:
    """Ensure the output directory can be created safely."""

    resolved = output_dir.resolve()
    if resolved.exists():
        if not overwrite_output:
            raise ValueError(
                f"Output directory already exists: {resolved}. Use --overwrite-output to replace it."
            )
        shutil.rmtree(resolved)
    return resolved


def _copy_base_results(base_results: Path, output_dir: Path) -> None:
    """Create the merged results root by copying the base results tree."""

    shutil.copytree(base_results, output_dir)


def _replace_failed_runs(
    failed_run_ids: Sequence[str],
    base_results: Path,
    retry_results: Path,
    output_dir: Path,
) -> MergeSummary:
    """Replace failed run directories in the copied output tree with retry runs."""

    retries_replaced = 0
    retries_missing = 0
    base_runs_missing = 0

    for run_id in failed_run_ids:
        base_run_dir = base_results / run_id
        retry_run_dir = retry_results / run_id
        merged_run_dir = output_dir / run_id

        if not base_run_dir.exists() or not base_run_dir.is_dir():
            base_runs_missing += 1
            continue

        if not retry_run_dir.exists() or not retry_run_dir.is_dir():
            retries_missing += 1
            continue

        if merged_run_dir.exists():
            shutil.rmtree(merged_run_dir)
        shutil.copytree(retry_run_dir, merged_run_dir)
        retries_replaced += 1

    return MergeSummary(
        failed_runs_requested=len(failed_run_ids),
        retries_replaced=retries_replaced,
        retries_missing=retries_missing,
        base_runs_missing=base_runs_missing,
        output_dir=output_dir,
    )


def _print_summary(summary: MergeSummary) -> None:
    """Print a compact merge summary for manual inspection."""

    print(f"Failed runs requested: {summary.failed_runs_requested}")
    print(f"Retry runs replaced: {summary.retries_replaced}")
    print(f"Retry runs missing: {summary.retries_missing}")
    print(f"Base runs missing: {summary.base_runs_missing}")
    print(f"Merged results root: {summary.output_dir}")


def main() -> None:
    """Merge retry results into a new results root."""

    args = _parse_args()

    base_results = _require_directory(args.base_results, "Base results root")
    retry_results = _require_directory(args.retry_results, "Retry results root")
    meta_path = args.meta.resolve()
    if not meta_path.exists() or not meta_path.is_file():
        raise ValueError(f"Metadata file not found: {meta_path}")

    output_dir = _prepare_output_dir(
        args.output_dir if args.output_dir is not None else _default_output_dir(base_results),
        overwrite_output=args.overwrite_output,
    )

    meta = _load_json(meta_path)
    failed_run_ids = _collect_failed_run_ids(meta)

    _copy_base_results(base_results, output_dir)
    summary = _replace_failed_runs(
        failed_run_ids=failed_run_ids,
        base_results=base_results,
        retry_results=retry_results,
        output_dir=output_dir,
    )
    _print_summary(summary)


if __name__ == "__main__":
    main()
