# LCPexperiments (Upstream: `Coding/LCPexperiments-main/`) — What it is and why we have it

This document explains what the repository `Coding/LCPexperiments-main/` contains and how it relates to the LCP algorithm artifact (`Coding/LCP-main/`).

Scope note: This is a read-only, repo-inspection-based description (no execution). Statements are based on observed files in the workspace.

## 1) What this repo is

`LCPexperiments-main` is an **R package + runnable scripts** that aim to reproduce the **numerical experiments** from the paper:

- “Localized Conformal Prediction: A Generalized Inference Framework for Conformal Prediction” (arXiv:2106.08460)

It is **not** the core LCP implementation. Instead, it depends on the core LCP package:

- Core algorithm artifact: `Coding/LCP-main/` (R package with an Rcpp/C++ kernel)
- Experiments artifact: `Coding/LCPexperiments-main/` (scripts, datasets, and wrappers to compare methods)

Observed in `DESCRIPTION`: `Imports: ... LCP, torch, torchvision, XRPython`.

## 2) High-level contents

Top-level structure (observed):

- `README.md`: short run instructions for synthetic + UCI experiments.
- `DESCRIPTION`, `NAMESPACE`, `R/`: R package metadata and exported functions.
- `synthetic_example1.R`, `synthetic_example2.R`: CLI-oriented scripts to run repeated simulations and save `.rds` results.
- `simulation_*.R`: scripts to run experiments on several real datasets (UCI-style).
- `datasets/`: a mix of included datasets and download instructions for datasets that cannot be redistributed.
- `synthetic_results/`, `UCI_results/`: stored result artifacts (`*.rds`) and intermediate model outputs (as described in the README).
- `example_intro.Rmd` (+ rendered `example_intro.nb.html`): a worked “intro” notebook showing CP/CQR/LCP variants.

## 3) What the package exports (public API)

Observed in `NAMESPACE`:

- `LCPcompare(...)`
- `LCPcompare0(...)`
- `sim_data_generator_1D_example1(...)`
- `sim_data_generator_1D_example2(...)`

### 3.1 `LCPcompare` and `LCPcompare0`

These are wrappers that **train a regression model**, construct different conformal prediction intervals, and compare them.

Observed labels in code:

- `CR`: classical residual-based conformal (global) around a point prediction
- `LCR`: localized version of residual-based conformal (uses `LCP::LCPmodule` with `type="distance"`)
- `CQR`: conformalized quantile regression (built from predicted lower/upper quantiles)
- `LCQR`: localized variant using LCP on a quantile-regression-based score

The `LCPcompare` function returns coverage/length summaries and stores prediction interval bands.
The `LCPcompare0` function is a smaller baseline wrapper (fewer constructions) and additionally evaluates a grid over `h` values (observed outputs `coverages0`, `lens0`, `hs`).

Important: these wrappers rely heavily on **R torch** (`torch`, `torchvision`) and **XRPython** for NN training and gradient/Jacobian computation.

### 3.2 Default localizer construction

In `LCPcompare*`, LCP is called via `LCPmodule$new(..., type="distance")`.
The code constructs distance/localizer matrices via a helper `LCPdefault_distance(...)` (called with tangent/orthogonal directions computed from gradients/Jacobians).

Implication: the experiments implement a specific *paper-motivated* notion of “locality” (not only raw Euclidean distance in feature space), using model gradients.

## 4) Runnable scripts (“how to run”)

### 4.1 Synthetic experiments

Observed in `README.md` and scripts:

- `Rscript synthetic_example1.R X`
- `Rscript synthetic_example2.R X`

Where `X` is one of: `1D_setA`, `1D_setB`, `1D_setC`, `1D_setD`.

Each script:
- sets a seed (`set.seed(2021)`)
- runs multiple iterations (`iterations = 20`)
- generates simulated data via the exported generators
- calls `LCPcompare0` (example1) or `LCPcompare` (example2)
- writes results to `synthetic_results/*.rds`

### 4.2 Real-data experiments (UCI-style)

Observed in `README.md`:

- `Rscript simulation_CASP.R`
- `Rscript simulation_Concrete.R`
- `Rscript simulation_facebook.R`
- `Rscript simulation_facebook2.R`

These scripts:
- load a dataset from `datasets/` (some files are included, others must be downloaded)
- repeatedly resample train/calibration/test splits
- run `LCPcompare` and save an aggregated `.rds` file under `UCI_results/`.

## 5) Datasets and redistribution constraints

`datasets/README.md` explicitly states that some datasets are **not included** and must be downloaded externally.
It also flags datasets “subject to copyright/usage rules” (MEPS) and links to upstream instructions.

Practical takeaway for our thesis artifact (`BachelorarbeitEZ/`):
- This experiments repo is not “drop-in offline reproducible” without external downloads.
- Even if we only use it for understanding, we should avoid copying datasets into the submission artifact unless licensing is clear.

## 6) Dependencies / build complexity (important for cluster viability)

Observed in `DESCRIPTION`:

- Depends on `LCP` (the core Rcpp/C++ package)
- Also depends on `torch`, `torchvision`, `XRPython` (heavy, and often HPC-fragile)

This is a significantly larger dependency surface than just installing `LCP`.

Additionally, `DESCRIPTION` contains:

- `License: What license is it under?`

So, as with `LCP-main`, the license is not clearly specified in the artifact itself.

## 7) How this helps our problem / the R vs Python decision

### Helps a lot with

- **Understanding intended usage** of LCP in a regression setting:
  - How to define scores (residual score vs quantile score)
  - How to wrap the score threshold `delta(x)` into an actual prediction interval around model outputs
- **Sanity-checking behavior**: the repo stores `.rds` outputs; it provides an “expected workflow” and an executable reference implementation.
- **Clarifying which LCP path matters**: everywhere in experiments, LCP is used with `type="distance"` (the robust/complete path in `LCP-main`).

### Helps only a little with

- **Our cluster execution strategy**: because `LCPexperiments-main` pulls in R torch + XRPython, it is likely harder to run on a restrictive HPC cluster than the minimal `LCP` package alone.

### Implication for the decision

- If our goal is: “use Localized CP in our BachelorarbeitEZ pipeline”, then **running the full `LCPexperiments-main` on the cluster is probably unnecessary**.
- The repo strongly supports the strategy:
  1) Get **`LCP-main`** running (minimal dependencies, only Rcpp toolchain + R packages).
  2) Use `LCPexperiments-main` mainly as a **reference for correct score design + validation** (and optionally as a local oracle).
  3) Only if we want to exactly reproduce paper experiments should we consider installing the heavy torch stack.

In other words: `LCPexperiments-main` makes “use the upstream R implementation (at least as an oracle) instead of re-implementing blindly” look even more attractive, but it does **not** change the fact that the *production* path we want is likely `LCP-main` (distance-based) rather than the entire experiments suite.

## Provenance

- Repo: `Coding/LCPexperiments-main/`
- Key entry points:
  - `README.md`
  - `synthetic_example1.R`, `synthetic_example2.R`
  - `simulation_CASP.R` (representative for UCI scripts)
  - `R/LCPexperiments.R`, `R/my_nn_modules.R`
- Document created: 2026-02-12
