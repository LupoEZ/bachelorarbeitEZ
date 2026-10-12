# Datenfluss der ML-Pipeline (Teil A)

Dieses Dokument beschreibt den End-to-End-Datenfluss in
`BachelorarbeitEZ/pipeline/` von den **Rohdaten** bis zu den **fertigen
ML-/Metrik-Artefakten** (Schritt 4/5).

Ziel ist, **Datenformate**, **Übergaben**, **Zwischenspeicher** und
**Berechnungsorte** so zu erklären, dass klar ist:

- welche Daten woher kommen,
- wie sie vereinheitlicht werden,
- welche internen Tabellen/Objekte entstehen,
- welche CSV/JSON-Dateien geschrieben werden,
- und welche Artefakte die Eingabe für die spätere Analyse sind.

Die **Analyse-Notebooks** (Plots, RQ2, neue Artefakte unter `figures/` / `rq2/`)
sind **Teil B**: siehe `Analyse-Dataflow.md`.
Für eine kurze fachliche Orientierung zur Analyse siehe außerdem
`Analysis-Pipeline.md`.

## Kurzüberblick

1. Rohdaten pro Softwaresystem
2. Import in ein gemeinsames Processed-Format (`data/processed/`)
3. Laden als `datasets` in `orchestration.ipynb`
4. Pro `system × target × model × cp_method` ein Pipeline-Run (Schritt 4)
5. Schritt 4 schreibt pro Run:
   - `predictions_test.csv`
   - `experiment_per_workload.csv`
   - `run_metadata.json`
6. Schritt 5 berechnet daraus Metrikartefakte:
   - `metrics_per_sample.csv`
   - `metrics_per_workload.csv`
   - `metrics/metrics_summary.json`
7. Orchestration aggregiert über alle Runs:
   - `results/_orchestration/run_manifest.csv`
   - `results/_orchestration/metrics_all.csv`
   - `results/_orchestration/metrics_summaries.json`

Danach beginnt Teil B (`Analyse-Dataflow.md`).

## 1. Rohdaten der Softwaresysteme

Aktuell haben Importer für folgende Systeme:

- `jump3r`
- `batik`
- `dconvert`
- `lingeling`
- `postgresql`
- `xz`

Die Importer bringen unterschiedliche Rohformate auf ein gemeinsames Schema.
Details und CLI: `data_import/Data-Import.md` bzw. die `import_*.py`-Module.
`batik` und `dconvert` sind in `utils/schema.py` (`ALLOWED_TARGETS`) und in
`orchestration.ipynb` (`SYSTEMS` / `SYSTEM_CONFIG`) angebunden.

### 1.1 Rohdaten `jump3r`

- `pipeline/data/raw/jump3r/measurements.csv` — Messwerte pro `(workload, config_id)`
- `pipeline/data/raw/jump3r/sample.csv` — Konfigurationsoptionen pro `config_id`

#### `measurements.csv`

Diese Datei enthält die Messwerte pro Kombination aus Workload und Konfiguration.

Beispiel:

```text
time,workload,config_id
16.15,beethoven.wav,1
3.64,dual-channel.wav,1
```

Beispiel `sample.csv`:

```text
NoRes,NoReplayGain,Downmix,ReplayGainFast,...,config_id,Resampling,CBR,VBRRange
False,True,False,False,...,1,44,8,0
False,False,False,False,...,2,48,160,0
False,True,False,False,...,3,44,8,2
```

### 1.1b Rohdaten `batik` / `dconvert`

Mühlbauer-Dashboard-Format (wie jump3r):

- `pipeline/data/raw/batik/measurements.csv` + `sample.csv`
- `pipeline/data/raw/dconvert/measurements.csv` + `sample.csv`

Lizenz/Provenance: `data/raw/<system>/README.md` (CC BY-SA 4.0, unmodified copy).

### 1.2 Rohdaten `lingeling`

- `pipeline/data/raw/lingeling/*.csv` — **eine CSV pro Workload**
- Dateiname → später `workload_id`

Beispiel:

```text
configurationID,--boost,--carduse,--decompose,--gluescale,...,conflicts,cps,reductions
0,1,3,0,2,..., 90678 , 9009.5 , 20
1,1,3,0,1,..., 86620 , 8600.7 , 20
10,0,2,0,2,..., 90939 , 9022.6 , 19
```

Besonderheit: Zeilen mit `conflicts = cps = reductions = 0` werden im Import
standardmäßig als fehlende Messwerte behandelt.

### 1.3 Rohdaten `postgresql`

