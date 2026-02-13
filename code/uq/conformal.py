"""Conformal prediction helpers (CV+).

This module implements uncertainty quantification (UQ) primitives used by the RQ1 pipeline.

- **CV+** (Cross-Validation+) via MAPIE's `MapieRegressor(method="plus")`
    - See notes: `Bachelorarbeit Obsidian/.../Conformal Prediction Algorithmen.md`
    - Reference implementation (supervisor): `Coding/Masterthesis-Pipeline/conf_pred.py`
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from mapie.conformity_scores import AbsoluteConformityScore, GammaConformityScore
from mapie.regression import MapieRegressor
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
    n_splits: int = 5
    random_state: int = 42
    conformity_score: Literal["absolute", "gamma"] = "absolute"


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
    # Keep a single worker by default to avoid oversubscription in shared environments.
    #
    # TODO(parallelism): make n_jobs configurable (local runs vs. Slurm runs).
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


def conformal_quantile(residuals: np.ndarray, *, alpha: float) -> float:
    """Finite-sample conformal quantile using 'higher' interpolation/method."""
    _validate_alpha(alpha)
    r = np.asarray(residuals, dtype=float)
    r = r[~np.isnan(r)]
    if r.size == 0:
        return float("nan")
    q_level = float(np.ceil((r.size + 1) * (1 - alpha)) / r.size)
    q_level = min(max(q_level, 0.0), 1.0)
    return float(np.quantile(r, q_level, method="higher"))

