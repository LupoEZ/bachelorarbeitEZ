---
title: "Entry Points & Ablauf"
---

# Entry Points & Ablauf

## TL;DR – was startet man wirklich?

- **RQ1 Orchestrierung (aktuell)**: `BachelorarbeitEZ/code/RQ1.ipynb`
  - Setzt `BachelorarbeitEZ/code/` in den `sys.path` (Setup-Cell), damit lokale Module importierbar sind.
  - Orchestriert die Run-Matrix und ruft `pipeline.run_pipeline(...)` auf.
- **Pipeline (Library, kein CLI)**: `BachelorarbeitEZ/code/pipeline.py`
  - `load_processed(...)` (CSV + Metadata laden)
  - `run_pipeline(...)` (Training + Conformal Prediction + Artefakt-Write)
- **Post-Run Analyse (Library)**: `BachelorarbeitEZ/code/analysis.py`
  - `analyze_run_dir(...)` liest `predictions_test.csv` und schreibt `analysis/*` (und optional `figures/*`) in denselben Run-Ordner.
- **Importer (optional)**:
  - `BachelorarbeitEZ/code/data_import/import_jump3r.py`
  - `BachelorarbeitEZ/code/data_import/import_lingeling.py`

## Run-Matrix (RQ1): Was ist ein „Run“?

Ein Run ist genau eine Kombination aus:

- **System** \(S\): z.B. `jump3r`, `lingeling`
- **Zielmetrik** \(T\): `target_col` (pro System eine oder mehrere Metrikspalten)
- **ML-Modell** \(M\): `linear_regression` oder `random_forest`
- **CP-Algorithmus** \(C\): `cv_plus` oder `localized_knn`
 - **CP-Algorithmus** \(C\): `cv_plus` oder `lcp`

Im Notebook sind diese Achsen explizit definiert:

- `SYSTEMS` + `SYSTEM_CONFIG[system]["target_cols"]`
- `MODELS`
- `CP_METHODS`
- Seeds/Splits/Hyperparameter: `SplitSpec`, `CvPlusSpec`, `LocalizedKnnSpec` → `RunSpec`

## Wo passieren die Berechnungen? (System × Workload × ML × CP)

### Ebene A: Notebook (System×Target×Model×CP)

`BachelorarbeitEZ/code/RQ1.ipynb` iteriert über `system → target_col → model → cp_method`, berechnet den Output-Ordner und ruft dann **einmal** `pipeline.run_pipeline(...)` auf.

Der `out_dir` folgt der Konvention:
`BachelorarbeitEZ/results/rq1/<system>/<model>/<cp_method>/<target_col>/`

### Ebene B: `pipeline.run_pipeline` (Workload×Model×CP)

`pipeline.run_pipeline(...)` iteriert *innerhalb* eines Runs über alle `workload_id` des Systems. Pro Workload passiert:

- Workload-Slice + `dropna` (Features/Target/IDs)
- deterministischer Split (Seed aus `SplitSpec.random_state`)
- Modelltraining (je Workload ein Fit)
- CP-Intervalle (abhängig von `cp_method`)
- Metriken + Persistierung in `out_dir`

Granularität der Artefakte:

- `metrics_per_workload.csv`: **eine Zeile pro Workload**
- `predictions_test.csv`: **eine Zeile pro Test-Sample** (inkl. `config_id` für Workload-Vergleiche)

## Ablauf (RQ1, existierende Messungen)

1. (Optional) Rohdaten lokal kopieren → `BachelorarbeitEZ/data/raw/<system>/...`
2. (Optional) Import → `BachelorarbeitEZ/data/processed/<system>.csv` + `<system>_metadata.json`
3. RQ1 Run → Notebook `BachelorarbeitEZ/code/RQ1.ipynb`
4. Post-Run Analyse → `analysis.analyze_run_dir(...)` (wird im Notebook aufgerufen)

## Wichtige Dateien (eigene Implementierung)

- **Schema/Targets**: `BachelorarbeitEZ/code/utils/schema.py`
- **Pfade**: `BachelorarbeitEZ/code/utils/project_paths.py`
- **Pipeline**: `BachelorarbeitEZ/code/pipeline.py`
- **Modelle/Splits**: `BachelorarbeitEZ/code/ml.py`
- **CP**: `BachelorarbeitEZ/code/uq/conformal.py`
- **Analyse**: `BachelorarbeitEZ/code/analysis.py`

## Reproduzierbarkeit (kurz)

- Split/Model-Randomness wird über `SplitSpec.random_state` gesteuert und in `run_metadata.json` geloggt.
- Feature-Spalten müssen in `meta["columns"]["feature_columns"]` vorhanden sein (aus `<system>_metadata.json`); sonst bricht die Pipeline ab.
