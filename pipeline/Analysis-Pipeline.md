# Analyse-Teil der Pipeline

Dieses Dokument beschreibt den aktuellen **Analyse-Teil** der Pipeline in
`BachelorarbeitEZ/pipeline/`.

Gemeint ist hier der Teil **nach** dem eigentlichen Modelltraining und nach der
zentralen Metrikberechnung. Der Fokus liegt auf:

- dem separaten Notebook `Plotting.ipynb`
- den Metrik-Artefakten in `BachelorarbeitEZ/pipeline/results/`
- und der Frage, wie die aktuelle Plot-/Analysearbeit darauf aufsetzt

## Kurzfassung

Die aktuelle Analyse ist eine **interaktive Nachanalyse pro Run-Ordner**.

Sie nimmt die bereits erzeugten Dateien `metrics_per_sample.csv` und optional
`metrics_per_workload.csv` und erzeugt Plots direkt im Notebook. Dabei steht
nicht mehr eine allgemeine Plot-Funktion im Vordergrund, sondern die schnelle
Anpassbarkeit einzelner Visualisierungen.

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

Die aktuelle Analyse startet im separaten Notebook `Plotting.ipynb`.

Dort wird zunaechst:

- `run_manifest.csv` geladen
- eine aktive Run-Konfiguration gesetzt
- genau ein Run-Ordner als Basis fuer die nachfolgenden Plot-Zellen ausgewaehlt

Wichtige Konsequenz:

- die Analyse laeuft weiterhin **pro Run-Ordner separat**
- ein Run-Ordner ist bereits eindeutig durch
  - `system`
  - `model`
  - `cp_method`
  - `target_col`
  bestimmt

Ein typischer Run-Ordner ist z. B.:

- `results/jump3r/time/linear_regression/cv_plus/`
- `results/lingeling/cps/random_forest/cv_plus/`

## 2. Welche Inputs bekommt das Plotting?

Die wichtigsten Inputs sind:

- `<run_dir>/metrics_per_sample.csv`
- optional `<run_dir>/metrics_per_workload.csv`

Diese Dateien stammen aus `metrics.py`.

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

Damit ist `metrics_per_sample.csv` die wichtigste Pflichtbasis fuer die aktuelle
Analyse.

## 3. Was macht `Plotting.ipynb` aktuell?

### 3.1 Laden der Metrikdateien

Das Notebook laedt zuerst:

- `metrics_per_sample.csv`
- `metrics_per_workload.csv`

Wenn die benoetigten Dateien nicht existieren, bricht die Analyse fuer den
aktiven Run mit einem Fehler ab.

### 3.2 Nutzung bereits berechneter Metriken

Das Notebook berechnet keine eigenen Metriken mehr, sondern verwendet die in
Schritt 5 zentral erzeugten Spalten direkt weiter.

### 3.3 Aktuelle Plot-Zellen

Aktuell enthaelt das Notebook bewusst **eine Plot-Zelle pro Visualisierung**:

- `APE` Violinplot
- `Inter` Violinplot
- `Inter` Violinplot bis zum 99. Perzentil
- `Inter_y_true` Violinplot
- `Inter_y_true` Heatmap
- sechs `Inter_y_true` Cluster-Heatmaps

Das heisst:

- Unsicherheit wird ueber `Inter` und `Inter_y_true` betrachtet
- Punktvorhersagefehler werden ueber `APE` auf Sample-Ebene betrachtet
- jede Plot-Zelle kann spaeter unabhaengig fuer ein bestimmtes System angepasst werden

### 3.4 Erzeugung einer ersten Heatmap

Zusaetzlich erzeugt das Notebook eine erste Heatmap fuer RQ1:

- Dimensionen: `workload_id × config_id`
- Werte: `Inter_y_true`

Die Heatmap wird aus `metrics_per_sample.csv` per Pivot-Tabelle aufgebaut und mit
`seaborn.heatmap(...)` gezeichnet.

### 3.5 Erzeugung zusaetzlicher Cluster-Heatmaps

Zusaetzlich erzeugt das Notebook mehrere Cluster-Heatmaps auf derselben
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

### 3.6 Interaktive Arbeitsweise statt Analyse-Summary

