---
title: "ML + Conformal Prediction"
---

# ML + Conformal Prediction (CV+ / Localized)

## Was
Implementierung der ML- und UQ-Schritte für RQ1:

- Basismodelle:
  - `LinearRegression`
  - `RandomForestRegressor`
- Conformal Prediction Varianten:
  - **CV+**
  - **Localized Conformal Prediction**

Outputs pro Run:
- `predictions.csv` (inkl. `target_col`, Intervalle)
- `metrics.json`
- Plots (optional)

## Warum
- Conformal Prediction ist modell-agnostisch und liefert Coverage-Garantien (unter Exchangeability).
- CV+ reduziert Abhängigkeit von einem einzigen Split.
- Localized ist relevant, wenn Unsicherheit **feature-abhängig** ist (Konfigurationslokalität).

## Wie
### Code-Referenzen (eigene Implementierung)
- Pipeline-Orchestrierung: `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/rq1_pipeline.py`
- Modell-/Split-Utilities: `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/ml.py`
- CP-Methoden:
  - CV+ (MAPIE): `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/uq/conformal.py` (`predict_intervals_cv_plus`)
  - Localized k-NN (Split Conformal): `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/uq/conformal.py` (`predict_intervals_localized_knn_split`)

### Inputs
- Processed Dataset pro System (CSV)
- `target_col` (z.B. `time`)
- Seed + Split-Parameter

### CV+ (High-level)
- Implementiert via **MAPIE**: `MapieRegressor(method="plus", cv=KFold(...))` auf dem Trainingsset.
- Danach Vorhersageintervalle für das Testset (für Coverage/Width Evaluation).

### Localized (High-level)
- Nutzt Residuen und Feature-Distanzen (z.B. k-NN in standardisiertem Feature-Space).
- Für jeden Testpunkt: quantilbasierte Intervallbreite aus Residuen der nächsten Nachbarn.

## Reproduzierbarkeit
- Seeds für Split + Modell (wo möglich) werden geloggt.
- Run-Metadaten enthalten: System, Workload, target_col, Modell-Parameter, CP-Parameter.

## Open Questions / Limitations
- Exakte Wahl von Distanzmaß und k-NN-Parametern für Localized wird als Konfiguration geführt und in Ergebnissen dokumentiert.

