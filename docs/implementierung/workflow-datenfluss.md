---
title: "Workflow – Datenfluss (Messdaten → Analyse)"
scope: "RQ1 Pipeline (BachelorarbeitEZ)"
---

# Workflow – Datenfluss (Messdaten → Analyse)

Dieses Dokument beschreibt den **End-to-End-Datenfluss** in `BachelorarbeitEZ/`: von **Roh-Messdaten** über **Import/Kanonisierung** bis zu **Conformal Prediction (MAPIE/CV+ und lokalisiert)** und der **Post-Run Analyse** (Aggregation + pairwise Workload-Vergleiche).

Ziel: Einfach Verständnis:
- welche **DataFrames/Datasets** es gibt,
- wie deren **Schema** aussieht (**abstrakt** + **konkret** mit Beispielen),
- und **wie/wo** man von Format A nach Format B kommt (mit Verweis auf Implementierung).

> Hinweis zu Pfaden: In den Metadaten (`*_metadata.json`, `run_metadata.json`) können teilweise **absolute Pfade** stehen (z.B. aus lokalen Import-Runs). In der Pipeline selbst werden die Artefakte aber nach Repo-Konventionen unter `BachelorarbeitEZ/data/...` und `BachelorarbeitEZ/results/...` geschrieben.

## Überblick (High-Level Flow)

```mermaid
flowchart LR
  A[Raw measurements<br/>jump3r: measurements.csv + sample.csv<br/>lingeling: 1 CSV pro workload] --> B[Importer<br/>build_processed_*]
  B --> C[Processed dataset (canonical)<br/>data/processed/<system>.csv<br/>+ <system>_metadata.json]
  C --> D[RQ1 Orchestrierung<br/>code/RQ1.ipynb]
  D --> E[Pipeline pro Run-Konfiguration<br/>code/pipeline.py run_pipeline]
  E --> F[Run-Artefakte<br/>metrics_per_workload.csv<br/>predictions_test.csv<br/>run_metadata.json]
  F --> G[Post-Run Analyse<br/>code/analysis.py analyze_run_dir]
  G --> H[Analyse-Artefakte<br/>analysis/*.csv + figures/*.png + analysis_summary.json]
```

## Glossar (kurz, “abstrakt”)

- **System** \(S\): Software-System, z.B. `jump3r` oder `lingeling`
- **Workload** \(W\): Input/Benchmark-Variante, z.B. `beethoven.wav` oder `mp1-rubikcube101`
- **Konfiguration** \(C\): Optionsbelegung, referenziert über `config_id`
- **Features (X)**: Optionsspalten (0/1 oder numerisch)
- **Target / Metrik (y)**: vorherzusagende Messgröße, z.B. `time` oder `cps`
- **Run**: Kombination aus \(S x T x M x C\_method\) plus Split/Seeds

## 1) Rohdaten (existierende Messdaten)

### 1.1 jump3r (Mühlbauer) – Rohformat

- **Ordner**: `BachelorarbeitEZ/data/raw/jump3r/`
- **Rohdateien**:
  - `measurements.csv` (Messwerte pro `(workload, config_id)`)
  - `sample.csv` (Konfigurationsoptionen pro `config_id`)

#### DataFrame `jump3r_measurements_raw`

- **Quelle**: `data/raw/jump3r/measurements.csv`
- **Abstrakt**:
  - **IDs**: `workload` (Workload \(W\)), `config_id` (Konfiguration \(C\))
  - **Target**: `time`
- **Konkret (Beispielzeile)**:
  - `time=16.15, workload=beethoven.wav, config_id=1`

#### DataFrame `jump3r_sample_raw`

- **Quelle**: `data/raw/jump3r/sample.csv`
- **Abstrakt**:
  - **ID**: `config_id`
  - **Features (X)**: Optionsspalten (bool/numerisch)
- **Konkret (Beispielzeile, vor Normalisierung)**:
  - `config_id=1, NoReplayGain=True, DualChannels=True, Resampling=44, CBR=8, VBRRange=0, ...`

#### Transformation raw → processed (jump3r)

- **Implementierung**: `code/data_import/import_jump3r.py`
  - **Entry Point**: `python -m data_import.import_jump3r`
  - **Kernlogik**: `build_processed_jump3r(measurements, sample)`
- **Wesentliche Schritte**:
  - `workload` → `workload_id`
  - `config_id` → `int`
  - bool-Optionswerte → **0/1** (`_coerce_bool_01`)
  - Join: `measurements.merge(sample, on="config_id", how="left", validate="many_to_one")`

---

### 1.2 lingeling (Lesoil) – Rohformat

- **Ordner**: `BachelorarbeitEZ/data/raw/lingeling/`
- **Rohdateien**: **eine CSV pro Workload**, der Dateiname (Stem) wird zum `workload_id`

