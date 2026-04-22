"""Tests for Guan's Localized Conformal Prediction (LCP) implementation.

These tests are primarily derived from the reference artefact `LCP-main` shipped
with this repo:
- `LCP-main/man/examples/example1.R` (fixed h)
- `LCP-main/man/examples/example2.R` (auto-tuning h)

We validate:
- helper invariants (`id_low`)
- reduction to standard split conformal under constant weights
- a small-instance cross-check against a naive (slow) implementation
- a synthetic 1D simulation sanity check inspired by the reference example
- the auto-tuning heuristic runs end-to-end on a small instance
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

import numpy as np

# Make `BachelorarbeitEZ/code/` importable when tests run from repo root.
CODE_ROOT = Path(__file__).resolve().parents[1]
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

import uq.lcp as uq_lcp
from uq.conformal import conformal_quantile
from uq.lcp import GuanLcp, GuanLcpSpec


def _docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        subprocess.run(["docker", "version"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def _docker_image_exists(tag: str) -> bool:
    try:
        subprocess.run(
            ["docker", "image", "inspect", tag],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception:
        return False


def _docker_mount_path(host_dir: Path) -> str:
    p = host_dir.resolve()
    # For Docker Desktop on Windows, forward-slash paths are accepted (e.g. C:/Users/...).
    if os.name == "nt":
        return p.as_posix()
    return str(p)


def _sim_data_generator_1d_example2(*, sim_name: str, n: int, n0: int, m: int, alpha: float, seed: int) -> dict[str, np.ndarray]:
    """Python analogue of `LCP-main/R/LCPhelpers.R::sim_data_generator_1D_example2`.

    Note:
        This is *not* intended to produce bit-identical random numbers compared to R.
        It matches the distributional structure only.
    """

    rng = np.random.default_rng(seed)

    def noise_generating(x: np.ndarray) -> np.ndarray:
        if sim_name == "1D_setA":
            return np.abs(np.sin(x))
        if sim_name == "1D_setB":
            return np.abs(np.cos(x))
        if sim_name == "1D_setC":
            return np.abs(x)
        if sim_name == "1D_setD":
            return np.ones_like(x)
        raise ValueError(f"Unknown sim_name: {sim_name}")

    x_train = rng.uniform(-2.0, 2.0, size=n)
    s_train = noise_generating(x_train)
    y_train = s_train * rng.normal(size=n)

    x_test = rng.uniform(-2.0, 2.0, size=m)
    x_cal = rng.uniform(-2.0, 2.0, size=n0)
    x_test = np.sort(x_test)

    s_test = noise_generating(x_test)
    s_cal = noise_generating(x_cal)
    y_test = s_test * rng.normal(size=m)
    y_cal = s_cal * rng.normal(size=n0)

    return {
        "x_train": x_train.reshape(-1, 1),
        "y_train": y_train,
        "x_cal": x_cal.reshape(-1, 1),
        "y_cal": y_cal,
        "x_test": x_test.reshape(-1, 1),
        "y_test": y_test,
        "s_test": s_test,
    }


def _naive_lcp_distance_band(
    *,
    V_ext: np.ndarray,
    id_low: np.ndarray,
    q_low: np.ndarray,
    qn: np.ndarray,
    Hnew: np.ndarray,
    HnewT: np.ndarray,
    alpha_miscoverage: float,
) -> np.ndarray:
    """Slow reference implementation for small n (for test verification only)."""

    n = qn.size
    m = Hnew.shape[0]
    Hnew_cum = np.cumsum(Hnew, axis=1)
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
        ttheta = theta[i, :] / denom_new[i]
        ttheta0 = ttheta[:n]
        w_train_to_test = HnewT[:, i]
        normalizers = qn + w_train_to_test
        p1 = (q_low + w_train_to_test) / normalizers
        p2 = q_low / normalizers

        A1 = p1 < ttheta0
        A2 = p2 >= ttheta0
        A3 = ~(A1 | A2)

        alpha_vec = np.zeros(n + 1, dtype=float)
        for k in range(n + 1):
            t = float(ttheta[k])
            id_low_k = int(id_low[k])

            cnt = 0
            for v in p1[A1]:
                if v < t:
                    cnt += 1
            for v in p2[A2]:
                if v < t:
                    cnt += 1
            for v in id_low_train[A3]:
                if int(v) < id_low_k:
                    cnt += 1

            alpha_vec[k] = cnt / (n + 1.0)

        deltas[i] = uq_lcp._alpha_bound(V_ext, alpha_vec, alpha_level=alpha_level)

    return deltas


class TestGuanLcpHelpers(unittest.TestCase):
    def test_id_low_search_with_ties(self) -> None:
        V_ext = np.array([1.0, 1.0, 2.0, 2.0, 5.0, np.inf])
        got = uq_lcp._id_low_search(V_ext)
        expected = np.array([-1, -1, 1, 1, 3, 4], dtype=int)
        np.testing.assert_array_equal(got, expected)


class TestGuanLcpDistance(unittest.TestCase):
    def test_reduces_to_global_conformal_for_constant_weights(self) -> None:
        rng = np.random.default_rng(0)
        n = 40
        m = 10
        alpha = 0.1

        V = np.abs(rng.normal(size=n))
        D = np.zeros((n, n), dtype=float)  # constant localizer weights -> uniform weights
        D_new = np.zeros((m, n), dtype=float)

        spec = GuanLcpSpec(alpha=alpha, h=0.2)
        lcp = GuanLcp(spec=spec).fit(calib_scores=V, calib_distances=D)
        delta = lcp.predict_band(test_distances=D_new)

        # Under constant weights, the LCP band must not depend on the test point.
        self.assertTrue(np.all(delta == delta[0]))
        self.assertTrue(np.isfinite(delta[0]))

        # It should behave like a *global* split-conformal-style quantile; depending on
        # the exact finite-sample convention, it may match the standard conformal
        # quantile or an adjacent order statistic.
        q_global = conformal_quantile(V, alpha=alpha)
        V_sorted = np.sort(V)
        k = int(np.ceil((n + 1) * (1 - alpha))) - 1  # 0-based index
        candidates = {float(V_sorted[k]), float(V_sorted[max(k - 1, 0)])}
        candidates.add(float(q_global))
        self.assertIn(float(delta[0]), candidates)

    def test_small_instance_matches_naive_reference(self) -> None:
        rng = np.random.default_rng(1)
        n = 9
        m = 3
        alpha = 0.2
        h = 0.7

        V = np.abs(rng.normal(size=n))

        # Build a symmetric distance matrix with zeros on the diagonal.
        A = rng.uniform(0.0, 1.0, size=(n, n))
        D = (A + A.T) / 2.0
        np.fill_diagonal(D, 0.0)

        D_new = rng.uniform(0.0, 1.0, size=(m, n))

        order = np.argsort(V, kind="mergesort")
        V_sorted = V[order]
        D_sorted = D[np.ix_(order, order)]
        D_new_sorted = D_new[:, order]

        H = np.exp(-D_sorted / h)
        Qcumsum = np.cumsum(H, axis=1)

        V_ext = np.concatenate([V_sorted, [np.inf]])
        id_low = uq_lcp._id_low_search(V_ext)
        q_low = uq_lcp._q_low_compute(id_low[:-1], Qcumsum)
        qn = Qcumsum[:, -1]

        Hnew = np.exp(-D_new_sorted / h)
        HnewT = Hnew.T

        got = uq_lcp._distance_band(
            V_ext=V_ext,
            id_low=id_low,
            q_low=q_low,
            qn=qn,
            Hnew=Hnew,
            HnewT=HnewT,
            alpha_miscoverage=alpha,
        )
        expected = _naive_lcp_distance_band(
            V_ext=V_ext,
            id_low=id_low,
            q_low=q_low,
            qn=qn,
            Hnew=Hnew,
            HnewT=HnewT,
            alpha_miscoverage=alpha,
        )
        np.testing.assert_allclose(got, expected, rtol=0.0, atol=0.0)

    def test_simulation_example1_fixed_h_reasonable_coverage_and_local_adaptivity(self) -> None:
        # Inspired by: `LCP-main/man/examples/example1.R`
        alpha = 0.05
        spec = GuanLcpSpec(alpha=alpha, h=0.2)

        data = _sim_data_generator_1d_example2(sim_name="1D_setA", n=400, n0=400, m=400, alpha=alpha, seed=2021)
        x_cal = data["x_cal"].reshape(-1)
        x_test = data["x_test"].reshape(-1)
        y_cal = data["y_cal"]
        y_test = data["y_test"]
        s_test = data["s_test"]

        # Distance matrices match the reference example: absolute distance on X.
        D_cal = np.abs(x_cal[:, None] - x_cal[None, :])
        D_new = np.abs(x_test[:, None] - x_cal[None, :])

        eps = np.abs(y_cal)  # reference example uses residuals around mean 0
        lcp = GuanLcp(spec=spec).fit(calib_scores=eps, calib_distances=D_cal)
        delta = lcp.predict_band(test_distances=D_new)

        # Coverage sanity check (should be close to 1 - alpha under i.i.d. sampling).
        coverage = float(np.mean(np.abs(y_test) <= delta))
        self.assertGreaterEqual(coverage, 0.92)

        # Local adaptivity sanity check: intervals should vary with heteroscedastic noise.
        self.assertGreater(float(np.std(delta)), 1e-3)

        # High-noise region should, on average, have larger bands than low-noise region.
        q25, q75 = np.quantile(s_test, [0.25, 0.75])
        low = delta[s_test <= q25].mean()
        high = delta[s_test >= q75].mean()
        self.assertGreater(high, low)


class TestGuanLcpOracleDocker(unittest.TestCase):
    def test_docker_oracle_matches_python_small_instance(self) -> None:
        docker_tag = os.environ.get("LCP_ORACLE_DOCKER_IMAGE", "bachelorarbeit-ez-lcp-oracle:1")
        if not _docker_available():
            self.skipTest("docker is not available")
        if not _docker_image_exists(docker_tag):
            self.skipTest(f"docker image not found: {docker_tag} (build it via BachelorarbeitEZ/lcp_oracle/Dockerfile)")

        rng = np.random.default_rng(42)
        n = 17
        m = 5
        alpha = 0.2
        h = 0.7

        V = np.abs(rng.normal(size=n))

        A = rng.uniform(0.0, 1.0, size=(n, n))
        D = (A + A.T) / 2.0
        np.fill_diagonal(D, 0.0)

        D_new = rng.uniform(0.0, 1.0, size=(m, n))

        spec = GuanLcpSpec(alpha=alpha, h=h)
        lcp = GuanLcp(spec=spec).fit(calib_scores=V, calib_distances=D)
        delta_py = lcp.predict_band(test_distances=D_new)

        with tempfile.TemporaryDirectory(prefix="lcp_oracle_") as tmp:
            tmp_path = Path(tmp)
            v_csv = tmp_path / "V.csv"
            d_csv = tmp_path / "D.csv"
            dnew_csv = tmp_path / "Dnew.csv"
            out_csv = tmp_path / "band_V.csv"

            np.savetxt(v_csv, V.reshape(-1, 1), delimiter=",")
            np.savetxt(d_csv, D, delimiter=",")
            np.savetxt(dnew_csv, D_new, delimiter=",")

            host_mount = _docker_mount_path(tmp_path)

            cmd = [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{host_mount}:/io",
                docker_tag,
                "--v",
                "/io/V.csv",
                "--d",
                "/io/D.csv",
                "--dnew",
                "/io/Dnew.csv",
                "--alpha",
                str(alpha),
                "--h",
                str(h),
                "--out",
                "/io/band_V.csv",
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)

            delta_r = np.loadtxt(out_csv, delimiter=",")
            delta_r = np.asarray(delta_r, dtype=float).reshape(-1)

        self.assertEqual(delta_py.shape, delta_r.shape)
        np.testing.assert_allclose(delta_py, delta_r, rtol=0.0, atol=1e-8)

    def test_docker_oracle_matches_python_example1_style(self) -> None:
        """End-to-end oracle check mirroring `LCP-main/man/examples/example1.R`.

        Notes:
            - We do not rely on R's RNG. Instead, we generate deterministic inputs in Python
              and pass the exact same matrices to the R oracle.
            - The dimensions are scaled down compared to the example to keep the unit test fast.
        """

        docker_tag = os.environ.get("LCP_ORACLE_DOCKER_IMAGE", "bachelorarbeit-ez-lcp-oracle:1")
        if not _docker_available():
            self.skipTest("docker is not available")
        if not _docker_image_exists(docker_tag):
            self.skipTest(f"docker image not found: {docker_tag} (build it via BachelorarbeitEZ/lcp_oracle/Dockerfile)")

        alpha = 0.05
        h = 0.2

        # Scaled-down sizes compared to example1.R (1000/1000/1000) to keep runtime low.
        n0 = 250
        m = 250

        data = _sim_data_generator_1d_example2(sim_name="1D_setA", n=50, n0=n0, m=m, alpha=alpha, seed=2021)
        x_cal = data["x_cal"].reshape(-1)
        x_test = data["x_test"].reshape(-1)
        y_cal = data["y_cal"]

        D_cal = np.abs(x_cal[:, None] - x_cal[None, :])
        D_new = np.abs(x_test[:, None] - x_cal[None, :])

        eps = np.abs(y_cal)

        spec = GuanLcpSpec(alpha=alpha, h=h)
        delta_py = GuanLcp(spec=spec).fit(calib_scores=eps, calib_distances=D_cal).predict_band(test_distances=D_new)

        with tempfile.TemporaryDirectory(prefix="lcp_oracle_example1_") as tmp:
            tmp_path = Path(tmp)
            v_csv = tmp_path / "V.csv"
            d_csv = tmp_path / "D.csv"
            dnew_csv = tmp_path / "Dnew.csv"
            out_csv = tmp_path / "band_V.csv"

            np.savetxt(v_csv, eps.reshape(-1, 1), delimiter=",")
            np.savetxt(d_csv, D_cal, delimiter=",")
            np.savetxt(dnew_csv, D_new, delimiter=",")

            host_mount = _docker_mount_path(tmp_path)

            cmd = [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{host_mount}:/io",
                docker_tag,
                "--v",
                "/io/V.csv",
                "--d",
                "/io/D.csv",
                "--dnew",
                "/io/Dnew.csv",
                "--alpha",
                str(alpha),
                "--h",
                str(h),
                "--out",
                "/io/band_V.csv",
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)

            delta_r = np.loadtxt(out_csv, delimiter=",")
            delta_r = np.asarray(delta_r, dtype=float).reshape(-1)

        self.assertEqual(delta_py.shape, delta_r.shape)
        np.testing.assert_allclose(delta_py, delta_r, rtol=0.0, atol=1e-8)

    def test_auto_tune_distance_h_runs_and_returns_candidate(self) -> None:
        # Inspired by: `LCP-main/man/examples/example2.R`
        alpha = 0.05
        data = _sim_data_generator_1d_example2(sim_name="1D_setA", n=120, n0=120, m=120, alpha=alpha, seed=2021)

        x_train = data["x_train"].reshape(-1)
        y_train = data["y_train"]
        scores = np.abs(y_train)

        Dcv = np.abs(x_train[:, None] - x_train[None, :])
        max0 = float(np.max(Dcv) * 2.0)
        min0 = float(np.quantile(Dcv, 0.01))
        hs = np.exp(np.linspace(np.log(min0), np.log(max0), num=6))

        ret = GuanLcp.auto_tune_distance_h(
            scores=scores,
            distances=Dcv,
            hs=hs,
            n_calib=100,
            alpha=alpha,
            delta=alpha / 2,
            B=1,
            lambda_=1.0,
            random_state=123,
            trace=False,
        )

        h_best = float(ret["h"])
        self.assertTrue(np.isfinite(h_best))
        self.assertIn(h_best, {float(x) for x in hs})


if __name__ == "__main__":
    unittest.main()

