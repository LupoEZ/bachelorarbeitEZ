# Analyse-Teil der Pipeline

Dieses Dokument beschreibt den **Analyse-/Plot-Teil** nach dem Modelltraining
und der zentralen Metrikberechnung in `BachelorarbeitEZ/pipeline/`.

Details zu einzelnen Plots, Filtern und RQ2-Berechnungen stehen in den
jeweiligen Notebooks; hier geht es um Orientierung für neue Entwickler.

Datenfluss der Analyse-Artefakte (Teil B): `Analyse-Dataflow.md`.
Datenfluss Import → ML-/Metrik-Artefakte (Teil A): `Dataflow-Pipeline.md`.

## Kurzfassung

Die Analyse ist eine **interaktive Nachanalyse pro Softwaresystem**.

Sie startet nach Schritt 4 (`pipeline.py`) und Schritt 5 (`metrics.py`) und
liest die vorhandenen Run-Artefakte. Neue Modellfits oder neue UQ finden hier
nicht statt.

Aktueller Stand:

- systemspezifische Notebooks für `jump3r`, `postgresql` und `xz`
- `Plotting.ipynb` nur noch als Legacy-/Übersichtsartefakt (u. a. Lingeling)
- bei PostgreSQL zusätzlich eine lokale **RQ2**-Auswertung mit eigenen CSV-/Plot-Artefakten

## Notebook-Landschaft

| Notebook | Rolle |
|---|---|
| `Plotting-jump3r.ipynb` | RQ1-Plots für `jump3r` |
| `Plotting-postgresql.ipynb` | RQ1-Plots + RQ2 für `postgresql` |
| `Plotting-xz.ipynb` | RQ1-Plots für `xz` |
| `Plotting.ipynb` | Legacy-Übersicht; verbleibende Inhalte (aktuell Lingeling) |

Workflow-Reihenfolge:

1. `orchestration.ipynb` — Schritt 4 Experiment + Schritt 5 Metrics
2. systemspezifisches `Plotting-*.ipynb` — Visualisierung / Nachanalyse

## Inputs

Gemeinsame Basis für alle Plot-Notebooks:

- `results/_orchestration/run_manifest.csv`
- pro Run: `metrics_per_sample.csv`
- optional: `metrics_per_workload.csv`

`metrics_per_sample.csv` ist die wichtigste Pflichtbasis.

## Metriken aus Schritt 5 (`metrics.py`)

Die Analyse berechnet die Kernmetriken nicht neu. Schritt 5 liest
`predictions_test.csv` und schreibt Sample-/Workload-Metriken.

### Sample-Level (`metrics_per_sample.csv`)

Aus `y_true`, `y_pred`, `pi_lower`, `pi_upper`:

| Spalte | Kurzbeschreibung |
|---|---|
| `abs_error` | \|y_true − y_pred\| |
| `APE` | relativer Punktfehler: `abs_error / \|y_true\|` |
| `interval_width` | \|pi_upper − pi_lower\| |
| `Inter` | relative Intervallbreite bzgl. Prediction: `interval_width / \|y_pred\|` |
| `Inter_y_true` | relative Intervallbreite bzgl. Ground Truth: `interval_width / \|y_true\|` |
| `covered` | 1, wenn `y_true` im Intervall liegt, sonst 0 |

Zusätzlich kann `analysis_workload_ladder` gesetzt/expandiert werden
(bei `xz` werden Basis-Leitern in Vergleichsleitern gefaltet).

### Workload-Level (`metrics_per_workload.csv`)

Aggregation über die Samples eines Workloads, u. a.:

- `coverage` = Mittelwert von `covered`
- Mittel/Median von `interval_width`, `Inter`, `Inter_y_true`, `APE`
- `mae` / `mape` als Workload-Zusammenfassung der Punktvorhersage

Hilfsfunktionen dafür liegen in `evaluation.py`; die Orchestrierung der
Sample-/Workload-Artefakte in `metrics.py`.

## Analyse-Methoden in den Notebooks

Überblick über die verwendeten Mittel — unabhängig vom konkreten Notebook.
Welche Kombination wo ausgebaut ist, steht in den Notebooks selbst.

### Visualisierungen (vor allem RQ1)