#### DataFrame `lingeling_workload_raw` (pro Workload-Datei)

- **Quelle (Beispiel)**: `data/raw/lingeling/mp1-rubikcube101.csv`
- **Abstrakt**:
  - **ID**: `configurationID` (Konfiguration \(C\))
  - **Features (X)**: Optionsspalten wie `--boost`, `--memlim`, …
  - **Targets/Metriken**: `conflicts`, `cps`, `reductions`
- **Konkret (Beispielzeile)**:
  - `configurationID=0, --boost=1, --memlim=1000, ..., conflicts=90678, cps=9009.5, reductions=20`

#### Transformation raw → processed (lingeling)

- **Implementierung**: `code/data_import/import_lingeling.py`
  - **Entry Point**: `python -m data_import.import_lingeling`
  - **Kernlogik**: `build_processed_lingeling(raw_dir, zero_vector_as_missing=True)`
- **Wesentliche Schritte**:
  - `workload_id` = Dateiname (ohne `.csv`)
  - `configurationID` → `config_id`
  - Casts: `config_id` → `int`, Metriken → `float`
  - Optional: **Zero-Vektor-Timeout-Encoding** (`conflicts=cps=reductions=0`) wird zu **Missing/NA**
    - Standard: aktiv
    - Deaktivieren via CLI: `--keep-zero-vectors`

## 2) Kanonisches “Processed Dataset” (system-unabhängig)

Ziel ist eine **lange Tabelle** (ein Messpunkt pro Zeile), die unabhängig vom System gleich verarbeitet werden kann.

- **Artefakte**:
  - `data/processed/<system>.csv`
  - `data/processed/<system>_metadata.json`
- **Schema-Regeln/IDs/Targets**: `code/utils/schema.py`
  - ID-Spalten: `system`, `source`, `workload_id` und mindestens eine Konfig-ID (`config_id` oder `config_signature`)
  - Targets pro System: `ALLOWED_TARGETS` (z.B. `jump3r: time`, `lingeling: conflicts/cps/reductions`)

### 2.1 Wichtig: Feature-Spalten kommen aus Metadata (nicht “automatisch”)

Die Pipeline nutzt explizit:
- `meta["columns"]["feature_columns"]` (aus `*_metadata.json`)

Implementierung:
- `code/utils/schema.py::get_feature_columns_from_metadata(meta)`
- Nutzung in Pipeline:
  - `code/pipeline.py` holt `feature_cols = get_feature_columns_from_metadata(meta)` und bricht ab, wenn das fehlt.

---

### 2.2 DataFrame `processed_jump3r_df`

- **Datei**: `data/processed/jump3r.csv`
- **Abstrakt**:
  - **IDs**: `system="jump3r"`, `source="muehlbauer"`, `workload_id=W*`, `config_id=C*`
  - **Target**: `time`
  - **Features**: Optionsspalten (0/1) + numerische Parameter
- **Konkret (Beispielzeile)**:
  - `system=jump3r, source=muehlbauer, workload_id=beethoven.wav, config_id=1, time=16.15, NoReplayGain=1, DualChannels=1, Resampling=44, CBR=8, ...`
- **Metadata**: `data/processed/jump3r_metadata.json`
  - enthält u.a. `columns.feature_columns`, `columns.metric_columns=["time"]`, Quality Checks (Grid-Vollständigkeit etc.)

---

### 2.3 DataFrame `processed_lingeling_df`

- **Datei**: `data/processed/lingeling.csv`
- **Abstrakt**:
  - **IDs**: `system="lingeling"`, `source="lesoil"`, `workload_id=W*`, `config_id=C*`
  - **Targets**: `conflicts`, `cps`, `reductions` (pro Run wird eine `target_col` gewählt)
  - **Features**: `--boost`, `--memlim`, … (laut Metadaten)
- **Konkret (typische Beispiele)**:
  - **(a) Zeile mit fehlenden Targets** (z.B. nach Zero-Vektor→Missing):
    - `workload_id=g2-ACG-15-10p1, config_id=0, conflicts=NA, cps=NA, reductions=NA, --memlim=1000, ...`
  - **(b) Zeile mit Targets**:
    - `workload_id=g2-ACG-15-10p1, config_id=20, conflicts=409.0, cps=40.8, reductions=0.0, --memlim=-1, ...`
- **Metadata**: `data/processed/lingeling_metadata.json`
  - u.a. `zero_vector_rows_set_to_missing` (wichtig zur Erklärung späterer Skips)

## 3) RQ1-Orchestrierung & Run-Konfiguration

### 3.1 Entry Points

- **Orchestrierung (aktuell)**: `code/RQ1.ipynb`
  - definiert Run-Matrix (Systeme × Targets × Modelle × CP-Methoden)
  - ruft `pipeline.load_processed(...)` und `pipeline.run_pipeline(...)` auf
