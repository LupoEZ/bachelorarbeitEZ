"""Retry orchestrator for explicitly failed or outlier PostgreSQL benchmark runs.

This script is intended to run on the VM (where `sbatch` is available).
It reads exactly one retry source (mutually exclusive):
- `--meta`: aggregated measurement metadata JSON with failed run IDs
- `--retries-txt`: text list of outlier/invalid pairs
  (`<workload_id>__<config_id>:<metric>`), converted to cluster run IDs

Plus:
- the PostgreSQL config CSV (may contain all configs; only referenced IDs are used)
- the original workload-configuration JSON

From these inputs it reconstructs only the concrete retry runs, materializes
their per-run `postgresql.conf` and `oltpbench.xml` files under
`<results-dir-name>/<run_id>/util-generated/`, writes `run_ids.txt`, and can
submit a single Slurm job array.

Important:
- Exactly one of `--meta` / `--retries-txt` must be provided.
- Only the listed run IDs are scheduled.
- No PostgreSQL-config/workload cross-product is generated.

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
class PgConfigSpec:
    """A single PostgreSQL configuration sampled from the CSV."""

    config_id: str
    pg_conf_lines: List[str]


@dataclass(frozen=True)
class WorkloadSpec:
    """A single workload ladder step expanded from the JSON configuration."""

    workload_id: str
    benchmark: str
    ladder_id: str
    step_id: str
    template_file: str
    scalefactor: int
    terminals: int
    weights: List[int]


@dataclass(frozen=True)
class RunSpec:
    """A single run definition combining one workload and one PG config."""

    run_id: str
    config_id: str
    workload_id: str
    benchmark: str
    ladder_id: str
    step_id: str
    template_file: str
    scalefactor: int
    terminals: int
    weights: List[int]
    pg_conf_lines: List[str]


_BOOL_KEYS_TO_PG_PARAMS: Dict[str, str] = {
    "fsync": "fsync",
    "synchronousCommit": "synchronous_commit",
    "fullPageWrites": "full_page_writes",
    "trackActivities": "track_activities",
    "trackCounts": "track_counts",
}

_MEM_KEYS_TO_PG_PARAMS: Dict[str, str] = {
    "sharedBuffers": "shared_buffers",
    "tempBuffers": "temp_buffers",
    "workMem": "work_mem",
}

_XML_PLACEHOLDERS: Dict[str, str] = {
    "__SCALEFACTOR__": "scalefactor",
    "__TERMINALS__": "terminals",
    "__WEIGHTS__": "weights",
}

FAILED_RUN_LIST_KEYS: Tuple[str, ...] = (
    "failed_run_ids_missing_summary",
    "failed_run_ids_empty_measurement",
)


def _utc_now_iso() -> str:
    return _dt.datetime.now(tz=_dt.timezone.utc).replace(microsecond=0).isoformat()


def _boolish_to_on_off(value: str) -> str:
    raw = value.strip().lower()
    if raw in {"1", "true", "t", "yes", "y", "on"}:
        return "on"
    if raw in {"0", "false", "f", "no", "n", "off"}:
        return "off"
    raise ValueError(f"Expected boolish value (0/1, true/false, on/off), got: {value!r}")


def _mb_value_to_pg_string(value: str) -> str:
    raw = value.strip()
    number = float(raw)
    if number.is_integer():
        return f"{int(number)}MB"
    return f"{number}MB"


def _build_pg_conf_lines(row: Dict[str, str]) -> List[str]:
    lines: List[str] = []

    for csv_key, pg_param in _BOOL_KEYS_TO_PG_PARAMS.items():
        if csv_key not in row:
            raise KeyError(f"Missing column in PostgreSQL config CSV: {csv_key}")
        lines.append(f"{pg_param}={_boolish_to_on_off(row[csv_key])}")

    for csv_key, pg_param in _MEM_KEYS_TO_PG_PARAMS.items():
        if csv_key not in row:
            raise KeyError(f"Missing column in PostgreSQL config CSV: {csv_key}")
        lines.append(f"{pg_param}={_mb_value_to_pg_string(row[csv_key])}")

    return lines


def _read_pg_configs(csv_path: Path) -> List[PgConfigSpec]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("PostgreSQL config CSV has no header")

        configs: List[PgConfigSpec] = []
        for idx, row in enumerate(reader, start=2):
            try:
                config_id = row["config_id"].strip()
                if not config_id:
                    raise ValueError("Empty config_id")
                configs.append(
                    PgConfigSpec(
                        config_id=config_id,
                        pg_conf_lines=_build_pg_conf_lines(row),
                    )
                )
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(f"Failed to parse PostgreSQL config row at line {idx}") from exc

    config_ids = [cfg.config_id for cfg in configs]
    duplicates = {cfg_id for cfg_id in config_ids if config_ids.count(cfg_id) > 1}
    if duplicates:
        dup_str = ", ".join(sorted(duplicates))
        raise ValueError(f"Duplicate config_id(s) detected: {dup_str}")

    if not configs:
        raise ValueError("PostgreSQL config CSV is empty; nothing to schedule")

    return configs


def _load_workload_config(config_path: Path) -> Dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict):
        raise ValueError("workload-configuration JSON must contain a top-level object")

    benchmarks = data.get("benchmarks")
    if not isinstance(benchmarks, dict) or not benchmarks:
        raise ValueError("workload-configuration JSON must define at least one benchmark")

    return data


def _require_int(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got: {value!r}")
    return value


def _require_int_list(name: str, value: Any) -> List[int]:
    if not isinstance(value, list) or not value:
        raise TypeError(f"{name} must be a non-empty list of integers")
    out: List[int] = []
    for item in value:
        out.append(_require_int(name, item))
    return out


def _expand_workload_specs(config: Dict[str, Any]) -> List[WorkloadSpec]:
    workload_specs: List[WorkloadSpec] = []

    for benchmark, benchmark_cfg in config["benchmarks"].items():
        if not isinstance(benchmark_cfg, dict):
            raise TypeError(f"Benchmark config for {benchmark!r} must be an object")

        template_file = benchmark_cfg.get("template_file")
        if not isinstance(template_file, str) or not template_file:
            raise ValueError(f"Benchmark {benchmark!r} must define a non-empty template_file")

        ladders = benchmark_cfg.get("ladders")
        if not isinstance(ladders, list) or not ladders:
            raise ValueError(f"Benchmark {benchmark!r} must define at least one ladder")

        for ladder_cfg in ladders:
            if not isinstance(ladder_cfg, dict):
                raise TypeError(f"Ladder config in benchmark {benchmark!r} must be an object")

            ladder_id = ladder_cfg.get("id")
            if not isinstance(ladder_id, str) or not ladder_id:
                raise ValueError(f"Benchmark {benchmark!r} contains a ladder without a valid id")

            baseline = ladder_cfg.get("baseline")
            steps = ladder_cfg.get("steps")
            if not isinstance(baseline, dict):
                raise TypeError(f"Benchmark {benchmark!r} ladder {ladder_id!r} must define a baseline object")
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

                merged: Dict[str, Any] = dict(baseline)
                merged.update({k: v for k, v in step_cfg.items() if k != "id"})

                scalefactor = _require_int(
                    f"{benchmark}.{ladder_id}.{step_id}.scalefactor",
                    merged.get("scalefactor"),
                )
                terminals = _require_int(
                    f"{benchmark}.{ladder_id}.{step_id}.terminals",
                    merged.get("terminals"),
                )
                weights = _require_int_list(
                    f"{benchmark}.{ladder_id}.{step_id}.weights",
                    merged.get("weights"),
                )

                workload_specs.append(
                    WorkloadSpec(
                        workload_id=f"{benchmark}_{ladder_id}_{step_id}",
                        benchmark=benchmark,
                        ladder_id=ladder_id,
                        step_id=step_id,
                        template_file=template_file,
                        scalefactor=scalefactor,
                        terminals=terminals,
                        weights=weights,
                    )
                )

    workload_ids = [spec.workload_id for spec in workload_specs]
    duplicates = {workload_id for workload_id in workload_ids if workload_ids.count(workload_id) > 1}
    if duplicates:
        dup_str = ", ".join(sorted(duplicates))
        raise ValueError(f"Duplicate workload_id(s) detected in workload-configuration JSON: {dup_str}")

    return workload_specs


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Expected top-level JSON object in {path}")
    return data


def _split_run_id(run_id: str) -> Tuple[str, str]:
    if "__" not in run_id:
        raise ValueError(f"Invalid run ID without '__' separator: {run_id}")

    config_id, workload_id = run_id.split("__", 1)
    if not config_id or not workload_id:
        raise ValueError(f"Invalid run ID with empty config/workload part: {run_id}")
    return config_id, workload_id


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

    if not combined:
        raise ValueError("No failed run IDs found in metadata")
    return combined


def _parse_retries_txt_entry(entry: str) -> str:
    """Convert `<workload_id>__<config_id>:<metric>` into a cluster run ID.

    Pipeline outlier/invalid reports list workload first, then config_id.
    Cluster run IDs use the opposite order and keep the logical workload_id
    (no file suffix).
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

    return f"{config_id}__{workload_id}"


