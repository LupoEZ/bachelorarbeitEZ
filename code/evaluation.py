"""Evaluation metrics for regression with prediction intervals.

This module provides metric helpers used by the pipeline to evaluate:
- point prediction error (MAPE/MAE)
- uncertainty quality via prediction intervals (coverage, interval width)

TODO:
- Implement Feature-stratified Coverage (FSC) later (see `Bachelorarbeit Obsidian/.../Metriken.md`).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from mapie.metrics import regression_coverage_score
from sklearn.metrics import mean_absolute_percentage_error, mean_absolute_error


@dataclass(frozen=True)
class RegressionMetrics:
    """Summary metrics for a regression run with prediction intervals."""

    coverage: float
    mean_interval_width: float
    median_interval_width: float
    mae: float
    mape: float


def coverage_score(y_true: np.ndarray, y_lower: np.ndarray, y_upper: np.ndarray) -> float:
    """Return the empirical coverage of prediction intervals.

    Coverage is the fraction of samples where `y_true` lies within `[y_lower, y_upper]`.
    """
    y_true = np.asarray(y_true, dtype=float).reshape(-1)
    y_lower = np.asarray(y_lower, dtype=float).reshape(-1)
    y_upper = np.asarray(y_upper, dtype=float).reshape(-1)
    if not (y_true.size == y_lower.size == y_upper.size):
        raise ValueError("y_true, y_lower, y_upper must have the same length")

    # MAPIE rejects +/-inf bounds, but some CP methods (e.g., LCP) can legitimately
    # return unbounded intervals (Inf) for certain inputs.
    if np.isinf(y_lower).any() or np.isinf(y_upper).any():
        if np.isnan(y_true).any() or np.isnan(y_lower).any() or np.isnan(y_upper).any():
            raise ValueError("coverage_score does not support NaN values")
        covered = (y_true >= y_lower) & (y_true <= y_upper)
        return float(np.mean(covered))

    # Delegate to MAPIE to match the supervisor's reference pipeline.
    return float(regression_coverage_score(y_true, y_lower, y_upper))


def mean_interval_width(y_lower: np.ndarray, y_upper: np.ndarray) -> float:
    """Return the mean width of prediction intervals."""

    w = np.asarray(y_upper, dtype=float) - np.asarray(y_lower, dtype=float)
    return float(np.mean(w))


def median_interval_width(y_lower: np.ndarray, y_upper: np.ndarray) -> float:
    """Return the median width of prediction intervals."""

    w = np.asarray(y_upper, dtype=float) - np.asarray(y_lower, dtype=float)
    return float(np.median(w))


def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean absolute error (MAE) of point predictions."""

    return float(mean_absolute_error(y_true=y_true, y_pred=y_pred))


def mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean absolute percentage error (MAPE)."""

    # scikit-learn handles array-like inputs and applies an internal epsilon safeguard.
    return float(mean_absolute_percentage_error(y_true=y_true, y_pred=y_pred))


def regression_metrics(
    *,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_lower: np.ndarray,
    y_upper: np.ndarray,
) -> RegressionMetrics:
    """Compute a standard set of regression + interval metrics."""

    return RegressionMetrics(
        coverage=coverage_score(y_true, y_lower, y_upper),
        mean_interval_width=mean_interval_width(y_lower, y_upper),
        median_interval_width=median_interval_width(y_lower, y_upper),
        mae=mae(y_true, y_pred),
        mape=mape(y_true, y_pred),
    )

