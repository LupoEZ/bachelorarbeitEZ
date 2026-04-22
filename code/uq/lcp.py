"""Guan's Localized Conformal Prediction (LCP) for regression (distance localizer).

This module contains a self-contained Python implementation of the distance-localized
variant of *Localized Conformal Prediction* as introduced by Leying Guan.

Provenance / reference artefact (read-only in this repo):
- `Coding/LCP-main/` (R package + Rcpp/C++)
  - Examples: `LCP-main/man/examples/example1.R` (fixed h) and `example2.R` (auto-tune h)
  - Core C++ logic: `LCP-main/src/LCPcpp.cpp`

Important:
    This is a fresh Python implementation (no code copy/paste). The reference artefact
    is used to validate behavior and to guide test design.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.preprocessing import StandardScaler


@dataclass(frozen=True)
class GuanLcpSpec:
    """Configuration for Guan's Localized Conformal Prediction (LCP), distance localizer.

    Attributes:
        alpha: Miscoverage level (target coverage is approximately 1 - alpha).
        h: Positive bandwidth parameter used in the localizer weights.
    """

    alpha: float = 0.1
    h: float = 0.2


def _validate_alpha(alpha: float) -> None:
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must be in (0,1)")


def _validate_positive(name: str, value: float) -> None:
    if not (value > 0):
        raise ValueError(f"{name} must be > 0")


def _pairwise_euclidean_distances(X: np.ndarray, Y: np.ndarray | None = None) -> np.ndarray:
    """Compute Euclidean distances between rows of X and rows of Y (or X itself)."""

    X = np.asarray(X, dtype=float)
    if X.ndim != 2:
        raise ValueError("X must be a 2D array")

    if Y is None:
        Y = X
    else:
        Y = np.asarray(Y, dtype=float)
        if Y.ndim != 2:
            raise ValueError("Y must be a 2D array")
        if Y.shape[1] != X.shape[1]:
            raise ValueError("X and Y must have the same number of columns (features)")

    X_sq = np.sum(X * X, axis=1, keepdims=True)  # (n, 1)
    Y_sq = np.sum(Y * Y, axis=1, keepdims=True).T  # (1, m)
    dist2 = X_sq + Y_sq - 2.0 * (X @ Y.T)
    dist2 = np.maximum(dist2, 0.0)
    return np.sqrt(dist2)


def _id_low_search(V_sorted_with_inf: np.ndarray) -> np.ndarray:
    """Compute LCP's lower-index vector `id_low` (reference: `LCPcpp.cpp`)."""

    V = np.asarray(V_sorted_with_inf, dtype=float)
    if V.ndim != 1:
        raise ValueError("V must be a 1D array")
    if not np.isinf(V[-1]):
        raise ValueError("V must be extended with +Inf as the last element")

    n = V.size
    id_low = np.full(n, -1, dtype=int)
    it = -1
    for i in range(n):
        while it + 1 < n and V[it + 1] < V[i]:
            it += 1
        id_low[i] = it
    return id_low


def _id_low_search_no_inf(V_sorted: np.ndarray) -> np.ndarray:
    """`id_low` helper for sorted vectors without an `Inf` sentinel."""

    V = np.asarray(V_sorted, dtype=float)
    if V.ndim != 1:
        raise ValueError("V must be a 1D array")

    n = V.size
    id_low = np.full(n, -1, dtype=int)
    it = -1
    for i in range(n):
        while it + 1 < n and V[it + 1] < V[i]:
            it += 1
        id_low[i] = it
    return id_low


def _q_low_compute(id_low: np.ndarray, Qcumsum: np.ndarray) -> np.ndarray:
    """Compute `q_low` from `id_low` and row-wise cumulative sums (reference: `LCPcpp.cpp`)."""

    id_low = np.asarray(id_low, dtype=int)
    Qcumsum = np.asarray(Qcumsum, dtype=float)
    if id_low.ndim != 1:
        raise ValueError("id_low must be a 1D array")
    if Qcumsum.ndim != 2:
        raise ValueError("Qcumsum must be a 2D array")
    if Qcumsum.shape[0] != Qcumsum.shape[1]:
        raise ValueError("Qcumsum must be square (n x n)")
    if id_low.size != Qcumsum.shape[0]:
        raise ValueError("id_low and Qcumsum dimension mismatch")

    q_low = np.zeros(id_low.size, dtype=float)
    for i, j in enumerate(id_low):
        if j >= 0:
            q_low[i] = Qcumsum[i, j]
    return q_low


