# Pipeline

ML-/CP-Pipeline und Auswertung der Bachelorarbeit.

## Inhalt

- `analysis/` — Helper-Module für die Analyse-Notebooks (Plots, Korrelationen, KLD, Gruppierung, …)
- `analysis_notebooks/` — Analyse-Notebooks zu den RQs sowie Begleitartefakte
- `data/` — Rohdaten und verarbeitete Datensätze für den Pipeline-Import
- `data_import/` — Import-Skripte, die systemspezifische Messdaten in ein gemeinsames Pipeline-Format bringen
- `results/` — Pipeline- und Analyse-Ergebnisse (Modell-Runs, RQ-Auswertungen, Plots)
- `uq/` — Conformal-Prediction-Logik für die Pipeline (CV+ und Split localized)
- `utils/` — gemeinsame Hilfen für Pfade, I/O und das Pipeline-Datenschema

## Ablauf

1. Rohdaten unter `data/raw/`
2. Import nach `data/processed/` (`data_import/`)
3. Runs über `orchestration.ipynb` → `pipeline.py` (Training + CP) → `metrics.py`
4. Auswertung in `analysis_notebooks/`; Artefakte unter `results/`


## Modelle und UQ

- Modelle: `lasso_regression`, `random_forest` (pro Workload)
- CP: `cv_plus` sowie Split-Localized-Varianten (`split_localized_*`, über MAPIE)
- Train/Test: globaler `config_id`-Split (`config_id_global`), damit Konfigurationen über Workloads vergleichbar bleiben
- Hyperparameter-Tuning (optional, in `orchestration.ipynb` aktiv): pro Workload `RandomizedSearchCV` (`n_iter=100`, `cv=10`, Scoring MAPE) nur auf Trainingsdaten
  - Lasso: PolynomialFeatures-Grad `{1, 2, 3}`, `alpha`
  - Random Forest: `n_estimators`, `max_features`

## Datenquellen

Eigene Messungen:

- `data/raw/postgresql-messungen.csv`
- `data/raw/xz-messungen.csv`

Vergleichssysteme aus Mühlbauer et al. (`batik`, `dconvert`, `jump3r` unter `data/raw/`):

Stefan Mühlbauer, Florian Sattler, Christian Kaltenecker, Johannes Dorn,
Sven Apel, and Norbert Siegmund. Analysing the impact of workloads
on modeling the performance of configurable software systems. In 2023
IEEE/ACM 45th International Conference on Software Engineering (ICSE),
pages 2085–2097, 2023. doi: 10.1109/ICSE48619.2023.00176.
