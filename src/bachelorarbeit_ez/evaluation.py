"""Evaluation metrics for regression with prediction intervals.

This module provides small, dependency-light helpers used by the RQ1 pipeline to evaluate
both point predictions and conformal prediction intervals.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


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

    y_true = np.asarray(y_true, dtype=float)
    y_lower = np.asarray(y_lower, dtype=float)
    y_upper = np.asarray(y_upper, dtype=float)
    ok = (y_true >= y_lower) & (y_true <= y_upper)
    return float(np.mean(ok))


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

    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return float(np.mean(np.abs(y_true - y_pred)))


def mape(y_true: np.ndarray, y_pred: np.ndarray, *, eps: float = 1e-9) -> float:
    """Mean absolute percentage error (MAPE) with an epsilon safeguard.

    The epsilon avoids division-by-zero when `y_true` contains zeros.
    """

    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    denom = np.maximum(np.abs(y_true), eps)
    return float(np.mean(np.abs(y_true - y_pred) / denom))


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