def _alpha_bound(vs: np.ndarray, alphas: np.ndarray, *, alpha_level: float) -> float:
    """Return the LCP score bound (reference: `LCP-main/R/LCP.R::LCP_alpha`)."""

    vs = np.asarray(vs, dtype=float)
    a = np.asarray(alphas, dtype=float)
    if vs.ndim != 1 or a.ndim != 1:
        raise ValueError("vs and alphas must be 1D arrays")
    if vs.size != a.size:
        raise ValueError("vs and alphas must have the same length")
    if not (0.0 < alpha_level < 1.0):
        raise ValueError("alpha_level must be in (0,1)")

    idx = np.nonzero(a < alpha_level)[0]
    if idx.size == 0:
        return float("inf")
    return float(vs[idx[-1]])


def _distance_band(
    *,
    V_ext: np.ndarray,
    id_low: np.ndarray,
    q_low: np.ndarray,
    qn: np.ndarray,
    Hnew: np.ndarray,
    HnewT: np.ndarray,
    alpha_miscoverage: float,
) -> np.ndarray:
    """Compute LCP bands (delta) for distance-localizer weights."""

    _validate_alpha(alpha_miscoverage)

    V_ext = np.asarray(V_ext, dtype=float)
    id_low = np.asarray(id_low, dtype=int)
    q_low = np.asarray(q_low, dtype=float)
    qn = np.asarray(qn, dtype=float)
    Hnew = np.asarray(Hnew, dtype=float)
    HnewT = np.asarray(HnewT, dtype=float)

    n = qn.size
    if V_ext.shape != (n + 1,):
        raise ValueError("V_ext must have shape (n+1,)")
    if id_low.shape != (n + 1,):
        raise ValueError("id_low must have shape (n+1,)")
    if q_low.shape != (n,):
        raise ValueError("q_low must have shape (n,)")
    if Hnew.ndim != 2 or Hnew.shape[1] != n:
        raise ValueError("Hnew must have shape (m, n)")
    if HnewT.shape != (n, Hnew.shape[0]):
        raise ValueError("HnewT must have shape (n, m)")

    m = Hnew.shape[0]
    Hnew_cum = np.cumsum(Hnew, axis=1)  # (m, n)
    theta = np.zeros((m, n + 1), dtype=float)
    for k in range(n + 1):
        j = int(id_low[k])
        if j >= 0:
            theta[:, k] = Hnew_cum[:, j]

    qn_new = theta[:, n]
    denom_new = qn_new + 1.0

    id_low_train = id_low[:n]
    alpha_level = 1.0 - alpha_miscoverage

    deltas = np.empty(m, dtype=float)
    for i in range(m):
        ttheta = theta[i, :] / denom_new[i]  # (n+1,)
        ttheta0 = ttheta[:n]  # (n,)

        w_train_to_test = HnewT[:, i]
        normalizers = qn + w_train_to_test
        p1 = (q_low + w_train_to_test) / normalizers
        p2 = q_low / normalizers

        A1 = p1 < ttheta0
        A2 = p2 >= ttheta0
        A3 = ~(A1 | A2)

        pA1 = np.sort(p1[A1])
        pA2 = np.sort(p2[A2])
        pA3 = np.sort(id_low_train[A3])

        c1 = np.searchsorted(pA1, ttheta, side="left")
        c2 = np.searchsorted(pA2, ttheta, side="left")
        c3 = np.searchsorted(pA3, id_low, side="left")
        alpha_vec = (c1 + c2 + c3) / (n + 1.0)

        deltas[i] = _alpha_bound(V_ext, alpha_vec, alpha_level=alpha_level)

    return deltas


