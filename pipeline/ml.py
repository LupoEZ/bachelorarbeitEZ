"""Model and splitting utilities for the pipeline.

This module keeps ML-related helpers in one place:
- baseline model factory (Lasso Regression / Random Forest)
- reproducible train/test splits
- conversion helpers (pandas -> numpy arrays) for sklearn / MAPIE
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Lasso
from sklearn.metrics import make_scorer, mean_absolute_percentage_error
from sklearn.model_selection import KFold, RandomizedSearchCV, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ModelName = Literal["linear_regression", "random_forest"]
SplitMode = Literal["row_random", "config_id_global"]


@dataclass(frozen=True)
class SplitSpec:
    """Reproducible split specification for the pipeline.

    Attributes:
        test_size: Fraction of samples used for the test set.
        random_state: Seed used for shuffling/splitting and (where applicable) models.
        mode: Split strategy. `row_random` reproduces the previous per-workload row split.
            `config_id_global` defines one global train/test partition over config ids and
            reuses it for all workloads of the same run.
    """

    test_size: float = 0.2
    random_state: int = 42
    mode: SplitMode = "row_random"


@dataclass(frozen=True)
class TuningSpec:
    """Optional Hyperparameter-Tuning configuration for sklearn regressors.

    Attributes:
        enabled: If false, the baseline model is used as-is.
        n_iter: Number of random hyperparameter samples to evaluate.
        cv_folds: Number of folds for the *inner* CV used during tuning.
        scoring: Name of the optimization metric used by RandomizedSearchCV.
    """

    enabled: bool = False
    n_iter: int = 12
    cv_folds: int = 5
    scoring: Literal["mape"] = "mape"


@dataclass(frozen=True)
class TuningResult:
    """Return type for optional model tuning."""

    estimator: Any
    applied: bool
    cv_folds: int | None = None
    n_iter: int | None = None
    best_score: float | None = None
    best_params: dict[str, Any] | None = None


def make_model(model: ModelName, *, random_state: int) -> Any:
    """Create a baseline regressor by name.

    Note:
        `random_state` is only used by stochastic models (e.g. Random Forest).
    """

    if model == "linear_regression":
        # Use Lasso (L1-regularized linear regression) to allow sparse coefficients.
        #
        # TODO(ml/hyperparams): tune `alpha` (and potentially polynomial features) similar to
        # `Coding/Masterthesis-Pipeline/conf_pred.py` ("lin_lasso").
        lasso = Lasso(alpha=0.001, max_iter=100_000)
        return Pipeline(
            steps=[
                ("scaler", StandardScaler()),
                ("model", lasso),
            ]
        )
    if model == "random_forest":
        # TODO(ml/hyperparams): add optional hyperparameter tuning (RandomizedSearchCV) similar to
        # `Coding/Masterthesis-Pipeline/conf_pred.py` (e.g. tune n_estimators/max_features).
        #
        # TODO(parallelism): make n_jobs configurable (e.g. via CLI/env) so local runs can use more
        # workers, while Slurm runs can respect cpus-per-task and avoid oversubscription.
        rf = RandomForestRegressor(
            n_estimators=200,
            random_state=random_state,
            n_jobs=1,
        )
        return Pipeline(
            steps=[
                ("scaler", StandardScaler()),
                ("model", rf),
            ]
        )
    raise ValueError(f"Unknown model: {model}")


def _tuning_scoring(scoring: str) -> Any:
    """Translate the project-level scoring label into a sklearn scorer."""

    if scoring == "mape":
        return make_scorer(mean_absolute_percentage_error, greater_is_better=False)
    raise ValueError(f"Unsupported tuning scoring: {scoring}")


def _random_forest_max_features_candidates(n_features: int) -> list[int]:
    """Build a compact, valid search space for Random Forest `max_features`."""

    candidates = {
        1,
        max(1, n_features // 3),
        max(1, n_features // 2),
        n_features,
    }
    return sorted(c for c in candidates if 1 <= c <= n_features)


def _tuning_param_distributions(model: ModelName, *, n_features: int) -> dict[str, list[Any]]:
    """Create the minimal random-search space for the configured model."""

    if model == "linear_regression":
        return {
            # Search on a log-scale because alpha often matters by orders of magnitude.
            "model__alpha": np.logspace(-4, 1, num=30).tolist(),
        }
    if model == "random_forest":
        return {
            "model__n_estimators": [100, 200, 300, 500],
            "model__max_features": _random_forest_max_features_candidates(n_features),
        }
    raise ValueError(f"Unknown model: {model}")


def tune_model(
    estimator: Any,
    *,
    model: ModelName,
    X_train: np.ndarray,
    y_train: np.ndarray,
    random_state: int,
    spec: TuningSpec,
) -> TuningResult:
    """Optionally tune the baseline estimator on the training data only."""

    if not spec.enabled:
        return TuningResult(estimator=estimator, applied=False)

    if len(X_train) < 4:
        # Keep very small workloads runnable even when tuning was requested.
        return TuningResult(estimator=estimator, applied=False)

    cv_folds = min(spec.cv_folds, len(X_train))
    if cv_folds < 2:
        return TuningResult(estimator=estimator, applied=False)

    param_distributions = _tuning_param_distributions(model, n_features=X_train.shape[1])
    search = RandomizedSearchCV(
        estimator=estimator,
        param_distributions=param_distributions,
        n_iter=spec.n_iter,
        scoring=_tuning_scoring(spec.scoring),
        cv=KFold(n_splits=cv_folds, shuffle=True, random_state=random_state),
        random_state=random_state,
        n_jobs=1,
    )
    search.fit(X_train, y_train)
    return TuningResult(
        estimator=search.best_estimator_,
        applied=True,
        cv_folds=cv_folds,
        n_iter=spec.n_iter,
        best_score=float(search.best_score_),
        best_params=dict(search.best_params_),
    )


def split_train_test(df: pd.DataFrame, *, split: SplitSpec) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Reproducibly split a dataframe into train and test sets."""

    train_df, test_df = train_test_split(
        df,
        test_size=split.test_size,
        random_state=split.random_state,
        shuffle=True,
    )
    return train_df.reset_index(drop=True), test_df.reset_index(drop=True)


