"""Model and splitting utilities for the pipeline.

This module keeps ML-related helpers in one place:
- baseline model factory (Lasso Regression / Random Forest)
- feature/target scaling aligned with the supervisor (Jahns) pipeline
- reproducible train/test splits
- conversion helpers (pandas -> numpy arrays) for sklearn / MAPIE

Scaling (Jahns-compatible):
- Features: `MaxAbsScaler` fitted on the outer training set only
- Target: `TransformedTargetRegressor` with `StandardScaler` around the base model
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from scipy.stats import randint, uniform
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Lasso
from sklearn.metrics import make_scorer, mean_absolute_percentage_error
from sklearn.model_selection import KFold, RandomizedSearchCV, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MaxAbsScaler, PolynomialFeatures, StandardScaler

ModelName = Literal["lasso_regression", "random_forest"]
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
        random_state: Seed for shuffled tuning folds and parameter sampling.
    """

    enabled: bool = False
    n_iter: int = 100
    cv_folds: int = 10
    scoring: Literal["mape"] = "mape"
    random_state: int = 43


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

    Feature scaling is applied outside the estimator via `scale_features_maxabs`
    (Jahns `MaxAbsScaler`). The returned estimator wraps the base model in a
    `TransformedTargetRegressor` so targets are standardized during fitting and
    predictions/intervals are inverse-transformed back to the original scale.

    Note:
        `random_state` is only used by stochastic models (e.g. Random Forest).
    """

    if model == "lasso_regression":
        lasso = Lasso(alpha=0.001, max_iter=100_000)
        base_estimator: Any = Pipeline(
            steps=[
                ("poly", PolynomialFeatures(degree=1)),
                ("model", lasso),
            ]
        )
    elif model == "random_forest":
        base_estimator = RandomForestRegressor(
            n_estimators=200,
            random_state=random_state,
            n_jobs=1,
        )
    else:
        raise ValueError(f"Unknown model: {model}")

    # Match Jahns: standardize y while fitting; emit predictions in original units.
    return TransformedTargetRegressor(
        regressor=base_estimator,
        transformer=StandardScaler(),
    )


def scale_features_maxabs(
    X_train: np.ndarray,
    X_test: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Scale features with `MaxAbsScaler` fitted on the training set only.

    Mirrors Jahns' outer feature scaling: fit on train, transform train and test.
    """

    scaler = MaxAbsScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    return X_train_scaled, X_test_scaled


def _tuning_scoring(scoring: str) -> Any:
    """Translate the project-level scoring label into a sklearn scorer."""

    if scoring == "mape":
        return make_scorer(mean_absolute_percentage_error, greater_is_better=False)
    raise ValueError(f"Unsupported tuning scoring: {scoring}")


def _random_forest_max_features_distribution(n_features: int) -> Any:
    """Mirror the supervisor's RF max_features logic with valid bounds."""

    if n_features <= 2:
        return [1, 2][:n_features]
    return randint(2, n_features)


def _tuning_param_distributions(model: ModelName, *, n_features: int) -> dict[str, Any]:
    """Create the tuning search space, aligned with the supervisor where sensible.

    Parameter names are prefixed with `regressor__` because `make_model` wraps the
    base estimator in `TransformedTargetRegressor`.
    """

    if model == "lasso_regression":
        return {
            "regressor__poly__degree": [1, 2, 3],
            "regressor__model__alpha": uniform(0.0001, 10),
        }
    if model == "random_forest":
        return {
            "regressor__n_estimators": randint(2, 30),
            "regressor__max_features": _random_forest_max_features_distribution(n_features),
        }
    raise ValueError(f"Unknown model: {model}")


def tune_model(
    estimator: Any,
    *,
    model: ModelName,
    X_train: np.ndarray,
    y_train: np.ndarray,
    spec: TuningSpec,
) -> TuningResult:
    """Optionally tune the baseline estimator on the training data only."""

    if not spec.enabled:
        return TuningResult(estimator=estimator, applied=False)

    if len(X_train) < spec.cv_folds:
        raise ValueError(
            f"Tuning requires at least {spec.cv_folds} train samples for "
            f"{spec.cv_folds}-fold CV, got {len(X_train)}."
        )

    param_distributions = _tuning_param_distributions(model, n_features=X_train.shape[1])
    search = RandomizedSearchCV(
        estimator=estimator,
        param_distributions=param_distributions,
        n_iter=spec.n_iter,
        scoring=_tuning_scoring(spec.scoring),
        cv=KFold(n_splits=spec.cv_folds, shuffle=True, random_state=spec.random_state),
        random_state=spec.random_state,
        n_jobs=1,
    )
    search.fit(X_train, y_train)
    return TuningResult(
        estimator=search.best_estimator_,
        applied=True,
        cv_folds=spec.cv_folds,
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

