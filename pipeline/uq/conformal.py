"""Conformal prediction helpers (CV+).

This module implements uncertainty quantification (UQ) primitives used by the pipeline.

- **CV+** (Cross-Validation+) via MAPIE's `MapieRegressor(method="plus")`
    - See notes: `Bachelorarbeit Obsidian/.../Conformal Prediction Algorithmen.md`
    - Reference implementation (supervisor): `Coding/Masterthesis-Pipeline/conf_pred.py`
- **Split Localized CP** via MAPIE's `MapieRegressor(method="base", cv="split")`
    and `ResidualNormalisedScore`
    - Reference implementation: `Coding/Jahns Arbeit/.../conformal_prediction.py`
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from mapie.conformity_scores import AbsoluteConformityScore, GammaConformityScore, ResidualNormalisedScore
from mapie.regression import MapieRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import KFold


@dataclass(frozen=True)
class CvPlusSpec:
    """Configuration for CV+ prediction intervals.

    Attributes:
        alpha: Miscoverage level (target coverage is approximately 1 - alpha).
        n_splits: Number of CV folds K for CV+.
        random_state: Seed for the CV split shuffling.
        conformity_score: Conformity score to use in MAPIE (matches the supervisor pipeline).
    """

    alpha: float = 0.1
    n_splits: int = 10
    random_state: int = 42
    conformity_score: Literal["absolute", "gamma"] = "absolute"


@dataclass(frozen=True)
class SplitLocalizedSpec:
    """Configuration for split localized conformal prediction.

    Attributes:
        alpha: Miscoverage level (target coverage is approximately 1 - alpha).
        calibration_size: Fraction of the outer training data used by MAPIE for calibration.
        residual_split_size: Fraction of calibration data used to fit the residual model.
        split_random_state: Seed for MAPIE's proper-training/calibration split.
        residual_split_random_state: Seed for the residual-score internal split.
        residual_model_random_state: Seed for the residual Random Forest.
    """

    alpha: float = 0.1
    calibration_size: float = 0.5
    residual_split_size: float = 0.2
    split_random_state: int = 46
    residual_split_random_state: int = 47
    residual_model_random_state: int = 48


def _validate_alpha(alpha: float) -> None:
    """Validate that a miscoverage level alpha is in the open interval (0, 1)."""

    if not (0 < alpha < 1):
        raise ValueError("alpha must be in (0,1)")


def predict_intervals_cv_plus(
    *,
    estimator: Any,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    spec: CvPlusSpec,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute CV+ prediction intervals via MAPIE (method="plus").

    High-level algorithm (see notes in Obsidian):
    - Split the training set into K folds.
    - Train K models, each leaving out one fold.
    - Use out-of-fold residuals as conformity scores.
    - Aggregate across folds to form a prediction interval for each test point.

    Returns:
        (y_pred, y_lower, y_upper) for the test set, where the interval bounds come from MAPIE.
    """
    _validate_alpha(spec.alpha)

    if spec.conformity_score == "gamma":
        conf_score = GammaConformityScore()
    else:
        conf_score = AbsoluteConformityScore()

    cv = KFold(n_splits=spec.n_splits, shuffle=True, random_state=spec.random_state)
    mapie = MapieRegressor(
        estimator=estimator,
        method="plus",
        cv=cv,
        conformity_score=conf_score,
        agg_function="median",
        n_jobs=1,
    )
    mapie.fit(X_train, y_train)
    y_pred, y_interval_bounds = mapie.predict(X_test, alpha=spec.alpha)

    # `y_interval_bounds` has shape (n_samples, 2, n_alpha):
    # - axis 0: test samples
    # - axis 1: [lower, upper]
    # - axis 2: one entry per requested alpha; here we pass a single alpha -> n_alpha == 1
    y_lower = y_interval_bounds[:, 0, 0]
    y_upper = y_interval_bounds[:, 1, 0]
    return y_pred, y_lower, y_upper


def predict_intervals_split_localized(
    *,
    estimator: Any,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    spec: SplitLocalizedSpec,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute adaptive split conformal intervals with a learned residual scale.

    MAPIE first splits the supplied training data into proper-training and
    calibration subsets. `ResidualNormalisedScore` then uses a separate Random
    Forest to estimate the local magnitude of the base model's residuals.

    Returns:
        (y_pred, y_lower, y_upper) for the test set.
    """
    _validate_alpha(spec.alpha)
    if not (0 < spec.calibration_size < 1):
        raise ValueError("calibration_size must be in (0,1)")
    if not (0 < spec.residual_split_size < 1):
        raise ValueError("residual_split_size must be in (0,1)")

    residual_estimator = RandomForestRegressor(random_state=spec.residual_model_random_state, n_jobs=1)
    conformity_score = ResidualNormalisedScore(
        residual_estimator=residual_estimator,
        split_size=spec.residual_split_size,
        random_state=spec.residual_split_random_state,
    )
    mapie = MapieRegressor(
        estimator=estimator,
        method="base",
        cv="split",
        test_size=spec.calibration_size,
        conformity_score=conformity_score,
        agg_function="median",
        n_jobs=1,
        random_state=spec.split_random_state,
    )
    mapie.fit(X_train, y_train)
    y_pred, y_interval_bounds = mapie.predict(X_test, alpha=spec.alpha)
    y_lower = y_interval_bounds[:, 0, 0]
    y_upper = y_interval_bounds[:, 1, 0]
    return y_pred, y_lower, y_upper