- aggregierte Mess-CSV unter
  `BachelorarbeitEZ/postgresql-messungen/.../aggregated_measurements.csv`
- enthält u. a. `workload_id`, `config_id`, `benchmark`, `ladder_id`,
  Throughput-/Energie-Spalten und `pg_*`-Konfigurationsoptionen

### 1.4 Rohdaten `xz`

- aggregierte Mess-CSV unter
  `BachelorarbeitEZ/xz-messungen/.../aggregated_measurements.csv`
- enthält u. a. `corpus_variant`, `config_id`, `workload_ladder`,
  Zeit-/Energie-Spalten und XZ-Konfigurationsoptionen

## 2. Vereinheitlichung in ein internes Format

Passiert in:

- `data_import/import_jump3r.py`
- `data_import/import_batik.py`
- `data_import/import_dconvert.py`
- `data_import/import_lingeling.py`
- `data_import/import_postgresql.py`
- `data_import/import_xz.py`

Ziel ist ein **kanonisches Processed Dataset** pro System.

### 2.1 Gemeinsames Zielschema

Ein verarbeiteter Datensatz enthält mindestens:

- `system`, `source`, `workload_id`, `config_id`
- eine oder mehrere Target-/Metrik-Spalten
- Feature-Spalten fürs Modell
- optional Kontextspalten (nicht als Features), z. B. `workload_ladder`

Schema-Basis: `utils/schema.py`.

### 2.2 Verarbeitung `jump3r`

Importer:

- liest `measurements.csv`
- liest `sample.csv`
- benennt `workload` in `workload_id` um
- konvertiert `config_id` in `int`
- konvertiert boolesche Features in `0/1`
- joint Messwerte und Konfigurationen auf `config_id`

Ergebnis:

- eine Zeile pro `(workload_id, config_id)`
- `time` als Zielspalte (Einheit: Sekunden / Wall-Clock)
- Optionswerte als Features

Beispiel aus `jump3r.csv`:

```text
system,source,workload_id,config_id,time,NoRes,NoReplayGain,...,Resampling,CBR,VBRRange
jump3r,muehlbauer,beethoven.wav,1,16.15,0,1,...,44,8,0
jump3r,muehlbauer,dual-channel.wav,1,3.64,0,1,...,44,8,0
```

### 2.3 Verarbeitung `lingeling`

Importer:

- liest alle `*.csv` im Rohdatenordner
- verwendet den Dateinamen als `workload_id`
- benennt `configurationID` in `config_id` um
- konvertiert Zielspalten zu numerischen Werten
- konvertiert Feature-Spalten zu numerischen Werten
- ersetzt Nullvektoren der Metriken standardmäßig durch `NA`

Ergebnis:

- eine lange Tabelle über alle Workloads
- Targets: `conflicts`, `cps`, `reductions`
- Features: `--boost`, `--carduse`, ...

Beispiel aus `lingeling.csv`:

```text
system,source,workload_id,config_id,conflicts,cps,reductions,--boost,--carduse,...
lingeling,lesoil,g2-ACG-15-10p1,0,,,,1,3,...
lingeling,lesoil,g2-ACG-15-10p1,1,,,,1,3,...
```

Die leeren Felder bei den Targets bedeuten hier: im Import als fehlend markiert.

### 2.4 Verarbeitung `postgresql`

Importer:

- liest eine aggregierte Mess-CSV aus `BachelorarbeitEZ/postgresql-messungen/.../aggregated_measurements.csv`
- übernimmt `workload_id` und `config_id` direkt aus der Aggregation
- bildet die Targets auf `throughput` und `energy_total` ab
- normalisiert die `pg_*`-Konfigurationsspalten auf numerische Werte
- leitet `workload_ladder` als `<benchmark>_<ladder_id>` ab

Ergebnis:

- eine lange Tabelle über alle PostgreSQL-Workloads
- Targets: `throughput`, `energy_total`
- Features: `pg_fsync`, ..., `pg_work_mem`
- optionale Kontextspalte: `workload_ladder`

### 2.5 Verarbeitung `xz`

Importer:

- liest eine aggregierte Mess-CSV aus `BachelorarbeitEZ/xz-messungen/.../aggregated_measurements.csv`
- verwendet `corpus_variant` als `workload_id`
- übernimmt `config_id` und `workload_ladder` direkt aus der Aggregation
- bildet die Targets auf `time` und `energy_total` ab
- übernimmt die XZ-Konfigurationsoptionen als numerische Features

Ergebnis:

- eine lange Tabelle über alle XZ-Workloads
- Targets: `time`, `energy_total`
- Features: `root`, `checkCrc32`, ..., `flushTimeout1500`
- optionale Kontextspalte: `workload_ladder`

## 3. Externe Artefakte nach dem Import

Pro System unter `pipeline/data/processed/`:

- `<system>.csv`
- `<system>_metadata.json`

Das ist der **offizielle Input** der ML-Pipeline.

### 3.1 Processed CSV

Vereinheitlichte, typisierte Tabelle mit IDs, Targets, Features und optionalem
Analyse-Kontext.

### 3.2 Metadata JSON

Wichtige Bereiche:

- `columns.id_columns`
- `columns.metric_columns`
- `columns.feature_columns` — **definiert die Modell-Features**
- optional `columns.context_columns` — werden nicht trainiert, aber in Schritt 4/5
  weitergereicht (z. B. `workload_ladder`)
- zusätzlich Provenance/Quality: `raw_paths`, `quality_checks`, `notes`, …

## 4. Laden im Notebook: Was ist `datasets`?

In `orchestration.ipynb` (Schritt 2) werden Processed-Daten geladen:

```python
datasets = {
    "jump3r": {"df": df_sys, "meta": meta_sys},
    "lingeling": {"df": df_sys, "meta": meta_sys},
    "postgresql": {"df": df_sys, "meta": meta_sys},
    "xz": {"df": df_sys, "meta": meta_sys},
}
```

`datasets` ist der zentrale **interne Übergabepunkt** zwischen Import und
Modell-/UQ-Pipeline. Welche Systeme im konkreten Lauf aktiv sind, steuert die
Notebook-Variable `SYSTEMS`.

## 5. Konfiguration vor dem eigentlichen Run

Globale Run-Parameter im Notebook, u. a.:

- `SplitSpec`, `CvPlusSpec`, `SplitLocalizedSpec`
- `SYSTEM_CONFIG` (Targets pro System)
- `MODELS`, `CP_METHODS`

Aktuell typisch:

- Modelle: `lasso_regression`, `random_forest`
- CP-Methoden: `cv_plus`, `split_localized`
- Split: globaler `config_id`-Split (`config_id_global`, äußerer Holdout `test_size=0.2`)
- Split-localized: `calibration_size=0.9` (interner Cal-Split, analog Jahns `cal_split`)

Alternative: `row_random` (pro Workload zeilenbasiert).

## 6. Was passiert in `run_pipeline(...)`? (Schritt 4)

Ein Run = `system × target_col × model × cp_method`.

Berechnung in `pipeline.py`: **kein** globales Modell über alle Workloads,
sondern pro `workload_id` separat.

Pro Workload:

1. Slice auf den Workload
2. `dropna` auf Target, Features, `config_id`
3. Skip bei &lt; 20 Samples
4. Train/Test-Split
5. Modelltraining + optionales Tuning (`ml.py`)
6. Prediction Intervals je `cp_method` auf geklontem Estimator (`uq/conformal.py`):
   - `cv_plus` → Cross-Validation+
   - `split_localized` → Split Conformal mit `ResidualNormalisedScore`
7. Rohvorhersagen sammeln

Shared Training: Split, Tuning und Basismodell werden pro
`system × target_col × model` einmal berechnet; alle `CP_METHODS` laufen danach
sequentiell auf demselben getunten Estimator (Clone pro Methode).

Geschrieben wird unter
`results/<system>/<target_col>/<model>/<cp_method>/`.

## 7. Interne Datenformate in Schritt 4/5

### 7.1 `predictions_df` → `predictions_test.csv`

Granularität: **eine Zeile pro Test-Sample**.

Typische Spalten: `system`, `source`, `workload_id`, optional `workload_ladder`,
`config_id`, `model`, `cp_method`, `target_col`, `alpha`, `y_true`, `y_pred`,
`pi_lower`, `pi_upper`.

Feinste experimentelle Rohauflösung; Basis für Schritt 5.

### 7.2 `experiment_per_workload_df` → `experiment_per_workload.csv`

Granularität: **eine Zeile pro Workload**.

Enthält Run-Kontext und Mengen (`n_train`, `n_test`, `status`, …) sowie
optionale Kontextspalten. Brücke zwischen Schritt 4 und Workload-Aggregation
in Schritt 5.

### 7.3 `metrics_per_sample_df` → `metrics_per_sample.csv` (Schritt 5)

Berechnung in `metrics.py` aus `predictions_test.csv`.

Übernimmt die Rohspalten und ergänzt u. a.:

| Spalte | Bedeutung (kurz) |
|---|---|
| `abs_error` | \|y_true − y_pred\| |
| `APE` | `abs_error / \|y_true\|` |
| `interval_width` | \|pi_upper − pi_lower\| |
| `Inter` | `interval_width / \|y_pred\|` |
| `Inter_y_true` | `interval_width / \|y_true\|` |
| `covered` | 1 wenn `y_true` im Intervall, sonst 0 |
| `analysis_workload_ladder` | Auswertungleiter (bei `xz` expandiert) |

Bei `xz` können Samples durch Ladder-Expansion mehrfach vorkommen
(`can_base` → `can_lodo`; `sil_base` → `sil_loco`/`sil_lofo`).

Das ist die **zentrale Eingabe für Teil B**.

### 7.4 `metrics_per_workload_df` → `metrics_per_workload.csv`

Aggregation der Sample-Metriken auf Workload-Ebene (ggf. inkl.
`analysis_workload_ladder`), u. a.:

- `coverage`, `mean`/`median` von `interval_width`, `Inter`, `Inter_y_true`
- `mae`, `mape`
- `mean_ape` / `median_ape`, `mean_abs_error` / `median_abs_error`
- plus Experiment-Kontext aus `experiment_per_workload.csv`

Hilfsmetriken: `evaluation.py`; Orchestrierung: `metrics.py`.

## 8. Externe Dateien pro Run

Unter `results/<system>/<target_col>/<model>/<cp_method>/`:

**Schritt 4 (`pipeline.py`):**

- `predictions_test.csv`
- `experiment_per_workload.csv`
- `run_metadata.json` — Spec, Features, Pfade, Package-Versionen

**Schritt 5 (`metrics.py`):**

- `metrics_per_sample.csv`
- `metrics_per_workload.csv`
- `metrics/metrics_summary.json`

`figures/` entsteht hier noch nicht systematisch; Figuren kommen in Teil B.

## 9. Orchestration-Zwischenspeicher über alle Runs

Nach den Runs schreibt `orchestration.ipynb` unter
`results/_orchestration/`:

| Datei | Rolle |
|---|---|
| `run_manifest.csv` | Index aller Runs (`system`, `target_col`, `model`, `cp_method`, `run_dir`) |
| `metrics_all.csv` | Concat aller `metrics_per_workload.csv` (Workload-Ebene, alle Runs) |
| `metrics_summaries.json` | gesammelte Run-Summaries aus Schritt 5 |

### 9.1 Was ist `metrics_all`?

- **nicht** Sample-Level
- eine verdichtete Zeile pro Run × Workload (ggf. × Analyse-Leiter)
- Format wie `metrics_per_workload.csv`
- nützlich für schnelle globale Vergleiche (System/Modell/Target)

Eine Zeile bedeutet sinngemäß:

> Für dieses System, Modell, Target und diesen Workload sieht das Testset so aus.

## 10. Was ist das Endresultat von Teil A?

| Zweck | Artefakt |
|---|---|
| Sample-Level-Weiteranalyse / Plots / RQ2 | `metrics_per_sample.csv` |
| kompakte Workload-Vergleiche | `metrics_per_workload.csv`, `metrics_all.csv` |
| Runs finden / Notebooks steuern | `run_manifest.csv` |
| Reproduzierbarkeit eines Runs | `run_metadata.json` |

Die eigentliche Plot-/RQ2-Auswertung startet erst in Teil B
(`Analyse-Dataflow.md`).

## 11. Praktische Orientierung: Welche Datei lese ich wofür?

- Rohformat verstehen: `pipeline/data/raw/<system>/` bzw. Messungs-Aggregationen
- Processed-Standard: `pipeline/data/processed/<system>.csv` + `*_metadata.json`
- Feature-Liste: `columns.feature_columns` in den Metadata
- Notebook-Zwischenstand: `datasets` in `orchestration.ipynb`
- Run finden: `results/_orchestration/run_manifest.csv`
- Sample-Ebene: `<run_dir>/metrics_per_sample.csv`
- Workload-Ebene: `<run_dir>/metrics_per_workload.csv` oder `metrics_all.csv`
- Analyse danach: `Analyse-Dataflow.md`

## Fazit (Teil A)

Die Pipeline trennt:

1. systemspezifische Rohdaten
2. vereinheitlichte Processed Datasets
3. Run-Artefakte pro `system × target × model × cp_method`
4. Orchestration-Index und globale Workload-Summary

Wichtigste Übergabe an Teil B:

- **`run_manifest.csv` + `metrics_per_sample.csv`**
