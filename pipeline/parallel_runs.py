"""Helpers for coarse-grained parallel execution of pipeline run combinations.

This module isolates the process-safe worker logic used by `orchestration.ipynb`.
Each worker handles exactly one shared-training run combination:
- one system
- one target column
- one model
- multiple CP methods evaluated sequentially

Inputs:
- processed dataset CSV path
- metadata JSON path
- serialized run parameters

Outputs:
- the regular step-4 artefacts written by `pipeline.run_pipeline(...)`
- a compact run record that can be collected into `run_manifest.csv`
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from ml import SplitSpec, TuningSpec
from pipeline import RunSpec, load_processed, run_pipeline
from uq.conformal import CvPlusSpec, SplitLocalizedSpec


@dataclass(frozen=True)
class ParallelRunTask:
    """Serializable description of one coarse-grained pipeline run."""

    system: str
    processed_csv: str
    metadata_json: str
    target_col: str
    model: str
    cp_methods: tuple[str, ...]
    model_out_dir: str
    alpha: float
    model_random_state: int
    split_test_size: float
    split_random_state: int
    split_mode: str
    cv_plus_n_splits: int
    cv_plus_random_state: int
    split_localized_calibration_size: float
    split_localized_residual_split_size: float
    split_localized_split_random_state: int
    split_localized_residual_split_random_state: int
    split_localized_residual_model_random_state: int
    tuning_enabled: bool
    tuning_n_iter: int
    tuning_cv_folds: int
    tuning_scoring: str
    tuning_random_state: int


def run_parallel_task(task: ParallelRunTask) -> list[dict[str, Any]]:
    """Execute one shared-training task and return one record per CP method."""

    processed_csv = Path(task.processed_csv)
    metadata_json = Path(task.metadata_json)
    model_out_dir = Path(task.model_out_dir)

    df, meta = load_processed(processed_csv=processed_csv, metadata_json=metadata_json)
    spec = RunSpec(
        system=task.system,
        target_col=task.target_col,
        alpha=task.alpha,
        model_random_state=task.model_random_state,
        split=SplitSpec(
            test_size=task.split_test_size,
            random_state=task.split_random_state,
            mode=task.split_mode,
        ),
        cv_plus=CvPlusSpec(
            alpha=task.alpha,
            n_splits=task.cv_plus_n_splits,
            random_state=task.cv_plus_random_state,
        ),
        split_localized=SplitLocalizedSpec(
            alpha=task.alpha,
            calibration_size=task.split_localized_calibration_size,
            residual_split_size=task.split_localized_residual_split_size,
            split_random_state=task.split_localized_split_random_state,
            residual_split_random_state=task.split_localized_residual_split_random_state,
            residual_model_random_state=task.split_localized_residual_model_random_state,
        ),
        tuning=TuningSpec(
            enabled=task.tuning_enabled,
            n_iter=task.tuning_n_iter,
            cv_folds=task.tuning_cv_folds,
            scoring=task.tuning_scoring,
            random_state=task.tuning_random_state,
        ),
    )

    predictions_by_method = run_pipeline(
        df=df,
        meta=meta,
        model=task.model,
        cp_methods=task.cp_methods,
        spec=spec,
        model_out_dir=model_out_dir,
    )

    return [
        {
            "system": task.system,
            "target_col": task.target_col,
            "model": task.model,
            "cp_method": cp_method,
            "run_dir": str(model_out_dir / cp_method),
            "processed_csv": str(processed_csv),
            "metadata_json": str(metadata_json),
            "n_prediction_rows": int(len(predictions_by_method[cp_method])),
            "task": asdict(task),
        }
        for cp_method in task.cp_methods
    ]
