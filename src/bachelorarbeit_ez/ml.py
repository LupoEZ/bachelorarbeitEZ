from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split

ModelName = Literal["linear_regression", "random_forest"]


@dataclass(frozen=True)
class SplitSpec:
    test_size: float = 0.2
    calib_size: float = 0.2  # fraction of total; only used for split-conformal style methods
    random_state: int = 42


def make_model(model: ModelName, *, random_state: int) -> Any:
    if model == "linear_regression":
        return LinearRegression()
    if model == "random_forest":
        return RandomForestRegressor(
            n_estimators=200,
            random_state=random_state,
            # In sandboxed environments, process-based parallelism can fail.
            # Keep default single-worker; users can increase locally if desired.
            n_jobs=1,
        )
    raise ValueError(f"Unknown model: {model}")


def split_train_test(df: pd.DataFrame, *, split: SplitSpec) -> tuple[pd.DataFrame, pd.DataFrame]:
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
    """Split into train/calib/test with calib_size interpreted as fraction of total."""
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
    X = df[feature_cols].to_numpy()
    y = df[target_col].to_numpy(dtype=float)
    return X, y

