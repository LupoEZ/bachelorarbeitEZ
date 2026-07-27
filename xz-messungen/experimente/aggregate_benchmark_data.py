#!/usr/bin/env python3
"""Aggregate per-run XZ measurement outputs into one CSV.

This script reads one `measurement.json` per run plus the corresponding energy
measurement directory and writes one aggregated CSV row per successful run.

Inputs:
- A results root directory, e.g. `.../results_1902575`
  containing per-run folders like: `<config_id>__<workload_id>/`

Outputs:
- `Coding/Experiment-Daten/xz/aggregationen/am_<JOBID>/aggregated_measurements.csv`
- `Coding/Experiment-Daten/xz/aggregationen/am_<JOBID>/aggregated_measurements.meta.json`

Energy:
- Uses the Java process window `[java_start_epoch, java_end_epoch]` from
  `parameter.txt`
- Integrates active power (W) over time via trapezoidal rule -> Joule

Python: 3.10+
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


_RUN_ID_RE = re.compile(r"^(?P<config_id>[^_]+)__(?P<workload_id>.+)$")
_SLURM_RESULTS_DIR_RE = re.compile(r"^results_(?P<suffix>.+)$")


@dataclass(frozen=True)
class RunPaths:
    run_id: str
    config_id: str
    workload_id: str
    run_dir: Path
    measurement_path: Path
    energy_root: Path


def _utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _extract_slurm_id_from_results_root(results_root: Path) -> str:
    """Extract the numeric Slurm ID from names like results_1872335_merged."""

    match = _SLURM_RESULTS_DIR_RE.match(results_root.name)
    if not match:
        raise ValueError(
            "Could not extract slurm id from results root. "
            "Expected directory name like 'results_1867853' or "
            f"'results_1867853_merged', got: {results_root.name}"
        )

    suffix = match.group("suffix")
    slurm_id_match = re.match(r"^(?P<slurm_id>\d+)(?:_.+)?$", suffix)
    if not slurm_id_match:
        raise ValueError(
            "Could not extract numeric slurm id from results root. "
            "Expected a name starting with 'results_<digits>', got: "
            f"{results_root.name}"
        )
    return slurm_id_match.group("slurm_id")


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}, got: {type(data).__name__}")
    return data


def _discover_runs(results_root: Path) -> List[RunPaths]:
    runs: List[RunPaths] = []

    for child in sorted(results_root.iterdir()):
        if not child.is_dir():
            continue
        match = _RUN_ID_RE.match(child.name)
        if not match:
            continue

        run_id = child.name
        config_id = match.group("config_id")
        workload_id = match.group("workload_id")

        measurement_path = child / "results" / "measurement.json"
        energy_root = child / "results" / "energy"

        runs.append(
            RunPaths(
                run_id=run_id,
                config_id=config_id,
                workload_id=workload_id,
                run_dir=child,
                measurement_path=measurement_path,
                energy_root=energy_root,
            )
        )

    return runs


def _find_latest_subdir(parent: Path) -> Path:
    subdirs = [p for p in parent.iterdir() if p.is_dir()]
    if not subdirs:
        raise RuntimeError(f"Expected at least 1 subdir in {parent}, found none")

    try:
        return max(subdirs, key=lambda p: float(p.name))
    except ValueError:
        # Fall back to modification time if directory names are not numeric timestamps.
        return max(subdirs, key=lambda p: (p.stat().st_mtime, p.name))


def _parse_parameter_meta_json(parameter_txt: Path) -> Dict[str, Any]:
    """Extract meta_json from energy parameter.txt.

    Observed format:
    - several lines, one includes 'meta_json:{...}'

    Returns the parsed JSON object.
    """

    text = parameter_txt.read_text(encoding="utf-8", errors="replace")
    marker = "meta_json:"
    idx = text.find(marker)
    if idx < 0:
        raise RuntimeError(f"Could not find '{marker}' in {parameter_txt}")

    json_str = text[idx + len(marker) :].strip()
    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to parse meta_json in {parameter_txt}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"meta_json is not an object in {parameter_txt}")
    return data


def _read_energy_samples(path: Path) -> List[Tuple[float, float]]:
    """Read (t, val) samples from energy_measurements.csv.

    The file has an unnamed first column in the observed output.
    We parse columns by header names and ignore unknown columns.
    """

    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise RuntimeError(f"Energy CSV has no header: {path}")

        # Normalize: headers may contain leading/trailing whitespace.
        fieldnames = [h.strip() if h is not None else "" for h in reader.fieldnames]
        # DictReader uses original fieldnames; map them to stripped names.
        original_to_stripped = {orig: stripped for orig, stripped in zip(reader.fieldnames, fieldnames)}

        # Find the actual keys representing t and val.
        t_key = None
        val_key = None
        for orig, stripped in original_to_stripped.items():
            if stripped == "t":
                t_key = orig
            elif stripped == "val":
                val_key = orig

        if t_key is None or val_key is None:
            raise RuntimeError(
                f"Energy CSV missing required columns 't'/'val' in {path}. Found: {fieldnames}"
            )

        samples: List[Tuple[float, float]] = []
        for row in reader:
            t_raw = (row.get(t_key) or "").strip()
            v_raw = (row.get(val_key) or "").strip()
            if not t_raw or not v_raw:
                continue
            try:
                t = float(t_raw)
                v = float(v_raw)
            except ValueError:
                continue
            if not math.isfinite(t) or not math.isfinite(v):
                continue
            samples.append((t, v))

    samples.sort(key=lambda x: x[0])
    return samples


def _human_sort_key(value: Any) -> Tuple[int, Any]:
    if value in (None, ""):
        return (1, "")

    text = str(value)
    try:
        return (0, int(text))
    except ValueError:
        return (0, text)


def _to_finite_float(value: Any) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"Value is not finite: {value!r}")
    return number


def _integrate_trapezoid(samples: List[Tuple[float, float]]) -> float:
    """Compute trapezoidal integral over samples (t seconds, v watts) -> joules."""

    if len(samples) < 2:
        return 0.0

    energy_j = 0.0
    for (t0, p0), (t1, p1) in zip(samples, samples[1:]):
        dt = t1 - t0
        if not math.isfinite(dt) or dt <= 0:
            continue
        energy_j += 0.5 * (p0 + p1) * dt
    return energy_j


def _read_config_feature_order(configs_csv: Path) -> List[str]:
    with configs_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"Config CSV has no header: {configs_csv}")
        return [field for field in reader.fieldnames if field != "config_id"]


def _strip_tar_suffix(workload_id: str) -> str:
    return workload_id[:-4] if workload_id.endswith(".tar") else workload_id


def _derive_corpus_name(corpus_variant: str) -> str:
    if corpus_variant.startswith("sil"):
        return "silesia"
    if corpus_variant.startswith("can"):
        return "canterbury"
    if corpus_variant.startswith("ew8"):
        return "enwik8"
    raise ValueError(f"Could not derive corpus_name from corpus_variant: {corpus_variant}")


def _derive_workload_ladder(corpus_variant: str) -> str:
    if corpus_variant.startswith("sil_lofo"):
        return "sil_lofo"
    if corpus_variant.startswith("sil_loco"):
        return "sil_loco"
    if corpus_variant.startswith("can_lodo"):
        return "can_lodo"
    if corpus_variant.startswith("ew8"):
        return "ew8"
    if corpus_variant == "sil":
        return "sil_base"
    if corpus_variant == "can":
        return "can_base"
    raise ValueError(f"Could not derive workload_ladder from corpus_variant: {corpus_variant}")


def _ew8_variant_rank(corpus_variant: str) -> Tuple[int, int]:
    if corpus_variant == "ew8":
        return (0, 100)
    match = re.match(r"^ew8_p(?P<pct>\d{3})$", corpus_variant)
    if not match:
        return (1, -1)
    return (0, int(match.group("pct")))


def _workload_group_rank(workload_ladder: str) -> int:
    order = {
        "sil_lofo": 0,
        "sil_loco": 1,
        "can_lodo": 2,
        "ew8": 3,
        "sil_base": 4,
        "can_base": 5,
    }
    return order.get(workload_ladder, 99)


def _row_sort_key(row: Dict[str, Any]) -> Tuple[int, int, Any]:
    config_id = int(str(row["config_id"]))
    workload_ladder = str(row["workload_ladder"])
    corpus_variant = str(row["corpus_variant"])

    if workload_ladder == "ew8":
        ew8_group, ew8_pct = _ew8_variant_rank(corpus_variant)
        return (config_id, _workload_group_rank(workload_ladder), (ew8_group, -ew8_pct))

    return (config_id, _workload_group_rank(workload_ladder), corpus_variant)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Aggregate XZ measurement outputs into one CSV table (one row per run)."
    )
    parser.add_argument(
        "--results-root",
        required=True,
        type=Path,
        help="Path to a results_<JOBID> directory containing per-run folders.",
    )
    parser.add_argument(
        "--out-csv",
        type=Path,
        default=None,
        help="Output CSV path. Default: Coding/Experiment-Daten/xz/aggregationen/am_<JOBID>/aggregated_measurements.csv",
    )
    parser.add_argument(
        "--out-meta",
        type=Path,
        default=None,
        help="Output meta JSON path. Default: Coding/Experiment-Daten/xz/aggregationen/am_<JOBID>/aggregated_measurements.meta.json",
    )
    parser.add_argument(
        "--configs-csv",
        type=Path,
        default=Path(__file__).with_name("xz-configs-10.csv"),
        help="Path to the XZ config CSV whose header defines feature column order.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail fast on missing/invalid run artifacts (default: skip broken runs with warnings).",
    )

    args = parser.parse_args(argv)

    results_root: Path = args.results_root
    if not results_root.exists() or not results_root.is_dir():
        raise FileNotFoundError(f"Results root not found or not a directory: {results_root}")

    slurm_id = _extract_slurm_id_from_results_root(results_root)
    feature_columns = _read_config_feature_order(args.configs_csv)

    # Resolve Coding/ from .../Coding/BachelorarbeitEZ/xz-messungen/experimente/<this-file>
    coding_root = Path(__file__).resolve().parents[3]
    default_output_dir = coding_root / "Experiment-Daten" / "xz" / "aggregationen" / f"am_{slurm_id}"
    out_csv = args.out_csv or (default_output_dir / "aggregated_measurements.csv")
    out_meta = args.out_meta or (default_output_dir / "aggregated_measurements.meta.json")

    runs = _discover_runs(results_root)
    if not runs:
        raise RuntimeError(f"No run directories found under: {results_root}")

    columns = [
        "run_id",
        "corpus_name",
        "corpus_variant",
        "config_id",
        "workload_ladder",
        "input_size_bytes",
        "output_size_bytes",
        "compression_ratio",
        "time_s",
        "energy_total_joule",
    ] + feature_columns

    rows: List[Dict[str, Any]] = []
    skipped: List[str] = []
    failed_runs_missing_measurement: List[str] = []

    for run in runs:
        try:
            if not run.measurement_path.exists():
                failed_runs_missing_measurement.append(run.run_id)
                if args.strict:
                    raise FileNotFoundError(f"Missing measurement.json: {run.measurement_path}")
                continue

            measurement = _read_json(run.measurement_path)

            energy_session = _find_latest_subdir(run.energy_root)
            parameter_txt = energy_session / "parameter.txt"
            energy_csv = energy_session / "energy_measurements.csv"
            meta = _parse_parameter_meta_json(parameter_txt)

            java_start = float(meta["func_meta"]["java_start_epoch"])
            java_end = float(meta["func_meta"]["java_end_epoch"])
            if not (math.isfinite(java_start) and math.isfinite(java_end) and java_end > java_start):
                raise RuntimeError(
                    f"Invalid java window in {parameter_txt}: start={java_start!r}, end={java_end!r}"
                )

            samples_all = _read_energy_samples(energy_csv)
            samples_win = [(t, v) for (t, v) in samples_all if java_start <= t <= java_end]
            energy_j = _integrate_trapezoid(samples_win)

            corpus_variant = _strip_tar_suffix(str(measurement.get("workload_id") or run.workload_id))
            corpus_name = _derive_corpus_name(corpus_variant)
            workload_ladder = _derive_workload_ladder(corpus_variant)

            input_size_bytes = int(measurement["input_size_bytes"])
            output_size_bytes = int(measurement["output_size_bytes"])
            compression_ratio = float(output_size_bytes) / float(input_size_bytes)
            time_value = _to_finite_float(measurement["time"]["user_seconds"])
            feature_values = measurement.get("feature_values")
            if not isinstance(feature_values, dict):
                raise ValueError(f"Missing or invalid feature_values in {run.measurement_path}")

            row: Dict[str, Any] = {
                "run_id": str(measurement.get("run_id") or run.run_id),
                "corpus_name": corpus_name,
                "corpus_variant": corpus_variant,
                "config_id": str(measurement.get("config_id") or run.config_id),
                "workload_ladder": workload_ladder,
                "input_size_bytes": input_size_bytes,
                "output_size_bytes": output_size_bytes,
                "compression_ratio": compression_ratio,
                "time_s": time_value,
                "energy_total_joule": energy_j,
            }
            for feature_name in feature_columns:
                row[feature_name] = feature_values.get(feature_name, "")

            rows.append(row)
        except Exception as exc:  # noqa: BLE001
            if args.strict:
                raise
            skipped.append(f"{run.run_id}: {exc}")

    if not rows:
        raise RuntimeError("No rows produced (all runs failed or were skipped).")

    rows.sort(key=_row_sort_key)

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in columns})

    unique_config_ids = sorted({str(row["config_id"]) for row in rows}, key=int)
    unique_corpus_variants = sorted({str(row["corpus_variant"]) for row in rows})

    meta_out: Dict[str, Any] = {
        "created_utc": _utc_now_iso(),
        "results_root": str(results_root),
        "configs_csv": str(args.configs_csv),
        "n_runs_discovered": len(runs),
        "n_rows_written": len(rows),
        "n_unique_config_ids": len(unique_config_ids),
        "n_unique_corpus_variants": len(unique_corpus_variants),
        "failed_run_ids_missing_measurement": failed_runs_missing_measurement,
        "skipped_runs": skipped,
        "columns": columns,
        "sorted_by": [
            "config_id asc",
            "workload_ladder order: sil_lofo, sil_loco, can_lodo, ew8",
            "corpus_variant (alphabetical except ew8 linear 100 -> 10)",
        ],
        "energy": {
            "integration": "trapezoid",
            "output_energy_unit": "J",
            "time_window": "[java_start_epoch, java_end_epoch]",
        },
    }

    out_meta.parent.mkdir(parents=True, exist_ok=True)
    out_meta.write_text(json.dumps(meta_out, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    print(f"Wrote CSV:  {out_csv}")
    print(f"Wrote meta: {out_meta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
