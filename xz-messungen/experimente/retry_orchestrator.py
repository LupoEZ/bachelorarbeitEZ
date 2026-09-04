"""Retry orchestrator for explicitly failed or invalid XZ benchmark runs.

This script is intended to run on the VM (where `sbatch` is available).
It reads exactly one retry source (mutually exclusive):
- `--meta`: aggregated measurement metadata JSON with failed/skipped run IDs
- `--retries-txt`: text list of invalid metric pairs
  (`<workload_id>__<config_id>:<metric>`), converted to cluster run IDs

Plus:
- the XZ config CSV (may contain all configs; only referenced IDs are used)
- the original `workloads/` directory

From these inputs it reconstructs only the concrete retry runs, materializes
their per-run artifacts under `<results-dirname>/<run_id>/util-generated/`,
writes `run_ids.txt`, and can submit a single Slurm job array.

Important:
- Exactly one of `--meta` / `--retries-txt` must be provided.
- Only the listed run IDs are scheduled.
- No config/workload cross-product is generated.

Python compatibility: 3.10+
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


@dataclass(frozen=True)
class XzConfigSpec:
    """A single XZ configuration sampled from the CSV."""

    config_id: str
    feature_values: Dict[str, int]
    xz_args: List[str]


@dataclass(frozen=True)
class WorkloadSpec:
    """A single prepared `.tar` workload file discovered below `workloads/`."""

    workload_id: str
    relative_workload_path: str
    source_name: str


@dataclass(frozen=True)
class RunSpec:
    """A single run definition combining one XZ config and one workload."""

    run_id: str
    config_id: str
    workload_id: str
    relative_workload_path: str
    source_name: str
    feature_values: Dict[str, int]
    xz_args: List[str]


_MUTUALLY_EXCLUSIVE_GROUPS: Dict[str, Tuple[str, ...]] = {
    "check": ("checkCrc32", "checkCrc64", "checkSha256", "checkNone"),
    "match_finder": ("mfHc3", "mfHc4", "mfBt2", "mfBt3", "mfBt4"),
    "lc_lp": (
        "Lc4Lp0",
        "Lc1Lp2",
        "Lc1Lp3",
        "Lc1Lp0",
        "Lc1Lp1",
        "Lc3Lp0",
        "Lc3Lp1",
        "Lc2Lp0",
        "Lc2Lp1",
        "Lc2Lp2",
        "Lc0Lp4",
        "Lc0Lp1",
        "Lc0Lp0",
        "Lc0Lp3",
        "Lc0Lp2",
    ),
    "memlimit": ("memlimit4GiB", "memlimit8GiB"),
    "nice": ("nice50", "nice150"),
    "depth": ("depth50", "depth100"),
    "dict": ("dict64KiB", "dict64MiB"),
    "threads": ("threads1", "threads2"),
    "block": ("block1MiB", "block256MiB"),
    "pb": ("pb0", "pb4"),
}

_OPTION_TO_CLI: Dict[str, str] = {
    "checkCrc32": "--check=crc32",
    "checkCrc64": "--check=crc64",
    "checkSha256": "--check=sha256",
    "checkNone": "--check=none",
    "memlimit4GiB": "--memlimit=4GiB",
    "memlimit8GiB": "--memlimit=8GiB",
    "threads1": "--threads=1",
    "threads2": "--threads=2",
    "block1MiB": "--block-size=1MiB",
    "block256MiB": "--block-size=256MiB",
    "deltaDist64": "--delta=dist=64",
    "flushTimeout1500": "--flush-timeout=1500",
}

_LZMA2_MATCH_FINDER: Dict[str, str] = {
    "mfHc3": "mf=hc3",
    "mfHc4": "mf=hc4",
    "mfBt2": "mf=bt2",
    "mfBt3": "mf=bt3",
    "mfBt4": "mf=bt4",
}

_LZMA2_LC_LP: Dict[str, str] = {
    "Lc4Lp0": "lc=4,lp=0",
    "Lc1Lp2": "lc=1,lp=2",
    "Lc1Lp3": "lc=1,lp=3",
    "Lc1Lp0": "lc=1,lp=0",
    "Lc1Lp1": "lc=1,lp=1",
    "Lc3Lp0": "lc=3,lp=0",
    "Lc3Lp1": "lc=3,lp=1",
    "Lc2Lp0": "lc=2,lp=0",
    "Lc2Lp1": "lc=2,lp=1",
    "Lc2Lp2": "lc=2,lp=2",
    "Lc0Lp4": "lc=0,lp=4",
    "Lc0Lp1": "lc=0,lp=1",
    "Lc0Lp0": "lc=0,lp=0",
    "Lc0Lp3": "lc=0,lp=3",
    "Lc0Lp2": "lc=0,lp=2",
}

_LZMA2_MISC: Dict[str, str] = {
    "nice50": "nice=50",
    "nice150": "nice=150",
    "depth50": "depth=50",
    "depth100": "depth=100",
    "dict64KiB": "dict=64KiB",
    "dict64MiB": "dict=64MiB",
    "pb0": "pb=0",
    "pb4": "pb=4",
}

FAILED_RUN_LIST_KEYS: Tuple[str, ...] = ("failed_run_ids_missing_measurement",)

def _utc_now_iso() -> str:
    return _dt.datetime.now(tz=_dt.timezone.utc).replace(microsecond=0).isoformat()


def _parse_binary_cell(value: str) -> int:
    raw = value.strip().lower()
    if raw in {"1", "true", "t", "yes", "y", "on"}:
        return 1
    if raw in {"0", "false", "f", "no", "n", "off"}:
        return 0
    raise ValueError(f"Expected binary-ish value (0/1, true/false, on/off), got: {value!r}")


def _selected_feature(
    row: Dict[str, int],
    group_name: str,
    options: Sequence[str],
) -> str:
    selected = [option for option in options if row.get(option, 0) == 1]
    if len(selected) != 1:
        raise ValueError(
            f"Expected exactly one selected feature in group {group_name!r}, got {selected!r}"
        )
    return selected[0]


def _build_xz_args(feature_values: Dict[str, int]) -> List[str]:
    root_value = feature_values.get("root")
    if root_value != 1:
        raise ValueError(f"Expected root feature to be enabled, got: {root_value!r}")

    selected_check = _selected_feature(feature_values, "check", _MUTUALLY_EXCLUSIVE_GROUPS["check"])
    selected_match_finder = _selected_feature(feature_values, "match_finder", _MUTUALLY_EXCLUSIVE_GROUPS["match_finder"])
    selected_lc_lp = _selected_feature(feature_values, "lc_lp", _MUTUALLY_EXCLUSIVE_GROUPS["lc_lp"])
    selected_memlimit = _selected_feature(feature_values, "memlimit", _MUTUALLY_EXCLUSIVE_GROUPS["memlimit"])
    selected_nice = _selected_feature(feature_values, "nice", _MUTUALLY_EXCLUSIVE_GROUPS["nice"])
    selected_depth = _selected_feature(feature_values, "depth", _MUTUALLY_EXCLUSIVE_GROUPS["depth"])
    selected_dict = _selected_feature(feature_values, "dict", _MUTUALLY_EXCLUSIVE_GROUPS["dict"])
    selected_threads = _selected_feature(feature_values, "threads", _MUTUALLY_EXCLUSIVE_GROUPS["threads"])
    selected_block = _selected_feature(feature_values, "block", _MUTUALLY_EXCLUSIVE_GROUPS["block"])
    selected_pb = _selected_feature(feature_values, "pb", _MUTUALLY_EXCLUSIVE_GROUPS["pb"])

    lzma2_parts = [
        _LZMA2_MATCH_FINDER[selected_match_finder],
        _LZMA2_LC_LP[selected_lc_lp],
        _LZMA2_MISC[selected_nice],
        _LZMA2_MISC[selected_depth],
        _LZMA2_MISC[selected_dict],
        _LZMA2_MISC[selected_pb],
    ]

    args: List[str] = ["-k", "-f"]
    if feature_values.get("deltaDist64", 0) == 1:
        args.append(_OPTION_TO_CLI["deltaDist64"])

    args.append(f"--lzma2={','.join(lzma2_parts)}")
    args.append(_OPTION_TO_CLI[selected_check])
    args.append(_OPTION_TO_CLI[selected_memlimit])
    if feature_values.get("flushTimeout1500", 0) == 1:
        args.append(_OPTION_TO_CLI["flushTimeout1500"])
    args.append(_OPTION_TO_CLI[selected_threads])
    args.append(_OPTION_TO_CLI[selected_block])
    return args


def _read_xz_configs(csv_path: Path) -> List[XzConfigSpec]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("XZ config CSV has no header")

        configs: List[XzConfigSpec] = []
        for idx, row in enumerate(reader, start=2):
            try:
                config_id = row["config_id"].strip()
                if not config_id:
                    raise ValueError("Empty config_id")
                feature_values = {
                    name: _parse_binary_cell(value)
                    for name, value in row.items()
                    if name != "config_id" and value is not None
                }
                configs.append(
                    XzConfigSpec(
                        config_id=config_id,
                        feature_values=feature_values,
                        xz_args=_build_xz_args(feature_values),
                    )
                )
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(f"Failed to parse XZ config row at line {idx}") from exc

    config_ids = [cfg.config_id for cfg in configs]
    duplicates = {cfg_id for cfg_id in config_ids if config_ids.count(cfg_id) > 1}
    if duplicates:
        dup_str = ", ".join(sorted(duplicates))
        raise ValueError(f"Duplicate config_id(s) detected: {dup_str}")

    if not configs:
        raise ValueError("XZ config CSV is empty; nothing to schedule")

    return configs


def _sanitize_workload_id(relative_path: str) -> str:
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "-", relative_path)
    sanitized = sanitized.replace("/", "--")
    return sanitized.strip("-")


def _discover_workload_specs(workloads_dir: Path) -> List[WorkloadSpec]:
    if not workloads_dir.is_dir():
        raise FileNotFoundError(f"Missing workloads directory: {workloads_dir}")

    workload_specs: List[WorkloadSpec] = []
    for path in sorted(workloads_dir.iterdir()):
        if not path.is_file():
            continue
        if path.suffix != ".tar":
            continue
        relative_workload_path = path.relative_to(workloads_dir).as_posix()
        workload_specs.append(
            WorkloadSpec(
                workload_id=_sanitize_workload_id(relative_workload_path),
                relative_workload_path=relative_workload_path,
                source_name=path.name,
            )
        )

    workload_ids = [spec.workload_id for spec in workload_specs]
    duplicates = {workload_id for workload_id in workload_ids if workload_ids.count(workload_id) > 1}
    if duplicates:
        raise ValueError(
            "Duplicate workload_id(s) detected after workload path sanitization: "
            + ", ".join(sorted(duplicates))
        )
    if not workload_specs:
        raise ValueError(f"No workload files found below: {workloads_dir}")

    return workload_specs


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Expected top-level JSON object in {path}")
    return data


def _parse_skipped_run_entry(entry: str) -> str:
    run_id, separator, _reason = entry.partition(":")
    parsed = run_id.strip()
    if not separator or not parsed:
        raise ValueError(f"Invalid skipped run entry; expected '<run_id>: <reason>', got: {entry!r}")
    return parsed


def _load_failed_run_ids_from_meta(meta_path: Path) -> List[str]:
    meta = _load_json(meta_path)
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

    skipped_runs = meta.get("skipped_runs", [])
    if not isinstance(skipped_runs, list):
        raise TypeError("Metadata field 'skipped_runs' must be a list")
    for entry in skipped_runs:
        if not isinstance(entry, str) or not entry:
            raise ValueError(f"Metadata field 'skipped_runs' contains an invalid entry: {entry!r}")
        run_id = _parse_skipped_run_entry(entry)
        if run_id not in seen:
            seen.add(run_id)
            combined.append(run_id)

    if not combined:
        raise ValueError("No failed or skipped run IDs found in metadata")
    return combined


def _parse_retries_txt_entry(entry: str) -> str:
    """Convert `<workload_id>__<config_id>:<metric>` into a cluster run ID.

    Pipeline invalid-metric reports use corpus_variant (no `.tar`) first, then
    config_id. Cluster run IDs use the opposite order and include the `.tar`
    workload file suffix.
    """

    pair_part, separator, _metric = entry.partition(":")
    pair_part = pair_part.strip()
    if not separator or not pair_part:
        raise ValueError(
            "Invalid retries-txt entry; expected '<workload_id>__<config_id>:<metric>', "
            f"got: {entry!r}"
        )

    workload_id, sep, config_id = pair_part.rpartition("__")
    workload_id = workload_id.strip()
    config_id = config_id.strip()
    if not sep or not workload_id or not config_id:
        raise ValueError(
            "Invalid retries-txt entry; expected '<workload_id>__<config_id>:<metric>', "
            f"got: {entry!r}"
        )

    if not workload_id.endswith(".tar"):
        workload_id = f"{workload_id}.tar"
    return f"{config_id}__{workload_id}"


def _load_failed_run_ids_from_retries_txt(retries_txt_path: Path) -> List[str]:
    """Load unique cluster run IDs from an invalid-metrics style retries list."""

    lines = retries_txt_path.read_text(encoding="utf-8").splitlines()
    combined: List[str] = []
    seen: Set[str] = set()

    for line_no, raw_line in enumerate(lines, start=1):
        entry = raw_line.strip()
        if not entry or entry.startswith("#"):
            continue
        try:
            run_id = _parse_retries_txt_entry(entry)
        except ValueError as exc:
            raise ValueError(f"Invalid retries-txt line {line_no}: {entry!r}") from exc
        if run_id not in seen:
            seen.add(run_id)
            combined.append(run_id)

    if not combined:
        raise ValueError(f"No retry run IDs found in {retries_txt_path}")
    return combined


def _resolve_failed_run_ids(*, meta: Optional[Path], retries_txt: Optional[Path]) -> Tuple[List[str], str, Path]:
    """Load failed run IDs from exactly one of the mutually exclusive sources."""

    if meta is not None and retries_txt is not None:
        raise ValueError("Provide exactly one of --meta or --retries-txt, not both")
    if meta is None and retries_txt is None:
        raise ValueError("Provide exactly one of --meta or --retries-txt")

    if meta is not None:
        return _load_failed_run_ids_from_meta(meta), "meta", meta
    assert retries_txt is not None
    return _load_failed_run_ids_from_retries_txt(retries_txt), "retries_txt", retries_txt


def _split_run_id(run_id: str) -> Tuple[str, str]:
    if "__" not in run_id:
        raise ValueError(f"Invalid run ID without '__' separator: {run_id}")

    config_id, workload_id = run_id.split("__", 1)
    if not config_id or not workload_id:
        raise ValueError(f"Invalid run ID with empty config/workload part: {run_id}")
    return config_id, workload_id


def _index_xz_configs_by_id(xz_configs: Sequence[XzConfigSpec]) -> Dict[str, XzConfigSpec]:
    return {cfg.config_id: cfg for cfg in xz_configs}


def _index_workloads_by_id(workload_specs: Sequence[WorkloadSpec]) -> Dict[str, WorkloadSpec]:
    return {spec.workload_id: spec for spec in workload_specs}


def _build_retry_run_specs(
    failed_run_ids: Sequence[str],
    xz_configs_by_id: Dict[str, XzConfigSpec],
    workloads_by_id: Dict[str, WorkloadSpec],
) -> List[RunSpec]:
    """Build exactly one run spec per failed run ID."""

    run_specs: List[RunSpec] = []
    for run_id in failed_run_ids:
        config_id, workload_id = _split_run_id(run_id)

        xz_config = xz_configs_by_id.get(config_id)
        if xz_config is None:
            raise ValueError(f"Run ID references an unknown config_id {config_id!r}: {run_id}")

        workload_spec = workloads_by_id.get(workload_id)
        if workload_spec is None:
            raise ValueError(f"Run ID references an unknown workload_id {workload_id!r}: {run_id}")

        run_specs.append(
            RunSpec(
                run_id=run_id,
                config_id=config_id,
                workload_id=workload_id,
                relative_workload_path=workload_spec.relative_workload_path,
                source_name=workload_spec.source_name,
                feature_values=dict(xz_config.feature_values),
                xz_args=list(xz_config.xz_args),
            )
        )

    return run_specs


def _validate_results_dirname(results_dirname: str) -> str:
    """Accept only a single path segment for the campaign results folder."""

    name = results_dirname.strip()
    if not name:
        raise ValueError("--results-dirname must not be empty")
    if name in {".", ".."}:
        raise ValueError(f"--results-dirname must not be {name!r}")
    if "/" in name or "\\" in name:
        raise ValueError(
            "--results-dirname must be a single directory name without path separators, "
            f"got: {results_dirname!r}"
        )
    return name


def _campaign_results_root(root: Path, results_dirname: str) -> Path:
    return root / results_dirname


def _ensure_run_layout(results_root: Path, run_id: str) -> Tuple[Path, Path, Path]:
    run_dir = results_root / run_id
    util_generated_dir = run_dir / "util-generated"
    results_dir = run_dir / "results"
    logs_dir = run_dir / "logs"

    util_generated_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    return run_dir, util_generated_dir, logs_dir


def _write_text_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _materialize_run_spec(results_root: Path, spec: RunSpec) -> Path:
    _, util_dir, _ = _ensure_run_layout(results_root, spec.run_id)
    run_spec_path = util_dir / "run-spec.json"
    payload = {
        "run_id": spec.run_id,
        "config_id": spec.config_id,
        "workload_id": spec.workload_id,
        "relative_workload_path": spec.relative_workload_path,
        "source_name": spec.source_name,
        "feature_values": spec.feature_values,
        "xz_args": spec.xz_args,
    }
    _write_text_file(run_spec_path, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return run_spec_path


def _materialize_workload_metadata(results_root: Path, spec: RunSpec) -> Path:
    _, util_dir, _ = _ensure_run_layout(results_root, spec.run_id)
    metadata_path = util_dir / "workload-spec.json"
    metadata = {
        "run_id": spec.run_id,
        "config_id": spec.config_id,
        "workload_id": spec.workload_id,
        "relative_workload_path": spec.relative_workload_path,
        "source_name": spec.source_name,
    }
    _write_text_file(metadata_path, json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    return metadata_path


def _materialize_xz_command_preview(results_root: Path, spec: RunSpec) -> Path:
    _, util_dir, _ = _ensure_run_layout(results_root, spec.run_id)
    command_path = util_dir / "xz-command.txt"
    command = "xz " + " ".join(spec.xz_args) + f" workloads/{spec.relative_workload_path}"
    _write_text_file(command_path, command + "\n")
    return command_path


def _write_run_ids(results_root: Path, run_specs: Sequence[RunSpec]) -> Path:
    run_ids_path = results_root / "run_ids.txt"
    content = "\n".join(rs.run_id for rs in run_specs) + "\n"
    _write_text_file(run_ids_path, content)
    return run_ids_path


def _write_run_plan(results_root: Path, run_specs: Sequence[RunSpec], run_generation_mode: str) -> Path:
    plan_path = results_root / "run_plan.json"
    plan = {
        "created_utc": _utc_now_iso(),
        "run_generation_mode": run_generation_mode,
        "n_runs": len(run_specs),
        "runs": [
            {
                "run_id": spec.run_id,
                "config_id": spec.config_id,
                "workload_id": spec.workload_id,
                "relative_workload_path": spec.relative_workload_path,
                "source_name": spec.source_name,
                "xz_args": spec.xz_args,
            }
            for spec in run_specs
        ],
    }
    _write_text_file(plan_path, json.dumps(plan, indent=2, sort_keys=True) + "\n")
    return plan_path


def _write_array_wrapper(results_root: Path) -> Path:
    wrapper_path = results_root / "array_wrapper.sh"
    wrapper = """#!/bin/bash