def build_global_config_split(
    df: pd.DataFrame,
    *,
    config_col: str,
    split: SplitSpec,
) -> tuple[set[int], set[int]]:
    """Split unique config ids once for a full run and reuse them across workloads."""

    if split.mode != "config_id_global":
        raise ValueError(f"build_global_config_split requires mode='config_id_global', got {split.mode!r}")

    config_ids = [int(x) for x in sorted(pd.unique(df[config_col]))]
    if len(config_ids) < 2:
        raise ValueError("Need at least two distinct config ids for a global config split.")

    train_ids, test_ids = train_test_split(
        config_ids,
        test_size=split.test_size,
        random_state=split.random_state,
        shuffle=True,
    )
    return {int(x) for x in train_ids}, {int(x) for x in test_ids}


def split_train_test_by_config(
    df: pd.DataFrame,
    *,
    config_col: str,
    train_config_ids: set[int],
    test_config_ids: set[int],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply a precomputed global config-id split to one workload dataframe."""

    train_df = df[df[config_col].isin(train_config_ids)].copy()
    test_df = df[df[config_col].isin(test_config_ids)].copy()
    return train_df.reset_index(drop=True), test_df.reset_index(drop=True)

def as_numpy_xy(df: pd.DataFrame, *, feature_cols: list[str], target_col: str) -> tuple[np.ndarray, np.ndarray]:
    """Convert a processed dataframe into (X, y) numpy arrays for sklearn-style models."""

    X = df[feature_cols].to_numpy()
    y = df[target_col].to_numpy(dtype=float)
    return X, y

