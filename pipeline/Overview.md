# Pipeline-Überblick

Diese Dokumentation beschreibt den aktuellen Stand von `BachelorarbeitEZ/pipeline/`.
Sie ist der Einstieg für Entwickler und Code-Agenten, die den End-to-End-Workflow
von Rohdaten zu Pipeline-Artefakten verstehen wollen.

## Zweck des Ordners

`pipeline/` enthält die eigentliche Analyse-Pipeline für die Bachelorarbeit.
Der Schwerpunkt liegt aktuell auf RQ1:

- Import bereits vorhandener Messdaten
- Vereinheitlichung in ein gemeinsames Datenschema
- workload-separates Training von ML-Modellen
- Unsicherheitsquantifizierung mit CV+
- Schreiben reproduzierbarer Run-Artefakte


## Einstiegspunkte

- `orchestration.ipynb`
  Haupt-Einstieg für Runs. Das Notebook lädt verarbeitete Datensätze,
  definiert die Run-Matrix und ruft die Pipeline auf.
- `pipeline.py`
  Kernlogik für einen Run: pro Workload trainieren, Vorhersagen erzeugen,
  Prediction Intervals berechnen und Artefakte schreiben.
- `data_import/`
  Importer für Rohdaten verschiedener Softwaresysteme.
- `utils/`
  Gemeinsames Schema, Pfadlogik und JSON/I/O-Helfer.
- `uq/conformal.py`
  CV+-basierte Unsicherheitsquantifizierung.

## End-to-End-Workflow

1. Rohdaten eines Systems liegen unter `BachelorarbeitEZ/pipeline/data/raw/<system>/`.
2. Ein Importer liest diese Daten und schreibt:
   - `BachelorarbeitEZ/pipeline/data/processed/<system>.csv`
   - `BachelorarbeitEZ/pipeline/data/processed/<system>_metadata.json`
3. `orchestration.ipynb` lädt CSV und Metadaten.
4. Für jede Run-Kombination aus System, Target, Modell und CP-Methode ruft das
   Notebook in **Schritt 4** `pipeline.run_pipeline(...)` auf.
5. `pipeline.py` verarbeitet jeden Workload separat und schreibt in einen
   Run-Ordner unter `BachelorarbeitEZ/pipeline/results/<system>/<target_col>/<model>/<cp_method>/`:
   - `predictions_test.csv`
   - `experiment_per_workload.csv`
   - `run_metadata.json`
6. In **Schritt 5** liest `metrics.py` die Rohartefakte aus Schritt 4 und schreibt:
   - `metrics_per_sample.csv`
   - `metrics_per_workload.csv`
   - `metrics/metrics_summary.json`
7. In **Schritt 6** liest `analysis.py` die Metrik-Artefakte aus Schritt 5 und schreibt:
   - `analysis/workload_aggregate_<metric>.csv`
   - `figures/<metric>_violinplot*.png`
   - `figures/Inter_y_true_heatmap.png`
   - `figures/Inter_y_true_clustermap_c_e_w.png`
   - `figures/Inter_y_true_clustermap_c_cb_a.png`
   - `figures/Inter_y_true_clustermap_w_e_w.png`
   - `figures/Inter_y_true_clustermap_w_cb_a.png`
   - `figures/Inter_y_true_clustermap_cw_e_w.png`
   - `figures/Inter_y_true_clustermap_cw_cb_a.png`
   - `analysis/analysis_summary.json`

## Zentrale Datenübergaben

### 1. Rohdaten -> Processed Dataset

Die Importer übersetzen systemspezifische Rohformate in ein gemeinsames Format.
Wichtige gemeinsame Spalten sind:

- `system`
- `source`
- `workload_id`
- `config_id`
- eine oder mehrere Target-Spalten
- die Feature-Spalten für das ML-Modell

Zusätzlich schreiben die Importer Metadaten. Besonders wichtig ist:

- `columns.feature_columns`

Diese Liste definiert verbindlich, welche Spalten später als Modell-Features
verwendet werden. Die Pipeline verlässt sich auf diese Metadaten und versucht
die Features nicht selbst zu erraten.

### 2. Processed Dataset -> Pipeline

`pipeline.load_processed(...)` liefert:

- den Datensatz als `DataFrame`
- die Metadaten als `dict`

`pipeline.run_pipeline(...)` erwartet dann:

- den verarbeiteten Datensatz
- die Metadaten mit `feature_columns`
- ein Modell (`linear_regression` oder `random_forest`)
- eine CP-Methode (`cv_plus`)
- eine `RunSpec`
- einen Ausgabeordner

### 3. Pipeline -> Run-Artefakte

Die Pipeline schreibt in Schritt 4 die Rohartefakte des Experiments:

- `predictions_test.csv`
  eine Zeile pro Test-Sample mit Vorhersage, wahrem Wert und Prediction Interval
- `experiment_per_workload.csv`
  eine Zeile pro Workload mit experimentellem Kontext wie Datenmengen,
  Trainings-/Testgröße und Status des Runs
- `run_metadata.json`
  dokumentiert den ausgeführten Run inklusive Parametern, Feature-Spalten und
  Umgebungsinformationen

Schritt 5 ergänzt diese Daten um zentrale Metrikartefakte:

- `metrics_per_sample.csv`
  eine kumulative Datei mit allen Rohspalten aus `predictions_test.csv` plus
  berechneten Sample-Metriken wie `abs_error`, `APE`, `interval_width`,
  `Inter`, `Inter_y_true` und `covered`
- `metrics_per_workload.csv`
  eine Zeile pro Workload mit zusammengefassten Qualitäts- und
  Unsicherheitsmetriken, inklusive `mean_inter`, `median_inter`,
  `mean_inter_y_true` und `median_inter_y_true`

## Wichtigste Dateien

- `orchestration.ipynb`
  Steuert den typischen Workflow.
- `pipeline.py`
  Führt Schritt 4 aus: Daten, Modelltraining und Unsicherheitsquantifizierung.
- `metrics.py`
  Führt Schritt 5 aus: zentrale Metrikberechnung und Aggregation.
- `ml.py`
  Enthält Modellfabrik und reproduzierbare Splits.
- `evaluation.py`
  Enthält elementare Bewertungsfunktionen für Coverage, MAE und MAPE.
- `analysis.py`
  Führt Schritt 6 aus: nachgelagerte Analyse bereits erzeugter Metrik-Artefakte.
- `data_import/import_jump3r.py`
  Importer für jump3r.
- `data_import/import_lingeling.py`
  Importer für lingeling.

## Empfohlene Lesereihenfolge

1. Dieses Dokument
2. `data_import/Data-Import.md`
3. `utils/Utils.md`
4. `uq/uq.md`
5. `orchestration.ipynb`
6. `pipeline.py`

So versteht man zuerst den Datenfluss und danach die konkrete Implementierung.
