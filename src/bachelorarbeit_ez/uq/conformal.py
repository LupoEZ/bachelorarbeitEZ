from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from mapie.regression import MapieRegressor
from sklearn.model_selection import KFold
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler


@dataclass(frozen=True)
class CvPlusSpec:
    alpha: float = 0.1
    n_splits: int = 5
    random_state: int = 42


@dataclass(frozen=True)
class LocalizedKnnSpec:
    alpha: float = 0.1
    n_neighbors: int = 200


def _validate_alpha(alpha: float) -> None:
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
    """CV+ via MAPIE (method='plus') on the training set."""
    _validate_alpha(spec.alpha)

    cv = KFold(n_splits=spec.n_splits, shuffle=True, random_state=spec.random_state)
    # Keep single worker to avoid sandbox issues with process-based parallelism.
    mapie = MapieRegressor(estimator=estimator, method="plus", cv=cv, n_jobs=1)
    mapie.fit(X_train, y_train)
    y_pred, y_pis = mapie.predict(X_test, alpha=spec.alpha)

    # y_pis shape: (n_samples, 2, n_alpha); here n_alpha=1
    y_lower = y_pis[:, 0, 0]
    y_upper = y_pis[:, 1, 0]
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