def _leave_one_out_deltas_distance(
    *, V_sorted: np.ndarray, H: np.ndarray, Qcumsum: np.ndarray, alpha_miscoverage: float
) -> np.ndarray:
    """Leave-one-out LCP deltas (reference idea: `LCPcpp.cpp::LCP_construction_distance_loop`)."""

    _validate_alpha(alpha_miscoverage)

    V_sorted = np.asarray(V_sorted, dtype=float).reshape(-1)
    H = np.asarray(H, dtype=float)
    Qcumsum = np.asarray(Qcumsum, dtype=float)

    n = V_sorted.size
    if H.shape != (n, n) or Qcumsum.shape != (n, n):
        raise ValueError("H and Qcumsum must have shape (n, n)")

    id_low_full = _id_low_search_no_inf(V_sorted)
    q_low_full = _q_low_compute(id_low_full, Qcumsum)

    deltas = np.empty(n, dtype=float)
    for i in range(n):
        n_train = n - 1
        V_ext = np.concatenate([np.delete(V_sorted, i), [np.inf]])

        id_low_i = np.empty(n, dtype=int)
        q_low_i = np.empty(n_train, dtype=float)
        qn_i = np.empty(n_train, dtype=float)
        Hnew = np.empty((1, n_train), dtype=float)
        HnewT = np.empty((n_train, 1), dtype=float)

        for i1 in range(n_train):
            i2 = i1 if i1 < i else i1 + 1

            q_low_i[i1] = q_low_full[i2]
            id_low_i[i1] = id_low_full[i2]

            if i <= id_low_full[i2]:
                q_low_i[i1] -= H[i2, i]
                id_low_i[i1] -= 1

            qn_i[i1] = Qcumsum[i2, n - 1] - H[i2, i]
            Hnew[0, i1] = H[i, i2]
            HnewT[i1, 0] = H[i2, i]

        id_low_i[n - 1] = n_train - 1

        deltas[i] = _distance_band(
            V_ext=V_ext,
            id_low=id_low_i,
            q_low=q_low_i,
            qn=qn_i,
            Hnew=Hnew,
            HnewT=HnewT,
            alpha_miscoverage=alpha_miscoverage,
        )[0]

    return deltas