def _load_failed_run_ids_from_retries_txt(retries_txt_path: Path) -> List[str]:
    """Load unique cluster run IDs from an outliers/invalid-metrics style retries list."""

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


def _index_pg_configs_by_id(pg_configs: Sequence[PgConfigSpec]) -> Dict[str, PgConfigSpec]:
    return {cfg.config_id: cfg for cfg in pg_configs}


def _index_workloads_by_id(workload_specs: Sequence[WorkloadSpec]) -> Dict[str, WorkloadSpec]:
    return {spec.workload_id: spec for spec in workload_specs}


def _build_retry_run_specs(
    failed_run_ids: Sequence[str],
    pg_configs_by_id: Dict[str, PgConfigSpec],
    workloads_by_id: Dict[str, WorkloadSpec],
) -> List[RunSpec]:
    """Build exactly one run spec per failed run ID."""

    run_specs: List[RunSpec] = []
    for run_id in failed_run_ids:
        config_id, workload_id = _split_run_id(run_id)

        pg_config = pg_configs_by_id.get(config_id)
        if pg_config is None:
            raise ValueError(
                f"Run ID references an unknown config_id {config_id!r}: {run_id}"
            )

        workload_spec = workloads_by_id.get(workload_id)
        if workload_spec is None:
            raise ValueError(
                f"Run ID references an unknown workload_id {workload_id!r}: {run_id}"
            )

        run_specs.append(
            RunSpec(
                run_id=run_id,
                config_id=config_id,
                workload_id=workload_id,
                benchmark=workload_spec.benchmark,
                ladder_id=workload_spec.ladder_id,
                step_id=workload_spec.step_id,
                template_file=workload_spec.template_file,
                scalefactor=workload_spec.scalefactor,
                terminals=workload_spec.terminals,
                weights=workload_spec.weights,
                pg_conf_lines=pg_config.pg_conf_lines,
            )
        )

    return run_specs


