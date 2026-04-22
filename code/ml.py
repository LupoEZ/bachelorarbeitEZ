"""Model and splitting utilities for the pipeline.

This module keeps ML-related helpers in one place:
- baseline model factory (Lasso Regression / Random Forest)
- reproducible train/test and train/calib/test splits
- conversion helpers (pandas -> numpy arrays) for sklearn / MAPIE
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Lasso
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ModelName = Literal["linear_regression", "random_forest"]


@dataclass(frozen=True)
class SplitSpec:
    """Reproducible split specification for the pipeline.

    Attributes:
        test_size: Fraction of samples used for the test set.
        calib_size: Fraction of total samples used for calibration (split conformal methods).
        random_state: Seed used for shuffling/splitting and (where applicable) models.
    """

    test_size: float = 0.2
    calib_size: float = 0.2  # fraction of total; only used for split-conformal style methods
    random_state: int = 42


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
        lasso = Lasso(alpha=0.001, max_iter=10_000)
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


def split_train_test(df: pd.DataFrame, *, split: SplitSpec) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Reproducibly split a dataframe into train and test sets."""

    train_df, test_df = train_test_split(
        df,
        test_size=split.test_size,
        random_state=split.random_state,
        shuffle=True,
    )
    return train_df.reset_index(drop=True), test_df.reset_index(drop=True)


def split_train_calib_test(
    df: pd.DataFrame, *, split: SplitSpec
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split into train/calib/test with `calib_size` interpreted as fraction of total."""

    if split.test_size <= 0 or split.test_size >= 1:
        raise ValueError("test_size must be in (0,1)")
    if split.calib_size <= 0 or split.calib_size >= 1:
        raise ValueError("calib_size must be in (0,1)")
    if split.test_size + split.calib_size >= 1:
        raise ValueError("test_size + calib_size must be < 1")

    temp_df, test_df = train_test_split(
        df,
        test_size=split.test_size,
        random_state=split.random_state,
        shuffle=True,
    )
    calib_rel = split.calib_size / (1.0 - split.test_size)

    train_df, calib_df = train_test_split(
        temp_df,
        test_size=calib_rel,
        random_state=split.random_state,
        shuffle=True,
    )
    return (
        train_df.reset_index(drop=True),
        calib_df.reset_index(drop=True),
        test_df.reset_index(drop=True),
    )


def as_numpy_xy(df: pd.DataFrame, *, feature_cols: list[str], target_col: str) -> tuple[np.ndarray, np.ndarray]:
    """Convert a processed dataframe into (X, y) numpy arrays for sklearn-style models."""

    X = df[feature_cols].to_numpy()
    y = df[target_col].to_numpy(dtype=float)
    return X, y

