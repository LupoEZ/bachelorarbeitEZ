# Datenfluss der Analyse-Pipeline

Dieses Dokument beschreibt den aktuellen End-to-End-Datenfluss in
`BachelorarbeitEZ/pipeline/`.

Ziel ist nicht, den Python-Code im Detail nachzuerzählen, sondern die
**Datenformate**, **Übergaben** und **Artefakte** so zu erklären, dass neue
Entwickler und Code-Agenten schnell verstehen:

- welche Daten woher kommen,
- wie sie vereinheitlicht werden,
- welche internen Tabellen und Objekte entstehen,
- welche CSV/JSON-Dateien auf dem Weg geschrieben werden,
- und welche Artefakte am Ende die Grundlage für die eigentliche Analyse sind.

## Kurzüberblick

Der Datenfluss ist aktuell:

1. Rohdaten pro Softwaresystem
2. Import in ein gemeinsames internes CSV-Format
3. Laden dieser verarbeiteten Datensätze im Notebook als `datasets`
4. Pro `system × target × model × cp_method` ein Pipeline-Run
5. Schritt 4 schreibt pro Run die Rohartefakte:
   - `predictions_test.csv`
   - `experiment_per_workload.csv`
   - `run_metadata.json`
6. Schritt 5 berechnet daraus zentrale Metrikartefakte:
   - `metrics_per_sample.csv`
   - `metrics_per_workload.csv`
   - `metrics/metrics_summary.json`
7. Im Notebook Aggregation aller `metrics_per_workload.csv` zu `metrics_all`
8. Ein separates Plot-Notebook nutzt `metrics_per_sample.csv` und
   `metrics_per_workload.csv` fuer interaktive Visualisierung und spaetere Tabellen
   und speichert die erzeugten Figuren wieder in die jeweiligen `figures/`-Ordner

## 1. Rohdaten der Softwaresysteme

Aktuell unterstützt die Pipeline vier Systeme:

- `jump3r`
- `lingeling`
- `postgresql`
- `xz`

Diese Systeme haben unterschiedliche Rohformate. Die Importer bringen sie auf
ein gemeinsames internes Schema.

### 1.1 Rohdaten `jump3r`

Rohdateien:

- `BachelorarbeitEZ/pipeline/data/raw/jump3r/measurements.csv`
- `BachelorarbeitEZ/pipeline/data/raw/jump3r/sample.csv`

#### `measurements.csv`

Diese Datei enthält die Messwerte pro Kombination aus Workload und Konfiguration.

Beispiel:

```text
time,workload,config_id
16.15,beethoven.wav,1
3.64,dual-channel.wav,1
6.55,helix.wav,1
```

Bedeutung:

- `time`: Zielgröße, die später vorhergesagt werden soll
- `workload`: Eingabe/Audio-Datei
- `config_id`: Verweis auf eine Konfiguration in `sample.csv`

#### `sample.csv`

Diese Datei enthält die eigentlichen Konfigurationsoptionen pro `config_id`.

Beispiel:

```text
NoRes,NoReplayGain,Downmix,ReplayGainFast,...,config_id,Resampling,CBR,VBRRange
False,True,False,False,...,1,44,8,0
False,False,False,False,...,2,48,160,0
False,True,False,False,...,3,44,8,2
```

Bedeutung:

- boolesche und numerische Konfigurationsoptionen
- `config_id` ist der Join-Schlüssel zu `measurements.csv`

### 1.2 Rohdaten `lingeling`

Rohformat:

- `BachelorarbeitEZ/pipeline/data/raw/lingeling/*.csv`

Hier existiert **eine CSV pro Workload**. Der Dateiname wird später zur
`workload_id`.

Beispiel aus `mp1-rubikcube101.csv`:

```text
configurationID,--boost,--carduse,--decompose,--gluescale,...,conflicts,cps,reductions
0,1,3,0,2,..., 90678 , 9009.5 , 20
1,1,3,0,1,..., 86620 , 8600.7 , 20
10,0,2,0,2,..., 90939 , 9022.6 , 19
```

Bedeutung:

- `configurationID`: Konfigurations-ID innerhalb dieses Systems
- `--...`: Feature-/Optionsspalten
- `conflicts`, `cps`, `reductions`: mögliche Zielgrößen