| Methode | Wofür |
|---|---|
| Violinplot | Verteilung einer Sample-Metrik pro `workload_id` (z. B. `APE`, `Inter`, `Inter_y_true`; oft auch gekappt aufs 99. Perzentil) |
| Heatmap | Matrix `workload_id × config_id` mit Zellwert `Inter` oder `Inter_y_true` |
| Clustermap | dieselbe Matrix, aber mit hierarchischem Clustering auf Configs und/oder Workloads (Distanz/Linkage-Varianten) |

Plots werden interaktiv im Notebook erzeugt und zusätzlich unter
`<run_dir>/figures/` gespeichert.

### Deskriptive / statistische Auswertungen (vor allem RQ2, PostgreSQL)

| Methode / Größe | Wofür |
|---|---|
| Config-Stabilität (SD, MAD von `Inter` über Workloads) | Wie stark schwankt die Unsicherheit einer Config innerhalb einer Ladder? |
| Workload-Variabilität (`Inter` über Configs) | Wie stark streut die Unsicherheit innerhalb eines Workloads? |
| Friedman-Test über Workloads (`Inter`) | Prüft, ob sich die `Inter`-Verteilungen zwischen Workloads systematisch unterscheiden; gepaarte Beobachtungen sind die `config_id`s |
| Spearman entlang der Workload-Reihenfolge | Monotone Trends von `Inter` über die Ladder-Stufe einer Config |
| Total Variation (normiert) | Wie stark ändert sich `Inter` entlang aufeinanderfolgender Workloads? |
| Pearson / Spearman paarweise zwischen Workloads | Ähnlichkeit der `Inter`-Profile zweier Workloads über gemeinsame Configs |
| Histogramm / ECDF / Lineplot | Verteilung bzw. Verlauf der RQ2-Größen |
| Heatmap / Clustermap auf Korrelationsmatrizen | visuelle Struktur der paarweisen Workload-Ähnlichkeit |

RQ2-Artefakte liegen unter `<run_dir>/rq2/` und `<run_dir>/rq2/figures/`.

Der Friedman-Test wird aktuell nur **interaktiv im Notebook** ausgewertet. Die
Ergebnistabellen enthalten `statistic`, `p` und `Kendall's W` für zwei Scopes:

- alle Workloads gemeinsam
- jeweils eine `workload_ladder`

### Systemspezifische Sonderlogik

- **postgresql:** Filter auf vollständige Workloads innerhalb einer
  `workload_ladder`; viele Plots ladderweise; RQ2 nur hier
- **xz:** Auswertung über `analysis_workload_ladder`; unvollständige Workloads
  innerhalb einer Analyse-Leiter werden entfernt
- **jump3r:** kein Ladder-Split; ein Plot pro Run-Zelle

## Ergebnisformat

Das Analyse-Ergebnis ist bewusst gemischt:

- interaktive Visualisierung in den Notebook-Zellen
- gespeicherte PNGs unter `figures/` (RQ1) bzw. `rq2/figures/` (PostgreSQL-RQ2)
- tabellarische Basis weiterhin die Metrikdateien aus Schritt 5
- bei RQ2 zusätzlich eigene CSV-Artefakte unter `rq2/`
- zusätzlich notebook-interne Friedman-Ergebnistabellen (`statistic`, `p`, `Kendall's W`) ohne separates Persistenzartefakt

Es gibt aktuell keine zentrale `analysis_summary.json` aus den Notebooks.

## Grenzen / Einordnung

Die Notebooks sind vor allem **deskriptive Diagnose und Exploration** nach dem
Pipeline-Run.

Was sie nicht ersetzen:

- Training / Conformal Prediction (`pipeline.py`, `uq/`)
- zentrale Sample-Metrikberechnung (`metrics.py`)

## Praktischer Einstieg

1. Prüfen, dass Schritt 4/5 gelaufen sind und `run_manifest.csv` existiert
2. Passendes Notebook öffnen (`Plotting-<system>.ipynb`)
3. Setup + Manifest-Zellen ausführen
4. Plot-Zellen für die gewünschte Run-Kombination anpassen/ausführen

Der fachlich wichtigste Übergang bleibt:

- **`metrics_per_sample.csv` → Plot-/RQ2-Zellen im systemspezifischen Notebook**
