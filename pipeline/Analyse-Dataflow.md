# Datenfluss der Analyse (Teil B)

Dieses Dokument beschreibt den Datenfluss **nach** der ML-/Metrik-Pipeline
(Teil A: `Dataflow-Pipeline.md`): von den fertigen Run-Artefakten bis zu Plots
und RQ2-Zwischenergebnissen in den Analyse-Notebooks.

Fokus:

- welche Eingaben aus Teil A übernommen werden,
- ob Metriken nur visualisiert oder **neu berechnet** werden,
- wie Daten aggregiert/gefiltert und weiterverwendet werden,
- welche **neuen Artefakte** unter `results/` entstehen.

Fachliche Kurzorientierung (Methoden, Notebook-Rollen): `Analysis-Pipeline.md`.
Details zu Formeln und Zellen: jeweiliges `Plotting-*.ipynb`.

## Kurzüberblick

```text
Teil A Artefakte
  ├─ results/_orchestration/run_manifest.csv
  └─ <run_dir>/metrics_per_sample.csv  (+ optional metrics_per_workload.csv)
        │
        ▼
Plotting-<system>.ipynb
  ├─ Laden / Filtern (in-memory)
  ├─ RQ1: bestehende Sample-Metriken plotten → <run_dir>/figures/
  └─ RQ2 (postgresql): neue Aggregationen/Korrelationen
        + notebook-interner Friedman-Test auf `Inter`
        → <run_dir>/rq2/*.csv
        → <run_dir>/rq2/figures/
```

Es gibt **keine neuen Modellfits** und keine neue UQ in Teil B.

## 1. Eingaben aus Teil A

| Artefakt | Verwendung in Teil B |
|---|---|
| `results/_orchestration/run_manifest.csv` | Welche Runs existieren? Pfade zu den Run-Ordnern |
| `<run_dir>/metrics_per_sample.csv` | **Hauptbasis** für Plots und RQ2 |
| `<run_dir>/metrics_per_workload.csv` | optional geladen; für RQ1-Plots meist nicht nötig |

`metrics_per_sample.csv` enthält bereits die zentralen Sample-Metriken aus
Schritt 5 (`APE`, `Inter`, `Inter_y_true`, `covered`, …) sowie IDs und optional
Ladder-Kontext (`workload_ladder` / `analysis_workload_ladder`).

## 2. Notebook-Landschaft (Datenfluss-Rollen)

| Notebook | Liest | Schreibt neu |
|---|---|---|
| `Plotting-jump3r.ipynb` | Manifest + `metrics_per_sample` | PNGs unter `<run_dir>/figures/` |
| `Plotting-xz.ipynb` | dito (+ Ladder-Filter auf `analysis_workload_ladder`) | PNGs unter `<run_dir>/figures/` (oft pro Leiter) |
| `Plotting-postgresql.ipynb` | dito (+ Ladder-Filter auf `workload_ladder`) | PNGs unter `figures/`; RQ2-CSVs + PNGs unter `rq2/`; zusätzlich notebook-interne Friedman-Resultate |
| `Plotting.ipynb` | Legacy/Übersicht (u. a. Lingeling) | derzeit kein aktiver Hauptpfad |

## 3. Gemeinsamer Lade-/Filter-Pfad

Typischer Ablauf in den systemspezifischen Notebooks:

1. `run_manifest.csv` laden und auf das System filtern
2. pro Run `metrics_per_sample.csv` (und optional Workload-CSV) laden
3. **in-memory** vorbereiten:
   - Titel/Keys aus Run-Metadaten
   - bei postgresql/xz: unvollständige Workloads innerhalb einer Leiter entfernen
     (fehlende `config_id`s), damit Heatmaps/Clustermaps vollständige Matrizen haben
4. gefilterte DataFrames bleiben Notebook-seitig; sie werden **nicht** als
   Ersatz für `metrics_per_sample.csv` zurückgeschrieben

Wichtig: Der Vollständigkeitsfilter ist eine **Analyse-Vorverarbeitung**, keine
Änderung an den Teil-A-Artefakten.

## 4. RQ1: Visualisierung bestehender Metriken

### 4.1 Was wird (nicht) neu berechnet?