def _get_results_root(root: Path, results_dir_name: str) -> Path:
    return root / results_dir_name


def _ensure_run_layout(root: Path, results_dir_name: str, run_id: str) -> Tuple[Path, Path, Path]:
    run_dir = _get_results_root(root, results_dir_name) / run_id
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


def _materialize_pg_conf(root: Path, results_dir_name: str, spec: RunSpec) -> Path:
    _, util_dir, _ = _ensure_run_layout(root, results_dir_name, spec.run_id)
    conf_path = util_dir / "postgresql.conf"
    content = "\n".join(spec.pg_conf_lines) + "\n"
    _write_text_file(conf_path, content)
    return conf_path


def _render_workload_xml(template_content: str, spec: RunSpec) -> str:
    values: Dict[str, str] = {
        "scalefactor": str(spec.scalefactor),
        "terminals": str(spec.terminals),
        "weights": ",".join(str(weight) for weight in spec.weights),
    }

    rendered = template_content
    for placeholder, key in _XML_PLACEHOLDERS.items():
        rendered = rendered.replace(placeholder, values[key])

    missing_placeholders = [placeholder for placeholder in _XML_PLACEHOLDERS if placeholder in rendered]
    if missing_placeholders:
        missing = ", ".join(sorted(missing_placeholders))
        raise ValueError(f"Unresolved XML placeholder(s) remain in rendered template: {missing}")

    return rendered


