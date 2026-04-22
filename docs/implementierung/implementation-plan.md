---
source: ".cursor/plans/bachelorarbeit_implementierungsplan_3ae48ccf.plan.md"
note: "Kopie des aktuellen Implementierungsplans zur besseren Auffindbarkeit in der Projektdokumentation."
---

# Implementierungsplan: Daten-Import & ML+UQ Pipeline

## Bewertung deines Ansatzes (mit Verbesserungen)

- **Grundstruktur passt**: Erst Import/Standardisierung existierender Messdaten → schnelle RQ1-Resultate. Das ist in deinem Plan vorgesehen und wird auch durch die Referenzartefakte gestützt (Mühlbauer: saubere `config_id`-Joins; Lesoil: pro Input eine CSV).
- **Wichtigste Verbesserung**: Definiere früh ein **kanonisches Datenschema** (IDs, Targets, Feature-Typen, Metadaten) und baue Importer darum herum. Dann bleibt deine Pipeline stabil, auch wenn später neue Systeme/Workloads dazukommen.
- **Notebook vs. Python-Module (warum Notebook sinnvoll ist)**: Notebooks sind ideal für „wissenschaftliches Arbeiten“ (Narrativ + Code + Plots + Zwischenergebnisse, schnelle Iteration, reproduzierbare Ergebnis-Cells). Für Robustheit solltest du aber **alle wiederverwendbaren Teile** (Importer, Splits, CP, Metriken, Plot-Funktionen) in **Python-Dateien** auslagern und das Notebook nur als Orchestrierung/Report nutzen.
- **RQ2 im Blick behalten, aber nicht blockieren**: Dein Feedback-Dokument legt nahe, RQ2 eher als späteres Zusatzkapitel zu behandeln. Der Plan unten priorisiert deshalb RQ1 sauber, und schafft gleichzeitig die technische Basis, damit RQ2 später “nur” neue Workloads/Daten + Auswertungen sind.

## Leitplanken (aus Repo-Regeln)

- **Keine Änderungen** in Referenzordnern (`input_sensitivity/`, `Lesoil Arbeit/`, `Mühlbauer Arbeit/`, `Masterthesis-Pipeline/`, `SPLConqueror/`).
- Eigener Code entsteht unter **`Coding/BachelorarbeitEZ/`**.
- Reproduzierbarkeit: Seeds/Versionen/Metadaten konsequent loggen.
- **Dokumentation (Pflicht)**: Jede eigene Implementierung wird zusätzlich unter **`Coding/BachelorarbeitEZ/docs/implementierung/`** dokumentiert (Was/Warum/Wie, Inputs/Outputs, Parameter, Repro, Limitations/Open Questions).

## Ziel-Architektur (minimal, aber skalierbar)

- **Eigene Artefakte unter**: `Coding/BachelorarbeitEZ/`
  - `src/` (Importer, Schema, Splits, CP, Metrics, Plots)
  - `notebooks/` (RQ1-Pipeline-Notebook, später RQ2)
  - `data/` (optional; ideal: nur “processed”/abgeleitete Files, Raw bleibt in Referenzordnern)
  - `results/` (CSV/JSON Metriken, Figures)

### Kanonisches Datenschema (Vorschlag)

Eine „lange Tabelle“ (ein Datensatz pro Messpunkt), wobei die **Zielmetriken als benannte Spalten erhalten bleiben** (kein generisches `y` im Datenbestand):

- **IDs**: `system`, `workload_id`, `config_id` (oder `config_signature` falls keine ID existiert), `run_id` (optional)
- **Features (X)**: Konfigurationsoptionen als Spalten (0/1 oder numerisch), optional Workload-Features (nur wenn du sie bewusst nutzt)
- **Targets/Metriken (wide)**: z.B. `time`, `ops`, `throughput`, `cps`, `conflicts`, `reductions`, … (je nach System verfügbar). Die Pipeline wählt die Zielspalte über einen Parameter **`target_col`**.
- **Meta**: `source` (muehlbauer/lesoil), `units` (falls bekannt), `notes` (z.B. Timeout-Encoding)

Praktische Konsequenz:

- Importer schreiben **alle vorhandenen Metrikspalten** (oder eine definierte Subset-Auswahl) in `processed/*`.
- Die ML-Pipeline läuft pro System/Workload über `(target_col in allowed_targets[system])` oder du wählst gezielt eine Metrik für einen Run.

## Schritt 1: Datenerhebung – Import & Standardisierung

### 1.1 Start: Mühlbauer / jump3r

- **Quelle (read-only)**: `Coding/Mühlbauer Arbeit/.../dashboard/resources/jump3r/measurements.csv` + `sample.csv`.
- **Import-Logik**:
  - Join über **`config_id`**.
  - Setze `system="jump3r"`, `workload_id` aus `workload`, und behalte die Metrikspalte **`time`** als Zielkandidat (kein Umbenennen zu `y`).
  - Typisierung/Encoding prüfen (binär vs numerisch; konsistente dtypes).