- **Pipeline (Library)**: `code/pipeline.py`

### 3.2 Was ist ein “Run”?

Ein Run ist eine Kombination aus:
- **System** \(S\): z.B. `jump3r`
- **Zielmetrik / Target-Spalte** \(T\): z.B. `time` (oder `cps`)
- **ML-Modell** \(M\): `linear_regression` oder `random_forest` (siehe `code/ml.py`)
- **CP-Methode** \(C\): `cv_plus` oder `lcp`
- **Split/Seed**: `SplitSpec(test_size, calib_size, random_state)` (siehe `code/ml.py`)
- **Alpha**: z.B. `alpha=0.1` (target coverage \(= 1-\alpha\))

Konfigurations-Bundles:
- `code/pipeline.py::RunSpec` (system, target_col, alpha, split, cv_plus, lcp)

## 4) Pipeline: Processed Dataset → Predictions + CP-Metriken

### 4.1 Zentrale Funktion

- `code/pipeline.py::run_pipeline(df, meta, model, cp_method, spec, out_dir)`

### 4.2 In-Memory DataFrames und On-Disk Artefakte

Die Pipeline erzeugt (und schreibt) zwei zentrale Tabellen:
- `metrics_df` ↔ `metrics_per_workload.csv`
- `predictions_df` ↔ `predictions_test.csv`

Zusätzlich:
- `run_metadata.json` (Spec + Feature-Spalten + Paketversionen)

### 4.3 Workload-Schleife (wichtig für das Verständnis)

Für jedes `workload_id` passiert:

1. Slice auf Workload:
   - `df_workload = df[df["workload_id"] == workload_id].copy()`
2. Drop Missing:
   - `dropna(subset=[target_col] + feature_cols + ["config_id"])`
3. Guard:
   - Wenn nach `dropna` weniger als 20 Samples: Workload wird **skipped**
4. Split + Model Fit:
   - `cv_plus`: `split_train_test` (train/test)
  - `lcp`: `split_train_calib_test` (train/calib/test)
5. Prediction Intervals:
   - `cv_plus` via MAPIE: `code/uq/conformal.py::predict_intervals_cv_plus`
  - `lcp`: `code/uq/lcp.py::predict_intervals_guan_lcp_split`
6. Metrics:
   - `code/evaluation.py::regression_metrics` (Coverage, Interval Width, MAE, MAPE)

### 4.4 Typische Failure Modes / “wo nachbessern?”

- **Viele Missing Targets** (z.B. lingeling nach Zero-Vektor→Missing) führt zu:
  - `skipped=True` in `metrics_per_workload.csv`
  - `skip_reason="too_few_samples_after_dropna"`

Ansatzpunkte:
- Importer-Regeln (Zero-Vektor Behandlung, Typ-Casts)
- Schema/Feature-Liste in `*_metadata.json`
- Dropna-Logik bzw. alternative Missing-Strategien (falls fachlich gewünscht)

## 5) Run-Artefakte (Output-Schemas + Beispiele)

### 5.1 DataFrame `metrics_per_workload_df` (`metrics_per_workload.csv`)

- **Pfadpattern**:
  - `results/rq1/<system>/<model>/<cp_method>/<target_col>/metrics_per_workload.csv`
- **Granularität**: 1 Zeile pro Workload
- **Berechnungsbasis**: Alle Metriken in dieser Zeile werden **nur über das Testset** dieses Workloads berechnet (d.h. über genau die Test-Samples, die auch in `predictions_test.csv` für denselben `workload_id` stehen). Die Trainingsdaten werden nur für den Fit genutzt.
- **Schema (aus `code/pipeline.py::WorkloadMetricsRow`)**:
  - Run IDs: `system, source, workload_id, model, cp_method, target_col, alpha`
  - Counts: `n_total, n_total_before_dropna, n_test`
  - Metriken: `coverage, mean_interval_width, median_interval_width, mae, mape`
  - Skip: `skipped, skip_reason`
- **Konkret (Beispiele)**:
  - jump3r / RF / CV+:
    - `workload_id=beethoven.wav, coverage≈0.918, mean_interval_width≈8.45, mape≈0.163, skipped=False`
  - lingeling / RF / CV+ (skipped):
    - `workload_id=g2-ACG-20-10p1, n_total=0, skipped=True, skip_reason=too_few_samples_after_dropna`

---

### 5.2 DataFrame `predictions_test_df` (`predictions_test.csv`)

- **Pfadpattern**:
  - `results/rq1/<system>/<model>/<cp_method>/<target_col>/predictions_test.csv`
