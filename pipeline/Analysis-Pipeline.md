# Analyse-Teil der Pipeline

Dieses Dokument beschreibt den aktuellen **Analyse-Teil** der Pipeline in
`BachelorarbeitEZ/pipeline/`.

Gemeint ist hier der Teil **nach** dem eigentlichen Modelltraining und nach der
Erzeugung von Prediction Intervals. Der Fokus liegt auf:

- Schritt 5 im Notebook `orchestration.ipynb`
- dem Modul `analysis.py`
- den aktuell erzeugten Analyse-Artefakten in `BachelorarbeitEZ/pipeline/results/`
- und der Frage, was die Pipeline derzeit überhaupt als "Analyse" macht

## Kurzfassung

Die aktuelle Analyse ist eine **Post-Run-Analyse pro Run-Ordner**.

Sie nimmt die bereits erzeugte Datei `predictions_test.csv` und leitet daraus
weitere Metriken auf **Sample-Ebene** ab. Danach werden diese Metriken
**pro Workload aggregiert** und als CSV-Dateien gespeichert. Zusätzlich werden
diagnostische Boxplots erzeugt.

Die Analyse macht aktuell:

- keine neuen Modellfits
- keine neue Unsicherheitsquantifizierung
- keine paarweisen Workload-Vergleiche
- keine statistischen Tests zwischen Workloads

Sie macht aktuell:

- Ableitung zusätzlicher Fehler-/Coverage-Spalten
- Aggregation pro Workload
- Boxplots pro Workload
- Zusammenfassung der erzeugten Artefakte

## 1. Wo startet die Analyse?

Im Notebook `orchestration.ipynb` in Schritt 5:

```python
from analysis import AnalysisSpec, analyze_run_dir

analysis_spec = AnalysisSpec(
    value_cols=["interval_width", "abs_error", "ape", "covered"],
    workload_col="workload_id",
    boxplot_chunk_size=20,
)

analysis_summaries: list[dict[str, Any]] = []
for run_dir in run_dirs:
    res = analyze_run_dir(run_dir=run_dir, spec=analysis_spec)
    analysis_summaries.append({
        "run_dir": str(run_dir),
        "summary_json": res.get("summary_json"),
        "metrics": res.get("metrics"),
    })
```

Wichtige Konsequenz:

- die Analyse läuft **für jeden Run-Ordner separat**
- ein Run-Ordner ist bereits eindeutig durch
  - `system`
  - `model`
  - `cp_method`
  - `target_col`
  bestimmt

Ein typischer Run-Ordner ist z. B.:

- `results/jump3r/time/linear_regression/cv_plus/`
- `results/lingeling/cps/random_forest/cv_plus/`

## 2. Welchen Input bekommt `analysis.py`?

Der eigentliche Input ist:

- `<run_dir>/predictions_test.csv`

Diese Datei stammt aus `pipeline.run_pipeline(...)`.

Sie enthält Test-Sample-Level-Daten wie:

- `workload_id`
- `config_id`
- `y_true`
- `y_pred`
- `pi_lower`
- `pi_upper`
- `interval_width`

Damit ist `predictions_test.csv` die einzige Pflichtbasis für die aktuelle
Analyse.

## 3. Was macht `analysis.py` genau?

### 3.1 Laden der Predictions

`analyze_run_dir(...)` liest zuerst die Datei `predictions_test.csv`.

Wenn sie nicht existiert, bricht die Analyse für diesen Run mit einem Fehler ab.

### 3.2 Ableitung zusätzlicher Metriken

Danach ergänzt `analysis.py` drei zusätzliche Spalten, sofern die nötigen
Prediction-Spalten vorhanden sind:

- `abs_error = |y_true - y_pred|`
- `ape = |y_true - y_pred| / max(|y_true|, eps)`
- `covered = 1`, wenn `y_true` im Prediction Interval liegt, sonst `0`

Damit arbeitet die Analyse nicht nur mit der bereits vorhandenen
`interval_width`, sondern auch mit Fehler- und Coverage-Sicht auf Sample-Ebene.

### 3.3 Auswahl der zu analysierenden Metriken

Aktuell übergibt das Notebook diese vier Metriken:

- `interval_width`
- `abs_error`
- `ape`
- `covered`

Das heißt:

- Unsicherheit wird über `interval_width` betrachtet
- Punktvorhersagefehler werden über `abs_error` und `ape` betrachtet
- Intervalltreffer werden über `covered` betrachtet

### 3.4 Aggregation pro Workload

Für jede dieser Metriken bildet `analysis.py` pro `workload_id` eine
Zusammenfassung mit:

- `count`
- `mean`
- `median`
- `std`
- `min`
- `max`

Das Ergebnis ist immer eine CSV-Datei unter:

- `analysis/workload_aggregate_<metric>.csv`

### 3.5 Erzeugung von Boxplots

Für alle Metriken außer `covered` werden zusätzlich Boxplots geschrieben.

Warum nicht für `covered`?

- `covered` ist eine binäre 0/1-Spalte
- dafür ist die Aggregation meist informativer als ein Boxplot

Wenn es viele Workloads gibt, teilt `analysis.py` die Boxplots in mehrere
Dateien auf.

Das ist besonders bei `lingeling` wichtig, weil dort sehr viele Workloads
analysiert werden.

### 3.6 Schreiben einer Zusammenfassung

Zum Schluss entsteht:

- `analysis/analysis_summary.json`

Diese Datei listet auf:

- welcher Run analysiert wurde
- welche Workloads enthalten waren
- welche Metriken analysiert wurden
- wo die erzeugten CSVs und PNGs liegen

## 4. Welche Dateien entstehen durch die Analyse?

Pro Run entstehen aktuell:

- `analysis/workload_aggregate_interval_width.csv`
- `analysis/workload_aggregate_abs_error.csv`
- `analysis/workload_aggregate_ape.csv`
- `analysis/workload_aggregate_covered.csv`
- `analysis/analysis_summary.json`

Zusätzlich in `figures/`:

- `interval_width_boxplot*.png`
- `abs_error_boxplot*.png`
- `ape_boxplot*.png`

## 5. Was ist das Ergebnisformat der Analyse?

Die Analyse produziert aktuell **keine einzige Master-Tabelle**, sondern
mehrere Artefakte pro Run.

Das wichtigste Analyseformat ist:

- **eine Workload-aggregierte CSV pro Metrik**

Eine Zeile in so einer CSV bedeutet:

> "Für diesen Workload sieht die Verteilung dieser Metrik über alle Test-Samples
> des Runs so aus."

Beispiel für `interval_width`:

```text
workload_id,count,mean,median,std,min,max
beethoven.wav,840,9.90794455494865,9.913099006467132,0.018591107432059467,9.82350872601609,9.945492732465569
dual-channel.wav,840,2.7118976862914823,2.711880799755476,0.006086442302835016,2.692726178239499,2.733552021784976
helix.wav,840,5.077431147355174,5.077464108842699,0.00746652870722818,5.04958425120102,5.0983902242960255
```

Beispiel für `covered`:

```text
workload_id,count,mean,median,std,min,max
beethoven.wav,840,0.8988095238095238,1.0,0.3017604475871893,0.0,1.0
dual-channel.wav,840,0.905952380952381,1.0,0.29206885667325827,0.0,1.0
helix.wav,840,0.9154761904761904,1.0,0.2783374991574051,0.0,1.0
```

Interpretation:

- `count` = Anzahl der Test-Samples für diesen Workload
- `mean` = durchschnittlicher Wert der Metrik über die Test-Samples
- `median` = robuster Mittellage-Wert
- `std`, `min`, `max` = Streuung und Randwerte

Für `covered` ist `mean` gleichzeitig die empirische Coverage des Workloads.

## 6. Was sind die aktuellen Ergebnisse?

Nach aktuellem Stand gibt es Analyse-Ergebnisse für diese Run-Kombinationen:

- `jump3r / linear_regression / cv_plus / time`
- `jump3r / random_forest / cv_plus / time`
- `lingeling / linear_regression / cv_plus / conflicts`
- `lingeling / random_forest / cv_plus / conflicts`
- `lingeling / linear_regression / cv_plus / cps`
- `lingeling / random_forest / cv_plus / cps`
- `lingeling / linear_regression / cv_plus / reductions`
- `lingeling / random_forest / cv_plus / reductions`

### 6.1 Beispiel: `jump3r / linear_regression / cv_plus / time`

Die zugehörige `analysis_summary.json` zeigt:

- analysierte Metriken:
  - `interval_width`
  - `abs_error`
  - `ape`
  - `covered`
- 6 Workloads
- je eine CSV pro Metrik
- je ein Boxplot für `interval_width`, `abs_error` und `ape`

Für `interval_width` ergeben sich z. B.:

- `beethoven.wav`: mittlere Intervallbreite ca. `9.91`
- `dual-channel.wav`: mittlere Intervallbreite ca. `2.71`
- `sweep.wav`: mittlere Intervallbreite ca. `0.30`

Das zeigt bereits: Die Unsicherheit variiert deutlich zwischen den Workloads.

Für `covered` ergeben sich z. B.:

- `beethoven.wav`: Coverage ca. `0.899`
- `dual-channel.wav`: Coverage ca. `0.906`
- `helix.wav`: Coverage ca. `0.915`

Das liegt grob im erwarteten Bereich für `alpha = 0.1`.

