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
  - `localized_knn` (localized split conformal via k-NN auf Kalibrierungs-Residualen)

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
  - Localized k-NN (Split Conformal): `predict_intervals_localized_knn_split(...)`
- Schema/Targets: `BachelorarbeitEZ/code/utils/schema.py` (`ALLOWED_TARGETS`)

### Inputs
- Processed Dataset pro System (CSV)
- `target_col` (z.B. `time`)
- Feature-Liste aus Importer-Metadaten: `meta["columns"]["feature_columns"]` (Pflicht; sonst bricht die Pipeline ab)
- Seed + Split-Parameter: `SplitSpec` (train/test bzw. train/calib/test)

### CV+ (High-level)
- Split: train/test (deterministisch über `SplitSpec.random_state`)
- Implementiert via **MAPIE**: `MapieRegressor(method="plus", cv=KFold(...), agg_function="median")` auf dem Trainingsset.
- Danach Vorhersageintervalle für das Testset (für Coverage/Width Evaluation).

### Localized (High-level)
- Split: train/calib/test (Calibration ist explizit)
- Nutzt Residuen und Feature-Distanzen (k-NN im standardisierten Feature-Space).
- Für jeden Testpunkt: quantilbasierte Intervallbreite aus Residuen der k nächsten Calibration-Nachbarn → Intervall \(y_\text{pred} \pm q\).

## Reproduzierbarkeit
- Seeds für Split + Modell (wo möglich) werden geloggt.
- `run_metadata.json` enthält: System, target_col, Modell/CP-Parameter, verwendete Feature-Spalten sowie Python/Platform + zentrale Package-Versionen (numpy/pandas/sklearn/mapie).

## Open Questions / Limitations
- Exakte Wahl von Distanzmaß und k-NN-Parametern für Localized wird als Konfiguration geführt und in Ergebnissen dokumentiert.
- In `uq/conformal.py` ist Localized zusätzlich als „TODO: not used or code-verified yet“ markiert (Stand 2026-02-02).

