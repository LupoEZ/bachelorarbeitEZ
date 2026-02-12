"""Conformal prediction helpers (CV+ and localized split conformal).

This module implements uncertainty quantification (UQ) primitives used by the RQ1 pipeline:

- **CV+** (Cross-Validation+) via MAPIE's `MapieRegressor(method="plus")`
  - See notes: `Bachelorarbeit Obsidian/.../Conformal Prediction Algorithmen.md`
  - Reference implementation (supervisor): `Coding/Masterthesis-Pipeline/conf_pred.py`

- **Localized conformal** (k-NN, split conformal)
  - Uses calibration residuals and nearest neighbors in feature space to compute a *per test point*
    conformal quantile.

Guan's Localized Conformal Prediction (LCP, distance localizer) lives in `uq/lcp.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from mapie.conformity_scores import AbsoluteConformityScore, GammaConformityScore
from mapie.regression import MapieRegressor
from sklearn.model_selection import KFold
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from uq.lcp import GuanLcpSpec, predict_intervals_guan_lcp_split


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


@dataclass(frozen=True)
class LocalizedKnnSpec:
    """Configuration for localized split conformal using k-NN on calibration residuals.

    Attributes:
        alpha: Miscoverage level (target coverage is approximately 1 - alpha).
        n_neighbors: Number of nearest calibration points used per test point.
    """

    alpha: float = 0.1
    n_neighbors: int = 200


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


def predict_intervals_localized_knn_split(
    *,
    estimator: Any,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_calib: np.ndarray,
    y_calib: np.ndarray,
    X_test: np.ndarray,
    spec: LocalizedKnnSpec,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Localized conformal using k-NN on calibration residuals (split conformal).

    This captures feature-dependent uncertainty by computing a per-test-point quantile
    over residuals of nearest calibration points in feature space.
    """
    _validate_alpha(spec.alpha)

    estimator.fit(X_train, y_train)

    y_cal_pred = estimator.predict(X_calib)
    calib_res = np.abs(y_calib - y_cal_pred)

    scaler = StandardScaler().fit(X_train)
    X_cal_s = scaler.transform(X_calib)
    X_test_s = scaler.transform(X_test)

    k = int(min(spec.n_neighbors, len(X_cal_s)))
    if k < 2:
        raise ValueError("Need at least 2 calibration points for localized conformal.")

    nn = NearestNeighbors(n_neighbors=k).fit(X_cal_s)
    _, indices = nn.kneighbors(X_test_s)

    q = np.empty(len(X_test_s), dtype=float)
    for i in range(len(X_test_s)):
        q[i] = conformal_quantile(calib_res[indices[i]], alpha=spec.alpha)

    y_pred = estimator.predict(X_test)
    y_lower = y_pred - q
    y_upper = y_pred + q
    return y_pred, y_lower, y_upper