| Aktion | Neu berechnet? | Quelle |
|---|---|---|
| Violinplots von `APE` / `Inter` / `Inter_y_true` | nein | Spalten aus `metrics_per_sample.csv` |
| optional Cap auf 99. Perzentil | nur Plot-Filter in-memory | bestehende Werte |
| Heatmap / Clustermap `workload_id × config_id` | leichte Aggregation | Pivot/`mean` der Sample-Metrik pro Zelle |
| Clustering der Matrix | ja (hierarchisch, nur für Plot-Ordnung) | Distanz/Linkage im Notebook |

Die Kernmetriken (`APE`, `Inter`, …) werden in RQ1 **nicht neu definiert**.
Neu sind vor allem:

- optionale Pivot-Mittelwerte für die Matrixdarstellung,
- Clustering nur zur Zeilen-/Spaltenordnung,
- PNG-Dateien.

### 4.2 Zellwert der Heatmap/Clustermap

Systemsprechend gewählt (Stand der Notebooks):

- `jump3r` / `xz`: `Inter_y_true`
- `postgresql`: `Inter`

### 4.3 Neue Artefakte (RQ1)

Unter `<run_dir>/figures/`, typischerweise:

- `*_violinplot_*_notebook*.png`
- `*_heatmap_*_notebook*.png`
- `*_clustermap_*_notebook*.png`

Bei postgresql/xz oft **eine Datei pro Leiter** (Dateiname enthält die Ladder).

Es entstehen in RQ1 **keine neuen CSV-Metriktabellen**.

## 5. RQ2: Neue Berechnungen und Artefakte (PostgreSQL)

Nur in `Plotting-postgresql.ipynb`. Basis bleibt `Inter` aus
`metrics_per_sample.csv`, ausgewertet **innerhalb von `workload_ladder`s**
(nach dem Vollständigkeitsfilter).

Hier werden aus bestehenden Sample-Werten **neue tabellarische Artefakte**
abgeleitet und unter

```text
<run_dir>/rq2/
<run_dir>/rq2/figures/
```

gespeichert.

### 5.1 Datenfluss RQ2 (Überblick)

```text
metrics_per_sample (Inter, workload_id, config_id, workload_ladder)
        │
        ├─► Friedman-Test auf Workload-Gruppen
        │     gepaarte Beobachtungen: config_id
        │     Scopes: alle Workloads / pro workload_ladder
        │     Output nur interaktiv im Notebook:
        │     statistic, p, Kendall's W
        │
        ├─► config_metrics_<ladder>.csv
        │     Stabilität (SD/MAD über Workloads),
        │     Spearman entlang Workload-Reihenfolge,
        │     Median + Total Variation (normiert)
        │
        ├─► workload_variability_<ladder>.csv
        │     Streuung von Inter über Configs pro Workload
        │
        └─► workload_pairs_metrics_<ladder>.csv
              paarweise Pearson/Spearman zwischen Workloads
                    │
                    └─► Heatmaps/Clustermaps + sonstige RQ2-Plots
                          unter rq2/figures/
```

### 5.2 Config-Metriken (`config_metrics_<workload_ladder>.csv`)

**Neu berechnet** pro Config innerhalb einer Ladder, aus den mittleren
`Inter`-Werten über Workloads:

| Größe | Idee |
|---|---|
| Stabilität (SD, MAD) | Streuung von `Inter` einer Config über die Workloads der Ladder |
| Spearman (corr, p) | monotone Beziehung zwischen Workload-Reihenfolge und mittlerem `Inter` |
| Median, Total Variation (normiert) | Summe absoluter Übergänge entlang der Workload-Reihenfolge, skaliert am Median |

Die Datei wird schrittweise angereichert (Stabilität → Spearman → Total Variation
schreiben in dieselbe `config_metrics_*.csv`).

Plots dazu (unter `rq2/figures/`), z. B.:

- `config_stability_histogram_*.png`, `config_stability_violin_*.png`, `config_stability_ecdf_*.png`
- `config_spearman_histogram_*.png`, `config_spearman_value_histogram_*.png`
- `config_total_variation_histogram_*_all_ladders.png`, `config_total_variation_violin_*_all_ladders.png`

### 5.3 Workload-Variabilität (`workload_variability_<workload_ladder>.csv`)

**Neu berechnet** pro Workload: Streuung von `Inter` über die Konfigurationen
derselben Ladder (u. a. MAD).