### 6.2 Beispiel: `jump3r / random_forest / cv_plus / time`

Ein Ausschnitt aus `workload_aggregate_interval_width.csv`:

```text
workload_id,count,mean,median,std,min,max
beethoven.wav,840,8.447857458336053,8.343438357513929,0.2723991872513141,8.252019698218508,10.161341672077905
dual-channel.wav,840,2.3292170736903803,2.301191159322704,0.07419268382166376,2.277159047619034,2.831783177155081
helix.wav,840,4.410552117405252,4.3486512879726025,0.16085550464372383,4.291091642298637,5.983684546334086
```

Im Vergleich zum linearen Modell sieht man hier bereits:

- ähnliche Workload-Struktur
- aber teilweise andere mittlere Intervallbreiten

### 6.3 Beispiel: `lingeling / random_forest / cv_plus / cps`

Für diesen Run ist die Analyse deutlich größer:

- viele Workloads
- deshalb Boxplots in viele Dateien aufgeteilt

`analysis_summary.json` listet hier z. B. 14 Boxplot-Dateien pro Metrik auf.

Ein Ausschnitt aus `workload_aggregate_interval_width.csv`:

```text
workload_id,count,mean,median,std,min,max
g2-Sz512_15128_1.smt2-cvc4,20,1231.220375000005,1232.3905000000132,37.081079679636275,1146.4109999999964,1315.6170000000093
g2-T65.2.0,11,6.504727272727276,6.326499999999989,0.6002046469178871,5.97899999999999,7.703500000000008
g2-UCG-15-10p1,20,514.4997250000011,517.974500000001,12.689617116569439,465.942,523.4100000000003
```

Das zeigt:

- die Unsicherheitsniveaus unterscheiden sich zwischen `lingeling`-Workloads
  extrem stark
- manche Workloads haben sehr große, manche sehr kleine Intervallbreiten
- `count` ist nicht immer gleich, weil nur gültige Test-Samples eingehen

Ein Ausschnitt aus `workload_aggregate_covered.csv` für einen anderen
`lingeling`-Run (`linear_regression / conflicts`) zeigt zusätzlich:

```text
workload_id,count,mean,median,std,min,max
g2-Sz512_15128_1.smt2-cvc4,20,0.9,1.0,0.3077935056255462,0.0,1.0
g2-T65.2.0,11,1.0,1.0,0.0,1.0,1.0
g2-UCG-15-10p1,20,1.0,1.0,0.0,1.0,1.0
g2-UCG-20-10p1,20,0.95,1.0,0.22360679774997894,0.0,1.0
```

Das heißt:

- manche Workloads liegen exakt auf oder über der Ziel-Coverage
- andere liegen darunter
- auch Coverage variiert also workload-spezifisch

## 7. Was ist aktuell das eigentliche "Analyse-Ergebnis"?

Wenn man fragt "Was kommt aktuell aus der Analyse-Pipeline heraus?", dann ist die
präziseste Antwort:

> Die Analyse erzeugt pro Run workload-aggregierte CSV-Dateien für
> Unsicherheits-, Fehler- und Coverage-Metriken sowie dazu passende Boxplots und
> eine JSON-Zusammenfassung der Artefakte.

Das wichtigste aktuelle Ergebnisformat ist also:

- **`analysis/workload_aggregate_<metric>.csv`**

Diese Dateien sind aktuell die direkteste Basis, um Workloads innerhalb eines
Runs zu vergleichen.

## 8. Grenzen der aktuellen Analyse

Die aktuelle Analyse bleibt bewusst relativ nah an den Run-Artefakten.

Sie macht derzeit nicht:

- Paarvergleiche zwischen Workloads
- Spearman- oder Wilcoxon-Analysen
- globale Aggregation über mehrere Runs
- automatisierte Tabellen für Paper/Thesis-Ergebnisse

Sie ist daher aktuell vor allem:

- eine **deskriptive Analyse auf Workload-Ebene**
- und ein **Diagnose-/Explorationsschritt** nach dem eigentlichen Pipeline-Run

## 9. Praktische Einordnung

Wenn du die Analyse verstehen oder erweitern willst, ist die aktuelle Logik:

1. `pipeline.py` erzeugt `predictions_test.csv`
2. `analysis.py` macht daraus zusätzliche sample-level Metriken
3. `analysis.py` aggregiert diese Metriken pro Workload
4. die daraus entstehenden CSVs und Plots sind die aktuellen Analyse-Ergebnisse

Der fachlich wichtigste Übergang ist also:

- **`predictions_test.csv` -> workload_aggregate_*.csv**

Wenn du künftig stärkere wissenschaftliche Auswertungen ergänzen willst, ist
`analysis.py` genau die Stelle, an der diese nächste Ebene beginnen würde.