- **Granularität**: 1 Zeile pro Test-Sample
- **Wichtig**: Dieses Artefakt enthält **ausschließlich Samples aus dem Test-Split** (keine Train- und keine Calibration-Samples).
- **Schema (aus `code/pipeline.py`)**:
  - IDs/Run: `system, source, workload_id, config_id, model, cp_method, target_col, alpha`
  - Predictions: `y_true, y_pred`
  - Intervalle: `pi_lower, pi_upper, interval_width`
- **Interpretation der Werte**:
  - `y_true`: gemessener Zielwert (`target_col`) für den Testpunkt (aus dem processed Dataset, nach `dropna` und Split).
  - `y_pred`: Punktvorhersage des pro-Workload trainierten Modells für denselben Testpunkt.
  - `pi_lower`, `pi_upper`: untere/obere Grenze des Prediction Intervals der gewählten CP-Methode für denselben Testpunkt.
  - `interval_width`: Breite des Intervalls (`pi_upper - pi_lower`), ggf. bereinigt (nicht-finite Breiten werden als `NaN` gespeichert, damit Downstream-Analysen robuste numerische Werte haben).
- **Konkret (Beispiele)**:
  - jump3r:
    - `workload_id=beethoven.wav, config_id=102, y_true=5.91, y_pred≈8.34, pi=[4.16, 12.53]`
  - lingeling:
    - `workload_id=g2-Sz512_... , config_id=84, y_true=7871.8, y_pred≈8717.17, interval_width≈1194.01`

---

### 5.3 `run_metadata.json` (Provenance & Reproduzierbarkeit)

- **Pfadpattern**:
  - `results/rq1/<system>/<model>/<cp_method>/<target_col>/run_metadata.json`
- **Enthält u.a.**:
  - `spec` (alpha, split sizes, seeds, target_col, system)
  - `feature_columns` (tatsächlich verwendete Features)
  - `env` (Python/OS + Package-Versionen, z.B. `mapie`, `sklearn`)

## 6) Post-Run Analyse: Predictions → Analyse-Tabellen

### 6.1 Entry Point

- `code/analysis.py::analyze_run_dir(run_dir, spec=PairwiseSpec(...))`
- Input:
  - `<run_dir>/predictions_test.csv`
- Default:
  - `value_col="interval_width"`
  - Alignment über `config_id`

### 6.2 DataFrame `workload_aggregate_interval_width` (`analysis/workload_aggregate_interval_width.csv`)

- **Granularität**: 1 Zeile pro Workload
- **Schema**: `workload_id, count, mean, median, std, min, max`
- **Konkret (Beispiel: jump3r)**:
  - `beethoven.wav: mean≈8.45, median≈8.34, min≈8.25, max≈10.16`

### 6.3 Pairwise Workload-Matrizen (Workload × Workload)

Artefakte (je `value_col`, i.d.R. `interval_width`):
- `analysis/pairwise_spearman_interval_width.csv`
- `analysis/pairwise_n_common_interval_width.csv`
- `analysis/pairwise_wilcoxon_pvalues_interval_width.csv`
- `analysis/pairwise_wilcoxon_n_common_interval_width.csv`

Interpretation:
- **Spearman**: Ähnlichkeit der Muster zwischen Workloads (monotone Beziehung), auf `config_id`-Intersection
- **Wilcoxon**: gepaarter Test auf Shift zwischen Workloads (ebenfalls auf `config_id`-Intersection)
- **n_common** ist essenziell: kleine Intersection ⇒ Statistiken sind `NaN` oder wenig aussagekräftig

### 6.4 Plots + Summary

- `figures/interval_width_boxplot.png` (Boxplot pro Workload)
- `analysis/analysis_summary.json` listet erzeugte Artefakte und Kontext (Workloads, value_col, Pfade)

## 7) Code-Navigation (wo suche ich was?)

- **Schema / IDs / Allowed Targets**: `code/utils/schema.py`
- **Importer jump3r**: `code/data_import/import_jump3r.py`
- **Importer lingeling**: `code/data_import/import_lingeling.py`
- **Pipeline (Training + CP + Artefakte)**: `code/pipeline.py`
- **Modelle & Splits**: `code/ml.py`
- **Conformal Prediction (CV+ via MAPIE, localized kNN)**: `code/uq/conformal.py`
- **Evaluation Metrics (Coverage/Width/MAE/MAPE)**: `code/evaluation.py`
- **Post-Run Analyse (Aggregation + Spearman/Wilcoxon + Plots)**: `code/analysis.py`

Optional / experimentell:
- **Guan LCP (distance localizer)**: `code/uq/lcp.py` (derzeit nicht in `run_pipeline` verdrahtet)
- **Tests für Guan LCP**: `code/tests/test_lcp_guan.py`

## Provenance

- Artifact path: `Coding/BachelorarbeitEZ/`
- Documentation generated: 2026-02-06
