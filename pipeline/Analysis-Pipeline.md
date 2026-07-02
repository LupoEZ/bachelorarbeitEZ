# Analyse-Teil der Pipeline

Dieses Dokument beschreibt den aktuellen **Analyse-Teil** der Pipeline in
`BachelorarbeitEZ/pipeline/`.

Gemeint ist hier der Teil **nach** dem eigentlichen Modelltraining und nach der
zentralen Metrikberechnung. Der Fokus liegt auf:

- Schritt 6 im Notebook `orchestration.ipynb`
- dem Modul `analysis.py`
- den aktuell erzeugten Analyse-Artefakten in `BachelorarbeitEZ/pipeline/results/`
- und der Frage, was die Pipeline derzeit überhaupt als "Analyse" macht

## Kurzfassung

Die aktuelle Analyse ist eine **Post-Run-Analyse pro Run-Ordner**.

Sie nimmt die bereits erzeugte Datei `metrics_per_sample.csv` und analysiert
bereits berechnete Sample-Metriken weiter. Diese Metriken werden **pro Workload
deskriptiv aggregiert** und als CSV-Dateien gespeichert. Zusätzlich werden
diagnostische Violin-Plots, eine erste Heatmap und mehrere Cluster-Heatmaps erzeugt.

Die Analyse macht aktuell:

- keine neuen Modellfits
- keine neue Unsicherheitsquantifizierung
- keine paarweisen Workload-Vergleiche
- keine statistischen Tests zwischen Workloads

Sie macht aktuell:

- keine eigene Berechnung neuer Metriken
- deskriptive Aggregation pro Workload
- Violin-Plots pro Workload
- Zusammenfassung der erzeugten Artefakte

## 1. Wo startet die Analyse?

Im Notebook `orchestration.ipynb` in Schritt 6:

```python
from analysis import AnalysisSpec, analyze_run_dir

analysis_spec = AnalysisSpec(
    value_cols=["Inter", "APE", "covered"],
    workload_col="workload_id",
    plot_chunk_size=20,
)

run_manifest_df = pd.read_csv(run_manifest_csv)
run_dirs = [Path(p) for p in run_manifest_df["run_dir"].tolist()]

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

- `<run_dir>/metrics_per_sample.csv`

Diese Datei stammt aus `metrics.py`.

Sie enthält sowohl Test-Sample-Level-Rohdaten als auch bereits berechnete
Sample-Metriken wie:

- `workload_id`
- optional `workload_ladder`
- `config_id`
- `y_true`
- `y_pred`
- `pi_lower`
- `pi_upper`
- `APE`
- `interval_width`
- `Inter`
- `Inter_y_true`
- `covered`

Damit ist `metrics_per_sample.csv` die einzige Pflichtbasis für die aktuelle
Analyse.

## 3. Was macht `analysis.py` genau?

### 3.1 Laden der Metrikdatei

`analyze_run_dir(...)` liest zuerst die Datei `metrics_per_sample.csv`.

Wenn sie nicht existiert, bricht die Analyse für diesen Run mit einem Fehler ab.

### 3.2 Nutzung bereits berechneter Metriken

`analysis.py` berechnet keine eigenen Metriken mehr, sondern verwendet die in
Schritt 5 zentral erzeugten Spalten direkt weiter.

### 3.3 Auswahl der zu analysierenden Metriken

Aktuell übergibt das Notebook diese drei Metriken:

- `Inter`
- `APE`
- `covered`

Das heißt:

- Unsicherheit wird über `Inter` als **mittlere prozentuale Intervallbreite** betrachtet
- Punktvorhersagefehler werden über `APE` auf Sample-Ebene betrachtet; der
  Workload-Mittelwert entspricht dabei `MAPE`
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

### 3.5 Erzeugung von Violin-Plots

Für alle Metriken außer `covered` werden zusätzlich Violin-Plots geschrieben.

Warum nicht für `covered`?

- `covered` ist eine binäre 0/1-Spalte
- dafür ist die Aggregation meist informativer als ein Violin-Plot

Wenn es viele Workloads gibt, teilt `analysis.py` die Violin-Plots in mehrere
Dateien auf.

Das ist besonders bei `lingeling` wichtig, weil dort sehr viele Workloads
analysiert werden.

Für `Inter` entstehen zusätzlich:

- eine auf das 99. Perzentil begrenzte Variante
- eine Variante auf Basis von `Inter_y_true`

### 3.6 Erzeugung einer ersten Heatmap

Zusätzlich erzeugt `analysis.py` eine erste Heatmap für RQ1:

- Dimensionen: `workload_id × config_id`
- Werte: `Inter_y_true`

Die Heatmap wird aus `metrics_per_sample.csv` per Pivot-Tabelle aufgebaut und mit
`seaborn.heatmap(...)` gezeichnet.

### 3.7 Erzeugung zusätzlicher Cluster-Heatmaps

Zusätzlich erzeugt `analysis.py` mehrere Cluster-Heatmaps auf derselben
`workload_id × config_id`-Matrix mit `Inter_y_true` als Zellwert.

Varianten:

- nur Konfigurationen geclustert:
  - `Inter_y_true_clustermap_c_e_w.png`
  - `Inter_y_true_clustermap_c_cb_a.png`
- nur Workloads geclustert:
  - `Inter_y_true_clustermap_w_e_w.png`
  - `Inter_y_true_clustermap_w_cb_a.png`
- Konfigurationen und Workloads geclustert:
  - `Inter_y_true_clustermap_cw_e_w.png`
  - `Inter_y_true_clustermap_cw_cb_a.png`

Namensschema:

- `c` = nur Konfigurationen
- `w` = nur Workloads
- `cw` = beide Achsen
- `e_w` = `euclidean` + `ward`
- `cb_a` = `cityblock` + `average`

### 3.8 Schreiben einer Zusammenfassung

Zum Schluss entsteht:

- `analysis/analysis_summary.json`

Diese Datei listet auf:

- welcher Run analysiert wurde
- welche Workloads enthalten waren
- welche Metriken analysiert wurden
- wo die erzeugten CSVs und PNGs liegen

## 4. Welche Dateien entstehen durch die Analyse?

Pro Run entstehen aktuell:

- `analysis/workload_aggregate_Inter.csv`
- `analysis/workload_aggregate_APE.csv`
- `analysis/workload_aggregate_covered.csv`
- `analysis/analysis_summary.json`

Zusätzlich in `figures/`:

- `Inter_violinplot*.png`
- `Inter_violinplot_y_true.png`
- `APE_violinplot*.png`
- `Inter_y_true_heatmap.png`
- `Inter_y_true_clustermap_c_e_w.png`
- `Inter_y_true_clustermap_c_cb_a.png`
- `Inter_y_true_clustermap_w_e_w.png`
- `Inter_y_true_clustermap_w_cb_a.png`
- `Inter_y_true_clustermap_cw_e_w.png`
- `Inter_y_true_clustermap_cw_cb_a.png`

## 5. Was ist das Ergebnisformat der Analyse?

Die Analyse produziert aktuell **keine einzige Master-Tabelle**, sondern
mehrere Artefakte pro Run.

Das wichtigste Analyseformat ist:

- **eine Workload-aggregierte CSV pro Metrik**

Eine Zeile in so einer CSV bedeutet:

> "Für diesen Workload sieht die Verteilung dieser Metrik über alle Test-Samples
> des Runs so aus."

Beispiel für `Inter`:

```text
workload_id,count,mean,median,std,min,max
beethoven.wav,<count>,<mean>,<median>,<std>,<min>,<max>
dual-channel.wav,<count>,<mean>,<median>,<std>,<min>,<max>
helix.wav,<count>,<mean>,<median>,<std>,<min>,<max>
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
  - `Inter`
  - `APE`
  - `covered`
