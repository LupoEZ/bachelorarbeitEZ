---
title: "ML + Conformal Prediction"
---

# ML + Conformal Prediction (CV+ / Localized)

## Was
Implementierung der ML- und UQ-Schritte für RQ1:

- Basismodelle:
  - `linear_regression` (implementiert als `Lasso` + `StandardScaler`)
  - `random_forest` (implementiert als `RandomForestRegressor` + `StandardScaler`)
- Conformal Prediction Varianten:
  - `cv_plus` (CV+ via MAPIE)
  - `lcp` (Guan's Localized Conformal Prediction, distance-localized split conformal)


Outputs pro Run-Konfiguration (`system × model × cp_method × target_col`):
- `metrics_per_workload.csv`
- `predictions_test.csv`
- `run_metadata.json`

## Warum
- Conformal Prediction ist modell-agnostisch und liefert Coverage-Garantien (unter Exchangeability).
- CV+ reduziert Abhängigkeit von einem einzigen Split.
- Localized ist relevant, wenn Unsicherheit **feature-abhängig** ist (Konfigurationslokalität).

## Wie
### Code-Referenzen (eigene Implementierung)
- Orchestrierung: `BachelorarbeitEZ/code/RQ1.ipynb`
- Pipeline: `BachelorarbeitEZ/code/pipeline.py` (`RunSpec`, `run_pipeline(...)`)
- Modell-/Split-Utilities: `BachelorarbeitEZ/code/ml.py` (`SplitSpec`, `make_model(...)`, Split-Funktionen)
- CP-Methoden: `BachelorarbeitEZ/code/uq/conformal.py`
  - CV+ (MAPIE): `predict_intervals_cv_plus(...)`
- LCP: `BachelorarbeitEZ/code/uq/lcp.py`
  - Guan LCP (Split-Workflow): `predict_intervals_guan_lcp_split(...)`
- Schema/Targets: `BachelorarbeitEZ/code/utils/schema.py` (`ALLOWED_TARGETS`)

### Inputs
- Processed Dataset pro System (CSV)
- `target_col` (z.B. `time`)
- Feature-Liste aus Importer-Metadaten: `meta["columns"]["feature_columns"]` (Pflicht; sonst bricht die Pipeline ab)
- Seed + Split-Parameter: `SplitSpec` (train/test bzw. train/calib/test)

## Interfaces: Welche Daten erwarten die CP-Algorithmen, was geben sie aus?

Die Pipeline erwartet für jede CP-Methode dieselbe Rückgabeform:

- Output: `(y_pred, y_lower, y_upper)` als NumPy Arrays für das Testset.

### `cv_plus` (MAPIE CV+)

- **Code**: `code/uq/conformal.py::predict_intervals_cv_plus`
- **Split**: train/test (Calibration passiert *implizit* via KFold auf dem Trainingsset)
- **Erwartete Inputs**:
  - `estimator` (sklearn-Regressor)
  - `X_train, y_train` (Train)
  - `X_test` (Test)
  - `CvPlusSpec(alpha, n_splits, random_state, conformity_score)`
- **Output**:
  - `y_pred` (Point predictions)
  - `y_lower, y_upper` (MAPIE Interval bounds)

### `lcp` (Guan LCP, distance-localized split conformal)

- **Code**: `code/uq/lcp.py::predict_intervals_guan_lcp_split` (Wrapper)
- **Split**: train/calib/test (Calibration ist explizit)
- **Erwartete Inputs**:
  - `estimator` (sklearn-Regressor)
  - `X_train, y_train` (Train)
  - `X_calib, y_calib` (Calibration)
  - `X_test` (Test)
  - `GuanLcpSpec(alpha, h)`
- **Output**:
  - `y_pred` (Point predictions)
  - `y_lower, y_upper` (symmetrisch um `y_pred`: `y_pred ± delta(x)`)

### CV+ (High-level)
- Split: train/test (deterministisch über `SplitSpec.random_state`)
- Implementiert via **MAPIE**: `MapieRegressor(method="plus", cv=KFold(...), agg_function="median")` auf dem Trainingsset.
- Danach Vorhersageintervalle für das Testset (für Coverage/Width Evaluation).

### Localized (High-level)

Aktuell wird statt einer k-NN-Variante `lcp` genutzt (distance-localized Gewichte nach Guan).
- Split: train/calib/test (Calibration ist explizit)
- Nutzt Residuen und Feature-Distanzen (k-NN im standardisierten Feature-Space).
- Für jeden Testpunkt: quantilbasierte Intervallbreite aus Residuen der k nächsten Calibration-Nachbarn → Intervall \(y_\text{pred} \pm q\).

## Reproduzierbarkeit
- Seeds für Split + Modell (wo möglich) werden geloggt.
- `run_metadata.json` enthält: System, target_col, Modell/CP-Parameter, verwendete Feature-Spalten sowie Python/Platform + zentrale Package-Versionen (numpy/pandas/sklearn/mapie).

## Open Questions / Limitations
- Exakte Wahl von Distanzmaß und k-NN-Parametern für Localized wird als Konfiguration geführt und in Ergebnissen dokumentiert.
- In `uq/conformal.py` ist Localized zusätzlich als „TODO: not used or code-verified yet“ markiert (Stand 2026-02-02).