Wichtige Besonderheit:

- Manche Workloads enthalten Zeilen mit `conflicts = cps = reductions = 0`
- diese werden im Import standardmäßig als fehlende Messwerte interpretiert

## 2. Vereinheitlichung in ein internes Format

Die Vereinheitlichung passiert in:

- `data_import/import_jump3r.py`
- `data_import/import_lingeling.py`
- `data_import/import_postgresql.py`
- `data_import/import_xz.py`

Ziel ist ein **kanonisches Processed Dataset** pro System.

### 2.1 Gemeinsames Zielschema

Ein verarbeiteter Datensatz enthält mindestens:

- `system`
- `source`
- `workload_id`
- `config_id`
- eine oder mehrere `metric_columns` als Targets
- `feature_columns` für das Modell
- optional `context_columns` für spätere Analysen

Die eigentliche Schema-Basis liegt in `utils/schema.py`.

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
- `time` als Zielspalte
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

Nach dem Import gibt es pro System genau zwei zentrale Dateien:

- `<system>.csv`
- `<system>_metadata.json`

Für die aktuellen Systeme:

- `BachelorarbeitEZ/pipeline/data/processed/jump3r.csv`
- `BachelorarbeitEZ/pipeline/data/processed/jump3r_metadata.json`
- `BachelorarbeitEZ/pipeline/data/processed/lingeling.csv`
- `BachelorarbeitEZ/pipeline/data/processed/lingeling_metadata.json`
- `BachelorarbeitEZ/pipeline/data/processed/postgresql.csv`
- `BachelorarbeitEZ/pipeline/data/processed/postgresql_metadata.json`
- `BachelorarbeitEZ/pipeline/data/processed/xz.csv`
- `BachelorarbeitEZ/pipeline/data/processed/xz_metadata.json`

### 3.1 Was ist `jump3r.csv` / `lingeling.csv` / `postgresql.csv` / `xz.csv`?

Diese Dateien sind die **kanonischen System-Datensätze**, mit denen die
eigentliche Pipeline arbeitet.

Sie sind:

- bereits vereinheitlicht,
- bereits typisiert,
- bereits mit festen ID-Spalten versehen,
- und enthalten alle Modell-Features, die möglichen Targets und optionalen Analyse-Kontext.

Man kann sie als den **offiziellen Input der Analysepipeline** verstehen.

### 3.2 Was ist in `*_metadata.json`?

Diese Dateien liefern die notwendigen Metadaten zum jeweiligen Datensatz.

Wichtige Bereiche:

- `columns.id_columns`
- `columns.metric_columns`
- `columns.feature_columns`
- optional `columns.context_columns`
- `quality_checks`
- `raw_paths`
- `output_paths`
- `notes`

Besonders wichtig für die Pipeline ist:

- `columns.feature_columns`
- optional `columns.context_columns`

Nur diese Liste definiert, welche Spalten als Modell-Features verwendet werden.
`context_columns` wie `workload_ladder` werden nicht trainiert, aber in Schritt 4/5
an die Artefakte weitergegeben.

Beispiel `jump3r_metadata.json`:

```json
{
  "system": "jump3r",
  "source": "muehlbauer",
  "columns": {
    "id_columns": ["system", "source", "workload_id", "config_id"],
    "metric_columns": ["time"],
    "feature_columns": [
      "NoRes",
      "NoReplayGain",
      "Downmix",
      "ReplayGainFast",
      "MidSideStereo"
    ]
  }
}
```

Beispiel `lingeling_metadata.json`:

```json
{
  "system": "lingeling",
  "source": "lesoil",
  "columns": {
    "id_columns": ["system", "source", "workload_id", "config_id"],
    "metric_columns": ["conflicts", "cps", "reductions"],
    "feature_columns": [
      "--boost",
      "--carduse",
      "--decompose",
      "--gluescale",
      "--lkhd"
    ]
  },
  "notes": {
    "zero_vector_as_missing": true
  }
}
```

## 4. Laden im Notebook: Was ist `datasets`?

Im Notebook `orchestration.ipynb` werden die verarbeiteten Datensätze in Schritt 2
geladen:

- `load_processed(processed_csv=..., metadata_json=...)`

Ergebnis ist ein Dictionary:

```python
datasets = {
    "jump3r": {"df": df_sys, "meta": meta_sys},
    "lingeling": {"df": df_sys, "meta": meta_sys},
    "postgresql": {"df": df_sys, "meta": meta_sys},
}
```

Bedeutung:

- `datasets[system]["df"]`
  ist der vollständige verarbeitete Datensatz als Pandas-DataFrame
- `datasets[system]["meta"]`
  ist die passende Metadatenstruktur als Python-`dict`

Damit ist `datasets` der zentrale **interne Übergabepunkt** zwischen Importphase
und eigentlicher Modell-/UQ-Pipeline.

## 5. Konfiguration vor dem eigentlichen Run

Im Notebook werden danach die globalen Run-Parameter gebaut:

- `SplitSpec`
- `CvPlusSpec`
- `SYSTEM_CONFIG`
- `MODELS`
- `CP_METHODS`

Aktuell:

- Modelle:
  - `linear_regression`
  - `random_forest`
- CP-Methode:
  - `cv_plus`

Wichtig:

- `linear_regression` wird in `ml.py` als `Lasso` umgesetzt
- `random_forest` wird als `RandomForestRegressor` umgesetzt
- der Standard-Split im Notebook verwendet einen globalen `config_id`-Split, damit
  Test-Konfigurationen möglichst workload-übergreifend vergleichbar bleiben

## 6. Was passiert in `run_pipeline(...)`?

Ein einzelner Run ist eine Kombination aus:

- `system`
- `target_col`
- `model`
- `cp_method`

Das Notebook iteriert über diese Kombinationen und ruft pro Kombination
`run_pipeline(...)` auf.

### 6.1 Interne Verarbeitung pro Workload

Innerhalb von `run_pipeline(...)` wird nicht ein großes Modell über alle
Workloads trainiert, sondern:

- jeder `workload_id` wird separat betrachtet
- pro Workload wird ein eigenes Modell trainiert
- pro Workload werden eigene Testvorhersagen und Intervallmetriken erzeugt

Verarbeitungsschritte pro Workload:

1. Slice auf einen Workload
2. `dropna` auf Target, Feature-Spalten und `config_id`
3. Skip, falls danach weniger als 20 Samples übrig sind
4. train/test-Split
5. Modelltraining
6. CV+-Prediction-Intervals
7. Sammlung der **Rohvorhersagen** für CSV-Artefakte

Der Split kann dabei in zwei Modi laufen:

- `row_random`: bisheriges Verhalten, jeder Workload wird zeilenbasiert separat gesplittet
- `config_id_global`: einmalige globale Aufteilung der `config_id` pro Run; jeder
  Workload verwendet dann möglichst dieselben Train-/Test-Konfigurationen, soweit
  sie für diesen Workload vorhanden sind

## 7. Welche internen Datenformate entstehen dabei?

### 7.1 `predictions_df`

In `pipeline.py` wird pro Run ein DataFrame `predictions_df` erzeugt.

Granularität:

- **eine Zeile pro Test-Sample**

Typische Spalten:

- `system`
- `source`
- `workload_id`
- optional `workload_ladder`
- `config_id`
- `model`
- `cp_method`
- `target_col`
- `alpha`
- `y_true`
- `y_pred`
- `pi_lower`
- `pi_upper`

Dieses DataFrame ist der detaillierteste **Sample-Level-Rohdatenträger** der Pipeline.

### 7.2 `experiment_per_workload_df`

Zusätzlich entsteht in `pipeline.py` pro Run `experiment_per_workload_df`.

Granularität:

- **eine Zeile pro Workload**

Typische Spalten:

- `system`
- `source`
- `workload_id`
- optional `workload_ladder`
- `model`
- `cp_method`
- `target_col`
- `alpha`
- `n_total_before_dropna`
- `n_total_after_dropna`
- `n_train`
- `n_test`
- `status`
- `reason`

Diese Datei hält den Workload-Kontext aus Schritt 4 getrennt von den
Sample-Level-Rohdaten.

### 7.3 `metrics_per_sample_df`

In `metrics.py` wird anschließend pro Run `metrics_per_sample_df` erzeugt.

Granularität:

- **eine Zeile pro Test-Sample**

Wichtig:

- es übernimmt die Sample-Level-Rohspalten aus `predictions_df`
- es ergänzt zentral berechnete Sample-Metriken
- optionale Kontextspalten wie `workload_ladder` bleiben erhalten

Typische zusätzliche Spalten:

- `abs_error`
- `APE`
- `interval_width`
- `Inter`
- `Inter_y_true`
- `covered`
- optional `analysis_workload_ladder` für auswertungsspezifische Gruppierungen

### 7.4 `metrics_per_workload_df`

Ebenfalls in `metrics.py` entsteht daraus `metrics_per_workload_df`.

Granularität:

- **eine Zeile pro Workload**

Typische Spalten:

- `system`
- `source`
- `workload_id`
- optional `workload_ladder`
- `model`
- `cp_method`
- `target_col`
- `alpha`
- `n_total_before_dropna`
- `n_total_after_dropna`
- `n_train`
- `n_test`
- `coverage`
- `mean_interval_width`
- `median_interval_width`
- `mean_inter`
- `median_inter`
- `mean_inter_y_true`
- `median_inter_y_true`
- `mae`
- `mape`

## 8. Welche externen Dateien entstehen pro Run?

Für jeden Run-Ordner unter
`BachelorarbeitEZ/pipeline/results/<system>/<target_col>/<model>/<cp_method>/`
werden heute schrittweise geschrieben:

- Schritt 4:
  - `predictions_test.csv`
  - `experiment_per_workload.csv`
  - `run_metadata.json`
- Schritt 5:
  - `metrics_per_sample.csv`
  - `metrics_per_workload.csv`
  - `metrics/metrics_summary.json`

### 8.1 `predictions_test.csv`

Das ist die Datei-Version von `predictions_df`.

Bedeutung:

- enthält alle Testvorhersagen
- enthält die Prediction Intervals pro Testpunkt
- enthält `config_id`, sodass gleiche Konfigurationen über Workloads hinweg
  ausgerichtet werden können
- enthält optionale Kontextspalten wie `workload_ladder`

Diese Datei ist der **wichtigste Rohdatenträger für spätere Metrikberechnungen**,
weil sie die feinste experimentelle Auflösung enthält.

### 8.2 `experiment_per_workload.csv`

Das ist die Datei-Version von `experiment_per_workload_df`.

Bedeutung:

- enthält den Workload-Kontext aus Schritt 4
- hält Datenmengen und Split-Größen auf der richtigen Granularität
- ist die Brücke zwischen Schritt 4 und den Workload-Aggregationen in Schritt 5

### 8.3 `metrics_per_sample.csv`

Das ist die Datei-Version von `metrics_per_sample_df`.

Bedeutung:

- enthält alle Rohspalten aus `predictions_test.csv`
- ergänzt Sample-Metriken wie `APE`, `interval_width`, `Inter`, `Inter_y_true`
  und `covered`
- kann zusätzlich auswertungsspezifische Kontextspalten wie
  `analysis_workload_ladder` enthalten
- ist die zentrale Eingabedatei fuer das nachgelagerte Plotting-Notebook
- macht damit auch Leiter-Zuordnungen direkt auf Sample-Ebene verfügbar

Aus ihr kann man:

- Fehler- und Unsicherheitsmetriken auf Sample-Ebene direkt lesen
- neue Visualisierungen bauen, ohne Schritt 4 erneut auszuführen
- spätere Workload-Aggregationen oder paarweise Analysen vorbereiten

### 8.4 `metrics_per_workload.csv`

Das ist die Datei-Version von `metrics_per_workload_df`.

Bedeutung:

- kompakte Workload-Level-Zusammenfassung
- gut für Vergleiche auf Workload-Ebene
- direkt geeignet für Tabellen wie Coverage, MAPE sowie mittlere prozentuale
  Intervallbreite relativ zu `y_pred` oder `y_true`

### 8.5 `run_metadata.json`

Diese Datei dokumentiert den Run selbst.

Sie enthält u. a.:

- Zeitstempel
- `spec`
- `model`
- `cp_method`
- tatsächlich verwendete `feature_columns`
- Pfade der geschriebenen CSVs
- Umgebungsinformationen (`python`, `numpy`, `pandas`, `sklearn`, `mapie`)