def _materialize_workload_xml(root: Path, results_dir_name: str, template_dir: Path, spec: RunSpec) -> Path:
    _, util_dir, _ = _ensure_run_layout(root, results_dir_name, spec.run_id)
    xml_path = util_dir / "oltpbench.xml"
    template_path = template_dir / spec.template_file
    if not template_path.is_file():
        raise FileNotFoundError(f"Missing workload XML base template: {template_path}")

    template_content = template_path.read_text(encoding="utf-8")
    rendered_content = _render_workload_xml(template_content, spec)
    _write_text_file(xml_path, rendered_content)
    return xml_path


def _materialize_workload_metadata(root: Path, results_dir_name: str, spec: RunSpec) -> Path:
    _, util_dir, _ = _ensure_run_layout(root, results_dir_name, spec.run_id)
    metadata_path = util_dir / "workload-spec.json"
    metadata = {
        "run_id": spec.run_id,
        "config_id": spec.config_id,
        "workload_id": spec.workload_id,
        "benchmark": spec.benchmark,
        "ladder_id": spec.ladder_id,
        "step_id": spec.step_id,
        "template_file": spec.template_file,
        "scalefactor": spec.scalefactor,
        "terminals": spec.terminals,
        "weights": spec.weights,
    }
    _write_text_file(metadata_path, json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    return metadata_path


def _write_run_ids(root: Path, results_dir_name: str, run_specs: Sequence[RunSpec]) -> Path:
    run_ids_path = _get_results_root(root, results_dir_name) / "run_ids.txt"
    content = "\n".join(rs.run_id for rs in run_specs) + "\n"
    _write_text_file(run_ids_path, content)
    return run_ids_path


def _write_run_plan(
    root: Path,
    results_dir_name: str,
    run_specs: Sequence[RunSpec],
    run_generation_mode: str,
) -> Path:
    plan_path = _get_results_root(root, results_dir_name) / "run_plan.json"
    plan = {
        "created_utc": _utc_now_iso(),
        "run_generation_mode": run_generation_mode,
        "n_runs": len(run_specs),
        "runs": [
            {
                "run_id": spec.run_id,
                "config_id": spec.config_id,
                "workload_id": spec.workload_id,
                "benchmark": spec.benchmark,
                "ladder_id": spec.ladder_id,
                "step_id": spec.step_id,
                "template_file": spec.template_file,
                "scalefactor": spec.scalefactor,
                "terminals": spec.terminals,
                "weights": spec.weights,
            }
            for spec in run_specs
        ],
    }
    _write_text_file(plan_path, json.dumps(plan, indent=2, sort_keys=True) + "\n")
    return plan_path


def _write_array_wrapper(root: Path, results_dir_name: str) -> Path:
    wrapper_path = _get_results_root(root, results_dir_name) / "array_wrapper.sh"
    wrapper = f"""#!/bin/bash
set -euo pipefail

RUN_IDS_FILE="$1"
RUNNER_SCRIPT="$2"
RESULTS_DIR_NAME="{results_dir_name}"

if [[ ! -f "$RUN_IDS_FILE" ]]; then
  echo "ERROR: run_ids file not found: $RUN_IDS_FILE" >&2
  exit 2
fi
if [[ ! -f "$RUNNER_SCRIPT" ]]; then
  echo "ERROR: runner script not found: $RUNNER_SCRIPT" >&2
  exit 2
fi

RUN_ID=$(sed -n "$((SLURM_ARRAY_TASK_ID + 1))p" "$RUN_IDS_FILE")
if [[ -z "${{RUN_ID:-}}" ]]; then
  echo "ERROR: Could not map SLURM_ARRAY_TASK_ID=$SLURM_ARRAY_TASK_ID to a run_id" >&2
  exit 2
fi

echo "=== RUN_ID: $RUN_ID ==="

bash "$RUNNER_SCRIPT" "$RUN_ID" "$RESULTS_DIR_NAME"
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
    results_dir_name: str,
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

    array_logs_dir = _get_results_root(root, results_dir_name) / "array-logs"
    array_logs_dir.mkdir(parents=True, exist_ok=True)

    array_range = f"0-{n-1}%{concurrency}"

    cmd: List[str] = [
        "sbatch",
        f"--array={array_range}",
        f"--output={array_logs_dir}/%A_%a.out",
        f"--error={array_logs_dir}/%A_%a.err",
    ]
    cmd.extend(sbatch_options)
    cmd.extend([str(wrapper_path), str(run_ids_path), str(runner_script)])

    meta: Dict[str, Any] = {
        "created_utc": _utc_now_iso(),
        "root": str(root),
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

    completed = subprocess.run(cmd, check=True, capture_output=True, text=True)
    meta["sbatch_stdout"] = completed.stdout.strip()
    meta["sbatch_stderr"] = completed.stderr.strip()
    meta["job_id"] = _parse_sbatch_job_id(completed.stdout)
    return meta


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate per-run PostgreSQL configs and workload XMLs for explicitly failed runs.",
    )
    default_runner_script = Path(__file__).with_name("retry_runner_script.sh")
    default_configs_csv = Path(__file__).with_name("postgresql-configs.csv")
    default_workload_config = Path(__file__).with_name("workload-configuration.json")
    default_template_dir = Path(__file__).with_name("workload-xml-templates")

    parser.add_argument(
        "--configs-csv",
        type=Path,
        default=default_configs_csv,
        help=f"Path to the original PostgreSQL config CSV for this results root (default: {default_configs_csv})",
    )
    parser.add_argument(
        "--workload-config",
        type=Path,
        default=default_workload_config,
        help=f"Path to the original workload ladder JSON (default: {default_workload_config})",
    )
    parser.add_argument(
        "--meta",
        type=Path,
        default=None,
        help=(
            "Path to aggregated_measurements.meta.json with failed run IDs. "
            "Mutually exclusive with --retries-txt."
        ),
    )
    parser.add_argument(
        "--retries-txt",
        type=Path,
        default=None,
        help=(
            "Path to a retries text file with lines '<workload_id>__<config_id>:<metric>' "
            "(e.g. postgresql_outliers.txt). Mutually exclusive with --meta."
        ),
    )
    parser.add_argument(
        "--template-dir",
        type=Path,
        default=default_template_dir,
        help=f"Directory containing workload XML base templates (default: {default_template_dir})",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(os.environ.get("HOME", ".")) / "postgresql-measurements",
        help="Root directory on the VM where <run_id>/ folders will be created (default: $HOME/postgresql-measurements)",
    )
    parser.add_argument(
        "--results-dir-name",
        default="retry_results",
        help="Name of the directory under --root where retry run folders and array metadata are written (default: retry_results)",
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
        help=f"Path to the retry runner script on the VM. The array wrapper will call: bash <runner> <run_id> <results_dir_name> (default: {default_runner_script})",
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

    pg_configs = _read_pg_configs(args.configs_csv)
    workload_config = _load_workload_config(args.workload_config)
    workload_specs = _expand_workload_specs(workload_config)
    pg_configs_by_id = _index_pg_configs_by_id(pg_configs)
    workloads_by_id = _index_workloads_by_id(workload_specs)
    run_specs = _build_retry_run_specs(
        failed_run_ids=failed_run_ids,
        pg_configs_by_id=pg_configs_by_id,
        workloads_by_id=workloads_by_id,
    )
    sbatch_options = list(args.sbatch_option)
    if args.exclude_node:
        unique_excluded_nodes = sorted({node.strip() for node in args.exclude_node if node.strip()})
        if unique_excluded_nodes:
            sbatch_options.append(f"--exclude={','.join(unique_excluded_nodes)}")

    args.root.mkdir(parents=True, exist_ok=True)

    for spec in run_specs:
        _materialize_pg_conf(args.root, args.results_dir_name, spec)
        _materialize_workload_xml(args.root, args.results_dir_name, args.template_dir, spec)
        _materialize_workload_metadata(args.root, args.results_dir_name, spec)

    run_ids_path = _write_run_ids(args.root, args.results_dir_name, run_specs)
    run_plan_path = _write_run_plan(
        args.root,
        args.results_dir_name,
        run_specs,
        run_generation_mode="explicit_retry_runs",
    )
    wrapper_path = _write_array_wrapper(args.root, args.results_dir_name)

    submit_meta = _submit_array(
        root=args.root,
        results_dir_name=args.results_dir_name,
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
    submit_meta["results_dir_name"] = args.results_dir_name
    submit_meta["n_pg_configs_available"] = len(pg_configs)
    submit_meta["n_workload_variants"] = len(workload_specs)

    submit_meta_path = _get_results_root(args.root, args.results_dir_name) / "submit_meta.json"
    submit_meta_path.write_text(json.dumps(submit_meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"Generated {len(run_specs)} run(s) under: {args.root}")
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