Anders als die vorherige automatische Schritt-6-Logik schreibt das Notebook
aktuell **keine** zentrale `analysis_summary.json`.

Stattdessen ist die Arbeitsweise bewusst interaktiv:

- Plot sehen
- Plot-Code in derselben Zelle aendern
- Zelle erneut ausfuehren

## 4. Welche Dateien entstehen durch die Analyse?

Im Standardfall entstehen die Plots aktuell zunaechst als **Notebook-Outputs**.

Optional kann eine Plot-Zelle ihre Abbildung auch unter `figures/` speichern.
Im Notebook ist dafuer die Variable `SAVE_FIGURES` vorgesehen.

## 5. Was ist das Ergebnisformat der Analyse?

Das wichtigste Ergebnisformat ist aktuell:

- die interaktive Visualisierung direkt im Notebook

Daneben bleiben die schon existierenden Metrikdateien die eigentlichen
tabellarischen Analyseartefakte.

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

## 6. Was sind die aktuellen Plot-Bausteine?

Nach aktuellem Stand ist `Plotting.ipynb` fuer mehrere Systeme vorbereitet, aber
zunaechst mit `jump3r` als erstem ausgearbeiteten Fall befuellt.

### 6.1 Beispiel: `jump3r / linear_regression / cv_plus / time`

Fuer diesen Run koennen aktuell direkt im Notebook erzeugt werden:

- ein `APE`-Violinplot
- ein `Inter`-Violinplot
- ein `Inter`-Violinplot bis zum 99. Perzentil
- ein `Inter_y_true`-Violinplot
- eine Heatmap ueber `workload_id × config_id`
- sechs Cluster-Heatmaps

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

### 6.2 Ausblick auf weitere Systeme

Fuer `lingeling` oder `postgresql` kann das gleiche Notebook spaeter genutzt
werden, indem oben nur die aktive Run-Konfiguration angepasst wird. Die
einzelnen Plot-Zellen koennen danach systemspezifisch erweitert werden.

## 7. Was ist aktuell das eigentliche "Analyse-Ergebnis"?

Wenn man fragt "Was kommt aktuell aus der Analyse-Pipeline heraus?", dann ist die
präziseste Antwort:

> Die Analyse nutzt pro Run die bereits berechneten Metrikdateien als Basis und
> erzeugt daraus interaktive Visualisierungen direkt im Notebook, wobei jede
> Visualisierung in einer eigenen Zelle liegt.

Das wichtigste aktuelle Ergebnisformat ist also:

- **die Plot-Zelle im Notebook**
- plus die zugrunde liegenden Dateien `metrics_per_sample.csv` und
  `metrics_per_workload.csv`

## 8. Grenzen der aktuellen Analyse

Die aktuelle Analyse bleibt bewusst relativ nah an den Run-Artefakten.

Sie macht derzeit nicht:

- Paarvergleiche zwischen Workloads
- Spearman- oder Wilcoxon-Analysen
- globale Aggregation ueber mehrere Runs
- automatisierte Tabellen fuer Paper/Thesis-Ergebnisse
- automatische Analyse-Summaries wie frueher in Schritt 6

Sie ist daher aktuell vor allem:

- eine **deskriptive Analyse auf Workload-Ebene**
- und ein **Diagnose-/Explorationsschritt** nach dem eigentlichen Pipeline-Run

## 9. Praktische Einordnung

Wenn du die Analyse verstehen oder erweitern willst, ist die aktuelle Logik:

1. `pipeline.py` erzeugt `predictions_test.csv`
2. `metrics.py` ergaenzt daraus zentrale sample-level Metriken
3. `Plotting.ipynb` laedt diese vorhandenen Metriken
4. die Plot-Zellen erzeugen daraus die aktuellen Visualisierungen

Der fachlich wichtigste Übergang ist also:

- **`metrics_per_sample.csv` -> Plot-Zellen im Notebook**

Wenn du kuenftig staerkere wissenschaftliche Auswertungen ergaenzen willst, ist
das Plot-Notebook der direkte Arbeitsort fuer Exploration; spaeter kann daraus
wieder ein stabilerer Skript- oder Notebook-Zuschnitt entstehen.