Diese Datei ist wichtig für Reproduzierbarkeit und Provenance, aber nicht der
eigentliche Analyse-Datenträger.

## 9. Was ist `metrics_all` im Notebook?

Im Notebook werden in Schritt 5 nach allen Runs alle `metrics_per_workload.csv`
zu `metrics_all` zusammengeführt.

`metrics_all` ist also:

- die notebook-seitige Aggregation aller `metrics_per_workload.csv`
- über alle Systeme, Targets und Modelle hinweg
- weiterhin auf **Workload-Ebene**

Wichtiger Punkt:

- `metrics_all` enthält **nicht** die Test-Samples selbst
- `metrics_all` enthält **pro Run und pro Workload genau eine verdichtete Zeile**

Eine Zeile in `metrics_all` bedeutet also sinngemäß:

> "Für dieses System, dieses Modell, dieses Target und diesen Workload sieht das
> Ergebnis auf dem Testset so aus."

Damit ist `metrics_all` die zentrale Notebook-Tabelle für schnelle Übersichten
und Vergleiche.

Man kann es als die **globale Workload-Level-Summary aller Runs** verstehen.

### 9.1 Welche Spalten hat `metrics_all`?

`metrics_all` übernimmt das Format von `metrics_per_workload.csv`.
Typische Spalten sind:

- Run-Kontext:
  - `system`
  - `source`
  - `workload_id`
  - `model`
  - `cp_method`
  - `target_col`
  - `alpha`
- Datenmengen:
  - `n_total_before_dropna`
  - `n_total_after_dropna`
  - `n_train`
  - `n_test`
- Ergebniskennzahlen:
  - `coverage`
  - `mean_interval_width`
  - `median_interval_width`
  - `mean_inter`
  - `median_inter`
  - `mean_inter_y_true`
  - `median_inter_y_true`
  - `mae`
  - `mape`

### 9.2 Beispiel-Format von `metrics_all`

Ein Ausschnitt kann z. B. so aussehen:

```text
system,source,workload_id,model,cp_method,target_col,alpha,n_total_before_dropna,n_total_after_dropna,n_train,n_test,coverage,mean_interval_width,median_interval_width,mean_inter,median_inter,mean_inter_y_true,median_inter_y_true,mae,mape
jump3r,muehlbauer,beethoven.wav,linear_regression,cv_plus,time,0.1,4196,4196,3356,840,0.8988095238095238,9.907944554948651,9.913099006467132,<mean_inter>,<median_inter>,<mean_inter_y_true>,<median_inter_y_true>,2.218551618884096,0.25778849226912354
jump3r,muehlbauer,dual-channel.wav,linear_regression,cv_plus,time,0.1,4196,4196,3356,840,0.905952380952381,2.711897686291482,2.711880799755476,<mean_inter>,<median_inter>,<mean_inter_y_true>,<median_inter_y_true>,0.5967294738616797,0.23170646149795823
jump3r,muehlbauer,helix.wav,linear_regression,cv_plus,time,0.1,4196,4196,3356,840,0.9154761904761904,5.077431147355174,5.077464108842699,<mean_inter>,<median_inter>,<mean_inter_y_true>,<median_inter_y_true>,1.060763254703884,0.2445917368156141
```

So liest man diese Tabelle:

- jede Zeile steht für **einen Workload**
- alle Kennzahlen beziehen sich auf das **Testset dieses Workloads**
- `coverage`, `mean_interval_width`, `mean_inter` und `mean_inter_y_true`
  beschreiben die Unsicherheitsqualität
- `mae` und `mape` beschreiben die Punktvorhersagequalität

### 9.3 Warum ist `metrics_all` praktisch nützlich?

`metrics_all` ist die richtige Tabelle, wenn man Fragen stellen will wie:

- Welches Modell ist für `jump3r` im Mittel stabiler?
- Welche `lingeling`-Workloads haben besonders breite Intervalle?
- Unterscheiden sich Targets eines Systems deutlich in Coverage oder Fehlermaß?

Typisch ist `metrics_all` nützlich für:

- Vergleiche von `jump3r` vs `lingeling`
- Vergleiche von `linear_regression` vs `random_forest`
- Vergleiche der Zielgrößen innerhalb eines Systems
- kompakte globale Workload-Level-Sicht aller erfolgreich berechneten Runs

