---
title: "Entry Points & Ablauf"
---

# Entry Points & Ablauf

## TL;DR – was startet man?

- **Importer (jump3r)**: `python -m bachelorarbeit_ez.data_import.jump3r`
- **Importer (lingeling)**: `python -m bachelorarbeit_ez.data_import.lingeling`
- **RQ1 Pipeline (aktuell)**: `Coding/BachelorarbeitEZ/notebooks/RQ1_jump3r.ipynb`
  - Orchestriert `bachelorarbeit_ez.rq1_pipeline.run_rq1(...)`
- **(Optional) Run-Analyse**: `bachelorarbeit_ez.analysis_rq1.analyze_run_dir(...)`
  - Liest `predictions_test.csv` und schreibt `analysis/*` in denselben Run-Ordner

> Hinweis: `rq1_pipeline.py` ist aktuell **kein** CLI-Entry-Point (kein `python -m bachelorarbeit_ez.rq1_pipeline`). Der Einstieg erfolgt über das Notebook, das die Pipeline-Funktionen aufruft.

## Ablauf (existierende Messungen)

1. **Daten bereitstellen**
   - Ziel: Rohdaten (pro System) so verfügbar machen, dass der Importer sie lesen kann.
2. **Import → Processed Dataset**
   - Entry Points: `bachelorarbeit_ez.data_import.jump3r` / `bachelorarbeit_ez.data_import.lingeling`
   - Output:
     - `Coding/BachelorarbeitEZ/data/processed/<system>.csv`
     - `Coding/BachelorarbeitEZ/data/processed/<system>_metadata.json`
3. **RQ1 Pipeline → Results**
   - Orchestrierung: Notebook `Coding/BachelorarbeitEZ/notebooks/RQ1_jump3r.ipynb`
   - Kernfunktion: `bachelorarbeit_ez.rq1_pipeline.run_rq1(...)`
   - Output (pro Run):
     - `Coding/BachelorarbeitEZ/results/rq1/<system>/<model>/<cp_method>/<target_col>/metrics_per_workload.csv`
     - `Coding/BachelorarbeitEZ/results/rq1/<system>/<model>/<cp_method>/<target_col>/predictions_test.csv`
     - `Coding/BachelorarbeitEZ/results/rq1/<system>/<model>/<cp_method>/<target_col>/run_metadata.json`
     - optional `.../figures/*`
4. **(Optional) Post-Run Analyse**
   - Utility: `bachelorarbeit_ez.analysis_rq1.analyze_run_dir(...)`
   - Output: `.../<run_dir>/analysis/*` (Aggregationen + Pairwise Spearman/Wilcoxon + Heatmaps)

## Zusammenhang der wichtigsten Files (eigene Implementierung)

- **Schema & Spaltenkonventionen**
  - `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/schema.py`
  - Wichtig: Importer schreiben `*_metadata.json` inkl. `columns.feature_columns`; die Pipeline erwartet diese Information.
- **Importer**
  - `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/data_import/jump3r.py`
  - `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/data_import/lingeling.py`
- **RQ1 Pipeline (Modelle + UQ + Result-Artefakte)**
  - `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/rq1_pipeline.py`
  - nutzt Utilities aus:
    - `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/ml.py` (Splits/Model factories)
    - `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/uq/conformal.py` (CV+ / Localized)
    - `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/evaluation.py` (Metriken)
- **Analyse (Workload-Vergleiche)**
  - `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/analysis_rq1.py`