- 6 Workloads
- je eine CSV pro Metrik
- je ein Violin-Plot für `Inter` und `APE`
- zusätzliche `Inter`-Varianten für `99th percentile` und `y_true`
- eine Heatmap über `workload_id × config_id` auf Basis von `Inter_y_true`
- mehrere zusätzliche Cluster-Heatmaps für Konfigurationen, Workloads oder beide Achsen

Für `Inter` ergeben sich z. B.:

- `beethoven.wav`: mittlere relative Intervallbreite grob bei `1.58`
- `dual-channel.wav`: mittlere relative Intervallbreite grob bei `0.67`
- `sweep.wav`: mittlere relative Intervallbreite deutlich kleiner

Das zeigt bereits: Die Unsicherheit variiert deutlich zwischen den Workloads.

Für `covered` ergeben sich z. B.:

- `beethoven.wav`: Coverage ca. `0.899`
- `dual-channel.wav`: Coverage ca. `0.906`
- `helix.wav`: Coverage ca. `0.915`

Das liegt grob im erwarteten Bereich für `alpha = 0.1`.

### 6.2 Beispiel: `jump3r / random_forest / cv_plus / time`

Ein Ausschnitt aus `workload_aggregate_Inter.csv`:

```text
workload_id,count,mean,median,std,min,max
beethoven.wav,<count>,<mean>,<median>,<std>,<min>,<max>
dual-channel.wav,<count>,<mean>,<median>,<std>,<min>,<max>
helix.wav,<count>,<mean>,<median>,<std>,<min>,<max>
```

Im Vergleich zum linearen Modell sieht man hier bereits:

- ähnliche Workload-Struktur
- aber teilweise andere mittlere relative Intervallbreiten

### 6.3 Beispiel: `lingeling / random_forest / cv_plus / cps`

Für diesen Run ist die Analyse deutlich größer:

- viele Workloads
- deshalb Violin-Plots in viele Dateien aufgeteilt

`analysis_summary.json` listet hier z. B. viele Violin-Plot-Dateien pro Metrik auf.

Ein Ausschnitt aus `workload_aggregate_Inter.csv`:

```text
workload_id,count,mean,median,std,min,max
g2-Sz512_15128_1.smt2-cvc4,<count>,<mean>,<median>,<std>,<min>,<max>
g2-T65.2.0,<count>,<mean>,<median>,<std>,<min>,<max>
g2-UCG-15-10p1,<count>,<mean>,<median>,<std>,<min>,<max>
```

Das zeigt:

- die relativen Unsicherheitsniveaus unterscheiden sich zwischen `lingeling`-Workloads
  weiterhin stark
- manche Workloads haben deutlich größere, manche deutlich kleinere relative Intervalle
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
> Unsicherheits-, Fehler- und Coverage-Metriken sowie dazu passende Violin-Plots,
> eine erste Heatmap, mehrere Cluster-Heatmaps und eine JSON-Zusammenfassung der Artefakte.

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
2. `metrics.py` ergänzt daraus zentrale sample-level Metriken
3. `analysis.py` aggregiert diese vorhandenen Metriken pro Workload
4. die daraus entstehenden CSVs und Violin-Plots sind die aktuellen Analyse-Ergebnisse

Der fachlich wichtigste Übergang ist also:

- **`metrics_per_sample.csv` -> workload_aggregate_*.csv**

Wenn du künftig stärkere wissenschaftliche Auswertungen ergänzen willst, ist
`analysis.py` genau die Stelle, an der diese nächste Ebene beginnen würde.