## 10. Was ist das eigentliche Endresultat der Pipeline?

Das hängt davon ab, was genau mit "Analyse" gemeint ist.

### 10.1 Für die eigentliche Weiteranalyse

Der wichtigste Datenträger ist:

- `metrics_per_sample.csv`

Warum?

- höchste inhaltlich nutzbare Auflösung nach Schritt 5
- enthält sowohl Rohdaten als auch berechnete Sample-Metriken
- darauf baut `analysis.py` seine nachgelagerten Analysen

Wenn du später neue Analysen oder Visualisierungen bauen willst, ist das in der
Regel die wichtigste Basisdatei.

### 10.2 Für kompakte Run-Vergleiche

Die wichtigste verdichtete Tabelle ist:

- `metrics_per_workload.csv`

und notebook-übergreifend:

- `metrics_all`

Diese sind die richtige Basis, wenn du bereits auf Workload-Level vergleichen
willst und keine Sample-Level-Daten mehr brauchst.

### 10.3 Fuer die nachgelagerte Plot-Erstellung

Das separate Notebook `Plotting.ipynb` liest `metrics_per_sample.csv` und
`metrics_per_workload.csv` direkt ein.

Dadurch gilt:

- das Notebook ist nach Softwaresystemen gegliedert
- pro System werden alle im `run_manifest.csv` vorhandenen Runs geladen
- der Plot-Code liegt direkt bei der jeweiligen Visualisierung oder in
  systemspezifischen Hilfsfunktionen
- erzeugte Figuren werden direkt in
  `results/<system>/<target_col>/<model>/<cp_method>/figures/` gespeichert

Fuer PostgreSQL kommt zusaetzlich hinzu:

- die Plot-Erstellung erfolgt pro `workload_ladder`
- einzelne Plot-Zellen erzeugen dadurch mehrere Figuren, aktuell je eine pro
  Ladder
- vor dem Plotting werden Workloads entfernt, denen innerhalb ihrer
  `workload_ladder` eine oder mehrere `config_id` fehlen, damit Heatmaps und
  Clustermaps nur auf vollstaendigen Matrizen basieren

Fuer XZ kommt zusaetzlich hinzu:

- in Schritt 5 wird fuer die Auswertung eine eigene Spalte
  `analysis_workload_ladder` erzeugt
- `can_base` wird dort zu `can_lodo`
- `sil_base` wird dort zu `sil_loco` und `sil_lofo` expandiert
- dadurch kann eine Sample-Zeile in den Metrikartefakten mehrfach auftreten,
  wenn sie fuer mehrere Vergleichsleitern relevant ist
- das Plotting fuer XZ verwendet diese Analyse-Leiter statt der urspruenglichen
  `workload_ladder`

Die eigentliche fachliche Primaerbasis bleibt aber `metrics_per_sample.csv`.

## 11. Praktische Orientierung: Welche Datei lese ich wofür?

- Rohformat eines Systems verstehen:
  - `pipeline/data/raw/jump3r/*`
  - `pipeline/data/raw/lingeling/*.csv`
- verarbeitete Standardform verstehen:
  - `pipeline/data/processed/jump3r.csv`
  - `pipeline/data/processed/lingeling.csv`
- wissen, welche Spalten Modell-Features sind:
  - `*_metadata.json`
- globalen Notebook-Zwischenstand verstehen:
  - `datasets`
  - `metrics_all`
- kompletten Run auf Sample-Ebene analysieren:
  - `metrics_per_sample.csv`
- kompletten Run auf Workload-Ebene analysieren:
  - `metrics_per_workload.csv`

## Fazit

Die Pipeline trennt sauber zwischen:

- **systemspezifischen Rohdaten**
- **vereinheitlichten Processed Datasets**
- **internen Notebook-Strukturen**
- **Run-Artefakten pro Kombination aus System, Modell und Target**

Die zwei wichtigsten Analyseebenen sind:

- `metrics_per_sample.csv` als feingranulare Basis
- `metrics_per_workload.csv` bzw. `metrics_all` als verdichtete Workload-Level-Sicht

Wenn man diesen Übergang versteht, ist der Rest des Codes deutlich leichter zu
navigieren.