set -euo pipefail

RUN_IDS_FILE="$1"
RUNNER_SCRIPT="$2"
RESULTS_DIRNAME="$3"

if [[ ! -f "$RUN_IDS_FILE" ]]; then
  echo "ERROR: run_ids file not found: $RUN_IDS_FILE" >&2
  exit 2
fi
if [[ ! -f "$RUNNER_SCRIPT" ]]; then
  echo "ERROR: runner script not found: $RUNNER_SCRIPT" >&2
  exit 2
fi
if [[ -z "${RESULTS_DIRNAME:-}" ]]; then
  echo "ERROR: results dirname argument is empty" >&2
  exit 2
fi

RUN_ID=$(sed -n "$((SLURM_ARRAY_TASK_ID + 1))p" "$RUN_IDS_FILE")
if [[ -z "${RUN_ID:-}" ]]; then
  echo "ERROR: Could not map SLURM_ARRAY_TASK_ID=$SLURM_ARRAY_TASK_ID to a run_id" >&2
  exit 2
fi

echo "=== RUN_ID: $RUN_ID ==="
echo "=== RESULTS_DIRNAME: $RESULTS_DIRNAME ==="

bash "$RUNNER_SCRIPT" "$RUN_ID" "$RESULTS_DIRNAME"
"""
    _write_text_file(wrapper_path, wrapper)
    wrapper_path.chmod(0o755)
    return wrapper_path


def _parse_sbatch_job_id(stdout: str) -> Optional[int]:
    match = re.search(r"Submitted\s+batch\s+job\s+(\d+)", stdout)
    if not match:
        return None
    return int(match.group(1))


def _submit_array(
    *,
    root: Path,
    results_root: Path,
    results_dirname: str,
    run_ids_path: Path,
    wrapper_path: Path,
    runner_script: Path,
    concurrency: int,
    sbatch_options: Sequence[str],
    dry_run: bool,
) -> Dict[str, Any]:
    run_ids = run_ids_path.read_text(encoding="utf-8").splitlines()
    n = len([x for x in run_ids if x.strip()])
    if n <= 0:
        raise ValueError("run_ids.txt is empty; nothing to submit")

    array_logs_dir = results_root / "array-logs"
    array_logs_dir.mkdir(parents=True, exist_ok=True)

    array_range = f"0-{n-1}%{concurrency}"

    cmd: List[str] = [
        "sbatch",
        f"--array={array_range}",
        f"--output={array_logs_dir}/%A_%a.out",
        f"--error={array_logs_dir}/%A_%a.err",
    ]
    cmd.extend(sbatch_options)
    cmd.extend(
        [
            str(wrapper_path),
            str(run_ids_path),
            str(runner_script),
            results_dirname,
        ]
    )

    meta: Dict[str, Any] = {
        "created_utc": _utc_now_iso(),
        "root": str(root),
        "results_dirname": results_dirname,
        "results_root": str(results_root),
        "run_ids_file": str(run_ids_path),
        "array_wrapper": str(wrapper_path),
        "runner_script": str(runner_script),
        "n_runs": n,
        "concurrency": concurrency,
        "sbatch_cmd": cmd,
        "dry_run": dry_run,
    }

    if dry_run:
        return meta

    completed = subprocess.run(cmd, check=False, capture_output=True, text=True)
    meta["sbatch_stdout"] = completed.stdout.strip()
    meta["sbatch_stderr"] = completed.stderr.strip()
    if completed.returncode != 0:
        raise RuntimeError(
            "sbatch failed with exit code "
            f"{completed.returncode}.\n"
            f"stdout: {completed.stdout.strip()}\n"
            f"stderr: {completed.stderr.strip()}\n"
            f"command: {cmd}"
        )
    meta["job_id"] = _parse_sbatch_job_id(completed.stdout)
    return meta


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate per-run XZ run-spec files for explicitly failed runs.",
    )
    default_runner_script = Path(__file__).with_name("retry_runner_script.sh")
    default_configs_csv = Path(__file__).with_name("xz-configs.csv")
    default_workloads_dir = Path(__file__).with_name("workloads")

    parser.add_argument(
        "--configs-csv",
        type=Path,
        default=default_configs_csv,
        help=f"Path to the XZ config CSV subset for this run batch (default: {default_configs_csv})",
    )
    parser.add_argument(
        "--workloads-dir",
        type=Path,
        default=default_workloads_dir,
        help=f"Directory containing prepared .tar workload files (default: {default_workloads_dir})",
    )
    parser.add_argument(
        "--meta",
        type=Path,
        default=None,
        help=(
            "Path to aggregated_measurements.meta.json with failed/skipped run IDs. "
            "Mutually exclusive with --retries-txt."
        ),
    )
    parser.add_argument(
        "--retries-txt",
        type=Path,
        default=None,
        help=(
            "Path to a retries text file with lines '<workload_id>__<config_id>:<metric>' "
            "(e.g. xz_invalid_metrics.txt). Mutually exclusive with --meta."
        ),
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("/home/ez12kyso/testing/xz-measurements"),
        help="Root directory on the VM (workloads stay under root/workloads).",
    )
    parser.add_argument(
        "--results-dirname",
        type=str,
        default="retry_results",
        help=(
            "Campaign results folder name under --root "
            "(default: retry_results). Use distinct names for parallel campaigns."
        ),
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=3,
        help="Slurm job-array concurrency limit (default: 3)",
    )
    parser.add_argument(
        "--runner-script",
        type=Path,
        default=default_runner_script,
        help=f"Path to the retry runner script on the VM. The array wrapper will call: bash <runner> <run_id> <results_dirname> (default: {default_runner_script})",
    )
    parser.add_argument(
        "--sbatch-option",
        action="append",
        default=[],
        help="Extra option forwarded to sbatch (repeatable), e.g. --sbatch-option=--partition=edison5a",
    )
    parser.add_argument(
        "--exclude-node",
        action="append",
        default=[],
        help="Slurm node to exclude from the job array (repeatable), e.g. --exclude-node=edison51",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate files but do not call sbatch.",
    )

    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.concurrency <= 0:
        raise ValueError("--concurrency must be >= 1")

    failed_run_ids, retry_source_kind, retry_source_path = _resolve_failed_run_ids(
        meta=args.meta,
        retries_txt=args.retries_txt,
    )

    results_dirname = _validate_results_dirname(args.results_dirname)
    results_root = _campaign_results_root(args.root, results_dirname)

    xz_configs = _read_xz_configs(args.configs_csv)
    workload_specs = _discover_workload_specs(args.workloads_dir)
    xz_configs_by_id = _index_xz_configs_by_id(xz_configs)
    workloads_by_id = _index_workloads_by_id(workload_specs)
    run_specs = _build_retry_run_specs(
        failed_run_ids=failed_run_ids,
        xz_configs_by_id=xz_configs_by_id,
        workloads_by_id=workloads_by_id,
    )
    sbatch_options = list(args.sbatch_option)
    if args.exclude_node:
        unique_excluded_nodes = sorted({node.strip() for node in args.exclude_node if node.strip()})
        if unique_excluded_nodes:
            sbatch_options.append(f"--exclude={','.join(unique_excluded_nodes)}")

    args.root.mkdir(parents=True, exist_ok=True)
    results_root.mkdir(parents=True, exist_ok=True)

    for spec in run_specs:
        _materialize_run_spec(results_root, spec)
        _materialize_workload_metadata(results_root, spec)
        _materialize_xz_command_preview(results_root, spec)

    run_ids_path = _write_run_ids(results_root, run_specs)
    run_plan_path = _write_run_plan(
        results_root,
        run_specs,
        run_generation_mode="explicit_retry_runs",
    )
    wrapper_path = _write_array_wrapper(results_root)

    submit_meta = _submit_array(
        root=args.root,
        results_root=results_root,
        results_dirname=results_dirname,
        run_ids_path=run_ids_path,
        wrapper_path=wrapper_path,
        runner_script=args.runner_script,
        concurrency=args.concurrency,
        sbatch_options=sbatch_options,
        dry_run=args.dry_run,
    )

    submit_meta["run_generation_mode"] = "explicit_retry_runs"
    submit_meta["retry_source_kind"] = retry_source_kind
    submit_meta["retry_source_path"] = str(retry_source_path)
    submit_meta["n_failed_run_ids"] = len(failed_run_ids)
    submit_meta["n_xz_configs_available"] = len(xz_configs)
    submit_meta["n_workloads"] = len(workload_specs)
    submit_meta["workloads_dir"] = str(args.workloads_dir)

    submit_meta_path = results_root / "submit_meta.json"
    submit_meta_path.write_text(json.dumps(submit_meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"Generated {len(run_specs)} run(s) under: {results_root}")
    print(f"Run IDs: {run_ids_path}")
    print(f"Run plan: {run_plan_path}")
    print(f"Array wrapper: {wrapper_path}")
    if args.dry_run:
        print("Dry-run: sbatch not executed")
    else:
        job_id = submit_meta.get("job_id")
        if job_id is None:
            print(f"Submitted array (job id unknown). sbatch said: {submit_meta.get('sbatch_stdout')}")
        else:
            print(f"Submitted Slurm array job: {job_id}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