- **Data-Quality Checks (Pflicht, damit CP/Stats belastbar sind)**:
  - Vollständigkeit: Anzahl `config_id` in sample vs measurements; Missing Kombinationen `config_id×workload` dokumentieren.
  - Duplicate rows: prüfen und definieren, ob du aggregierst (Median/Mittel) oder Duplikate als Messwiederholung behandelst.
  - Outlier/Timeout: falls vorhanden, klare Regel (filtern vs. als Missing).
- **Output**: `processed/jump3r.parquet` (oder CSV) + `processed/jump3r_metadata.json` (Quelle, Importdatum, Spalten, Checks).

### 1.2 Danach: Lesoil / lingeling

- **Quelle (empfohlen, read-only)**: `Coding/input_sensitivity/data/lingeling/*.csv` (ein CSV pro Input/Workload).
- **Import-Logik**:
  - `workload_id` aus Dateiname.
  - `config_id` aus `configurationID`.
  - Metrikspalten (`conflicts`, `cps`, `reductions`) beibehalten; für die Pipeline später `target_col` wählen und **diese Wahl dokumentieren** (pro Analyse-Run).
- **Fallstrick (wichtig)**: Zero-Vektoren (`conflicts=0`, `cps=0`) können Timeout/Fehler bedeuten → zuerst Häufigkeit analysieren und Regel definieren.
- **Output**: `processed/lingeling.parquet` + Metadaten.

## Schritt 2: ML-Pipeline (RQ1): Modelle + Conformal Prediction

### 2.1 Trainingsprotokoll (entscheidend für saubere Aussagen)

- **Workload-separat als Default**: Für jeden `workload_id` trainierst du ein Modell auf Daten dieses Workloads und berechnest UQ-Metriken. Das passt direkt zu RQ1 („Variieren Unsicherheiten zwischen Workloads?“) und vermeidet Vermischung.
- **Splits pro Workload**:
  - Reproduzierbarer Split (fester Seed) in Train/Calib/Test.
  - Bei kleinen N: K-fold/CV-Ansatz.

### 2.2 Basismodelle

- **LinearRegression** und **RandomForestRegressor** (wie im Plan).
- Einheitliche Preprocessing-Regeln (z.B. kategoriale Spalten wie `format` später; für jump3r/lingeling voraussichtlich primär numerisch/binär).

### 2.3 Conformal Prediction Varianten

- **CV+** als robustes Default (passt zu Feedback: „Cross-Validation und Localized“).
- **Localized Conformal Prediction** als zweite Variante für „feature-abhängige“ Unsicherheit (Konfigurationslokalität). Implementationsentscheidung: lokal nach Feature-Distanz/Neighbors (und dokumentieren, welches Distanzmaß du verwendest).
- Wichtig: CP-Design strikt am Split-Protokoll festmachen (keine Leakage).

### 2.4 Output-Artefakte pro Workload & Modell

- `predictions.csv`: `target_col`, `y_true`, `y_pred`, `pi_lower`, `pi_upper`, IDs (`system`, `workload_id`, `config_id`).
- `metrics.json`: Coverage, mittlere Intervallbreite, MAPE/MAE, ggf. weitere.
- `run_metadata.json`: Seeds, Versionsinfos, Hyperparameter.

## Schritt 3: Auswertung/Analyse (RQ1)

### 3.1 Kernmetriken

- **Unsicherheit**: Coverage, Intervallbreite (mean/median, ggf. quantiles), ggf. FSC (wie in deinem Plan).
- **Accuracy**: MAPE (oder MAE, wenn sinnvoller für Skalen/Nullwerte).

### 3.2 Vergleiche zwischen Workloads

- Workload-Level Aggregation: pro Workload eine Metrik-Zeile, dann Workload-Vergleiche.
- **Statistik** (wie im Plan): Spearman, Wilcoxon (nur wenn Paarung/Annahmen passen; sonst alternative Tests dokumentieren).
- Optional: Workload-Clustering über Unsicherheitsprofile (erst wenn RQ1-Basis steht).

### 3.3 Plots

- Pro Workload: Pred-vs-True mit Intervallen; Intervallbreite vs True/Pred.
- Cross-Workload: Boxplots/Violinplots der Intervallbreite; Heatmaps der Workload-Ähnlichkeit (z.B. auf Metrik-Vektoren).

## Schritt 4 (später): Vorbereitung für eigene Neumessungen / RQ2

- Erst wenn Import + RQ1-Pipeline stabil sind.
- Fokus: Workload-Parameterisierung (metrische Variation) und Messdesign; Messzeit realistisch planen (Feedback Stefan).

## Mermaid: Datenfluss (high level)

```mermaid
flowchart TD
  rawMuehlbauer[Raw_Muehlbauer_jump3r_CSV] --> importM[Importer_Muehlbauer]
  rawLesoil[Raw_Lesoil_lingeling_CSVs] --> importL[Importer_Lesoil]

  importM --> processed[(Processed_Dataset)]
  importL --> processed

  processed --> split[Split_PerWorkload]
  split --> train[Train_Models_LR_RF]
  train --> cp[ConformalPrediction_CVPlus_Localized]
  cp --> eval[Evaluate_Metrics]
  eval --> results[(Results_CSV_JSON_Figures)]
```