class GuanLcp:
    """Guan's LCP (distance localizer).

    This class supports two usage patterns:
    1) Low-level: fit from calibration scores + calibration distance matrix, then predict bands from
       test-to-calibration distances.
    2) Split-style: fit an estimator + calibration set and then predict intervals for test points.
    """

    def __init__(self, *, spec: GuanLcpSpec):
        _validate_alpha(spec.alpha)
        _validate_positive("h", spec.h)
        self._spec = spec

        # Low-level fitted state.
        self._is_fit: bool = False
        self._order: np.ndarray | None = None
        self._V_ext: np.ndarray | None = None
        self._id_low: np.ndarray | None = None
        self._q_low: np.ndarray | None = None
        self._qn: np.ndarray | None = None

        # Split-style fitted state.
        self._estimator: Any | None = None
        self._scaler: StandardScaler | None = None
        self._X_cal_s: np.ndarray | None = None

    @property
    def spec(self) -> GuanLcpSpec:
        return self._spec

    def fit(self, *, calib_scores: np.ndarray, calib_distances: np.ndarray) -> "GuanLcp":
        """Fit from calibration scores and a calibration distance matrix."""

        V = np.asarray(calib_scores, dtype=float).reshape(-1)
        D = np.asarray(calib_distances, dtype=float)
        if D.ndim != 2 or D.shape[0] != D.shape[1]:
            raise ValueError("calib_distances must be a square matrix (n x n)")
        if D.shape[0] != V.size:
            raise ValueError("calib_scores and calib_distances dimension mismatch")

        order = np.argsort(V, kind="mergesort")
        V_sorted = V[order]
        D_sorted = D[np.ix_(order, order)]

        H = np.exp(-D_sorted / self._spec.h)
        Qcumsum = np.cumsum(H, axis=1)

        V_ext = np.concatenate([V_sorted, [np.inf]])
        id_low = _id_low_search(V_ext)
        q_low = _q_low_compute(id_low[:-1], Qcumsum)
        qn = Qcumsum[:, -1]

        self._order = order
        self._V_ext = V_ext
        self._id_low = id_low
        self._q_low = q_low
        self._qn = qn
        self._is_fit = True
        return self

    def predict_band(self, *, test_distances: np.ndarray) -> np.ndarray:
        """Predict per-test-point LCP bands from test-to-calibration distances."""

        if not self._is_fit:
            raise RuntimeError("GuanLcp must be fit() before predict_band().")
        assert self._order is not None
        assert self._V_ext is not None
        assert self._id_low is not None
        assert self._q_low is not None
        assert self._qn is not None

        Dnew = np.asarray(test_distances, dtype=float)
        if Dnew.ndim == 1:
            Dnew = Dnew.reshape(1, -1)

        n = self._qn.size
        if Dnew.ndim != 2 or Dnew.shape[1] != n:
            raise ValueError("test_distances must have shape (m, n_calib)")

        # Columns are in original calibration order -> reorder to score-sorted order.
        Dnew_sorted = Dnew[:, self._order]
        Hnew = np.exp(-Dnew_sorted / self._spec.h)
        HnewT = Hnew.T

        return _distance_band(
            V_ext=self._V_ext,
            id_low=self._id_low,
            q_low=self._q_low,
            qn=self._qn,
            Hnew=Hnew,
            HnewT=HnewT,
            alpha_miscoverage=self._spec.alpha,
        )

    def fit_split(
        self,
        *,
        estimator: Any,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_calib: np.ndarray,
        y_calib: np.ndarray,
    ) -> "GuanLcp":
        """Fit in a split-conformal-like workflow (estimator + explicit calibration set)."""

        estimator.fit(X_train, y_train)
        y_cal_pred = estimator.predict(X_calib)
        calib_scores = np.abs(y_calib - y_cal_pred)

        scaler = StandardScaler().fit(X_train)
        X_cal_s = scaler.transform(X_calib)

        D_cal = _pairwise_euclidean_distances(X_cal_s)
        self.fit(calib_scores=calib_scores, calib_distances=D_cal)

        self._estimator = estimator
        self._scaler = scaler
        self._X_cal_s = X_cal_s
        return self

    def predict_intervals(self, *, X_test: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Predict (y_pred, y_lower, y_upper) for test points after `fit_split`."""

        if self._estimator is None or self._scaler is None or self._X_cal_s is None:
            raise RuntimeError("GuanLcp must be fit_split() before predict_intervals().")

        X_test_s = self._scaler.transform(X_test)
        D_new = _pairwise_euclidean_distances(X_test_s, self._X_cal_s)
        delta = self.predict_band(test_distances=D_new)

        y_pred = self._estimator.predict(X_test)
        return y_pred, y_pred - delta, y_pred + delta

    @staticmethod
    def auto_tune_distance_h(
        *,
        scores: np.ndarray,
        distances: np.ndarray,
        hs: np.ndarray,
        n_calib: int,
        alpha: float,
        delta: float,
        B: int = 5,
        lambda_: float = 1.0,
        random_state: int = 0,
        trace: bool = False,
    ) -> dict[str, Any]:
        """Auto-tune `h` (reference: `LCP-main/R/LCP.R::autoTune_distance`)."""

        _validate_alpha(alpha)
        if not (delta >= 0.0):
            raise ValueError("delta must be >= 0")
        if B < 1:
            raise ValueError("B must be >= 1")

        V0 = np.asarray(scores, dtype=float).reshape(-1)
        D0 = np.asarray(distances, dtype=float)
        hs = np.asarray(hs, dtype=float).reshape(-1)
        if hs.size < 2:
            raise ValueError("hs must contain at least 2 candidates")
        if np.any(hs <= 0):
            raise ValueError("hs must be strictly positive")
        if D0.ndim != 2 or D0.shape[0] != D0.shape[1]:
            raise ValueError("distances must be a square matrix (n x n)")
        if D0.shape[0] != V0.size:
            raise ValueError("scores and distances dimension mismatch")

        n0 = V0.size
        J = hs.size
        n1 = int(min(n0, n_calib + 1))
        B1 = 1 if n1 >= (2.0 / 3.0) * n0 else B

        order = np.argsort(V0, kind="mergesort")
        V = V0[order]
        D = D0[np.ix_(order, order)]

        thr = float(np.max(V))
        rng = np.random.default_rng(random_state)

        C1_probs = np.zeros((B1, J), dtype=float)
        C1_means = np.zeros((B1, J), dtype=float)

        if trace:
            print("### estimate means ###")

        for b in range(B1):
            if trace:
                print(b + 1)
            I = rng.choice(n0, size=n1, replace=False)
            I.sort()
            Vb = V[I]
            Db = D[np.ix_(I, I)]

            for j, h in enumerate(hs):
                H = np.exp(-Db / h)
                Qcumsumb = np.cumsum(H, axis=1)
                tmp = _leave_one_out_deltas_distance(
                    V_sorted=Vb, H=H, Qcumsum=Qcumsumb, alpha_miscoverage=alpha
                )

                C1_probs[b, j] = float(np.mean(tmp > thr))
                finite = tmp[tmp <= thr]
                C1_means[b, j] = float(np.mean(finite)) if finite.size else float("inf")

        sds = np.zeros(J, dtype=float)

        if lambda_ > 0:
            if trace:
                print("### standard deviation estimation ###")

            C2 = np.full((n0, B, J), np.inf, dtype=float)

            for b in range(B):
                if trace:
                    print(b + 1)
                I = rng.choice(n0, size=n_calib, replace=True)
                I.sort()

                Vb = V[I]
                Db = D[np.ix_(I, I)]
                Dnew = D[:, I]

                V_ext = np.concatenate([Vb, [np.inf]])
                id_low = _id_low_search(V_ext)

                for j, h in enumerate(hs):
                    H = np.exp(-Db / h)
                    Hnew = np.exp(-Dnew / h)
                    HnewT = Hnew.T
                    Qcumsumb = np.cumsum(H, axis=1)
                    q_low = _q_low_compute(id_low[:-1], Qcumsumb)
                    qn = Qcumsumb[:, -1]
                    tmp = _distance_band(
                        V_ext=V_ext,
                        id_low=id_low,
                        q_low=q_low,
                        qn=qn,
                        Hnew=Hnew,
                        HnewT=HnewT,
                        alpha_miscoverage=alpha,
                    )
                    C2[:, b, j] = tmp

            for j in range(J):
                mu = np.zeros(n0, dtype=float)
                varphi = np.full((n0, B), np.inf, dtype=float)
                for i in range(n0):
                    tmp = C2[i, :, j]
                    finite = tmp[tmp <= thr]
                    if finite.size:
                        mu[i] = float(np.mean(finite))
                    for b in range(B):
                        if np.isfinite(tmp[b]):
                            varphi[i, b] = (tmp[b] - mu[i]) ** 2

                finite_var = varphi[np.isfinite(varphi)]
                sds[j] = float(np.sqrt(np.mean(finite_var))) if finite_var.size else 0.0

        probs = np.mean(C1_probs, axis=0)
        means = np.mean(C1_means, axis=0)
        penalized = means + lambda_ * sds

        Ts = np.column_stack([hs, probs, penalized])

        ok = np.nonzero(probs <= delta)[0]
        if ok.size == 0:
            h_best = float("nan")
        else:
            idx_best = ok[np.argmin(penalized[ok])]
            h_best = float(hs[idx_best])

        return {
            "h": h_best,
            "Ts": Ts,
            "intermediates": {
                "probs": probs,
                "means": means,
                "sds": sds,
            },
        }


def predict_intervals_guan_lcp_split(
    *,
    estimator: Any,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_calib: np.ndarray,
    y_calib: np.ndarray,
    X_test: np.ndarray,
    spec: GuanLcpSpec,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convenience wrapper that returns intervals in one call."""

    return (
        GuanLcp(spec=spec)
        .fit_split(estimator=estimator, X_train=X_train, y_train=y_train, X_calib=X_calib, y_calib=y_calib)
        .predict_intervals(X_test=X_test)
    )