Plot-Beispiel: `workload_variability_lineplot_*_<ladder>.png`.

### 5.4 Workload-Paare (`workload_pairs_metrics_<workload_ladder>.csv`)

**Neu berechnet** für jedes Workload-Paar innerhalb einer Ladder:

1. pro Workload Vektor der mittleren `Inter`-Werte über gemeinsame Configs
2. Pearson-Korrelation (+ p) und Spearman-Korrelation (+ p)

Diese Tabelle ist die Basis für:

- Pearson-Heatmap / -Clustermap
- Spearman-Heatmap / -Clustermap

unter `rq2/figures/` (Dateinamen u. a. `workload_pearson_heatmap_*`,
`workload_pearson_clustermap_*`, analog Spearman).

Hinweis: Ältere/parallele Dateien wie `workload_pearson_pairs_*.csv` können im
Run-Ordner vorkommen; der aktuelle Notebook-Pfad speichert die gemeinsamen
Paar-Metriken in `workload_pairs_metrics_*.csv`.

### 5.5 Was RQ2 bewusst nicht tut

- keine Neuberechnung von `APE`/`Inter`/`covered` aus `y_true`/`y_pred`
- kein erneutes Training
- keine Überschreibung von `metrics_per_sample.csv` / `metrics_per_workload.csv`
- keine separate Persistenz der Friedman-Ergebnisse als CSV/JSON (aktuell nur Notebook-Output)

## 6. Systemspezifische Besonderheiten im Datenfluss

### postgresql

- Gruppierung: `workload_ladder`
- RQ1 + RQ2
- Filter unvollständiger Workloads vor Matrix-/RQ2-Auswertung
- zusätzlicher Friedman-Test über `Inter` mit Workloads als Gruppen und `config_id` als gepaarter Dimension
- neue persistente Artefakte vor allem unter `rq2/`

### xz

- Gruppierung: `analysis_workload_ladder` (bereits in Schritt 5 erzeugt/expandiert)
- RQ1 analog (Violin/Heatmap/Clustermap), oft pro Analyse-Leiter
- derzeit kein RQ2-Artefaktordner wie bei postgresql

### jump3r

- keine Leiter-Struktur
- RQ1: ein Plot-Satz pro Run-Kombination
- Artefakte nur unter `figures/`

## 7. Ergebnisformat von Teil B

| Ebene | Artefakte |
|---|---|
| interaktiv | Notebook-Zellen (Figuren inline) |
| RQ1 persistiert | `<run_dir>/figures/*.png` |
| RQ2 Tabellen | `<run_dir>/rq2/*.csv` |
| RQ2 Plots | `<run_dir>/rq2/figures/*.png` |
| RQ2 Test-Output | Friedman-Resultate im Notebook (`statistic`, `p`, `Kendall's W`) |

Es gibt **keine** zentrale `analysis_summary.json` aus den Notebooks.

## 8. Praktische Orientierung

| Frage | Wo nachsehen |
|---|---|
| Welche Runs kann ich plotten? | `results/_orchestration/run_manifest.csv` |
| Welche Sample-Metrik plotte ich? | `<run_dir>/metrics_per_sample.csv` (Teil A) |
| Wo liegen RQ1-Figuren? | `<run_dir>/figures/` |
| Wo liegen neue RQ2-Tabellen? | `<run_dir>/rq2/` |
| Wie genau wird eine RQ2-Größe berechnet? | Zellen in `Plotting-postgresql.ipynb` |
| Was bedeutet `Inter` / `APE`? | `Analysis-Pipeline.md` + `metrics.py` |

## Fazit (Teil B)

Teil B startet bei den fertigen Metrikartefakten und verzweigt in:

1. **RQ1:** bestehende Sample-Metriken visualisieren (+ leichte Pivot-/Cluster-Hilfen) → `figures/`
2. **RQ2 (postgresql):** daraus neue Stabilitäts-, Variabilitäts- und
   Korrelationsartefakte ableiten → `rq2/` + `rq2/figures/`
3. **zusätzlich:** Friedman-Test auf `Inter` als notebook-interne Signifikanz-/Effektstärke-Auswertung

Damit bleibt Teil A die Quelle der Wahrheits-Metriken; Teil B erzeugt die
auswertungsspezifischen Zwischen- und Visualisierungsartefakte.
