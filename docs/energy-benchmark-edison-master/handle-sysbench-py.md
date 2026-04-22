---
title: "handleSysbench.py"
scope: "Deskriptive Detaildokumentation eines Skripts aus energy-benchmark-edison-master"
status: "draft"
created: 2026-03-13
---

# handleSysbench.py

## Rolle des Skripts
`handleSysbench.py` ist ein Auswertungs- und Visualisierungsskript für bereits erzeugte Sysbench-Outputdateien.

## Sichtbare Aufgaben des Skripts
Das Skript übernimmt drei klar sichtbare Aufgaben:

1. Parsen einzelner Sysbench-Outputdateien
2. Sammeln mehrerer Läufe pro Maschine
3. Visualisierung der Ergebnisse mit Fehlerbalken

## Sichtbare Datenmodelle
Das Skript definiert drei zentrale Klassen:

- `Latencies`
- `SysbenchData`
- `MachineEval`

Zusätzlich gibt es die Klasse `Benchmark`, die mehrere Maschinen verwaltet.

### `Latencies`
Speichert die Werte:

- `min`
- `avg`
- `max`
- `95th percentile`
- `sum`

### `SysbenchData`
Speichert:

- `events per second`
- `avg events per second`
- `stddev events per second`
- ein `Latencies`-Objekt

### `MachineEval`
Sammelt mehrere `SysbenchData`-Objekte pro Maschine und kann daraus Statistiken und Plots erzeugen.

## Sichtbares Parsing-Verhalten
Die Funktion `load_sysbench_output(file_path)` liest eine Datei zeilenweise und extrahiert Werte aus Zeilen, die mit folgenden Präfixen beginnen:

- `events per second`
- `min`
- `avg`
- `max`
- `95th`
- `sum`
- `events (avg/stddev)`

Direkt daraus folgt:

- Das Skript erwartet ein textuelles Sysbench-Format mit genau diesen Schlüsselmustern.
- Das Dateiformat muss kein strukturiertes YAML sein, selbst wenn die Dateien im Repo-Kontext die Endung `.yaml` tragen.

## Sichtbare Statistik- und Plotlogik
`MachineEval` bietet unter anderem:

- `std_stddevs()` für die Standardabweichung der per-Run-Standardabweichungen
- `calc_max_avg_events()` für das Maximum der mittleren Event-Raten
- `plot_stddev()` für eine einfache Verlaufsgrafik
- `plot_events_per_sec()` für Fehlerbalkenplots

`Benchmark.plot_events_per_sec()` kombiniert mehrere Maschinen in einer gemeinsamen Grafik mit:

- Farben aus `tab20`
- Fehlerbalken aus den per-Run-Standardabweichungen
- Legende mit Maschinenname und Meta-Standardabweichung

## Voreinstellungen im `main()`-Block
Im Hauptteil des Skripts sind feste Defaultwerte kodiert:

- `machine_name = "kine"`
- `num_machines = 20`
- `max_runs = 41`

Gesucht werden also Dateien nach dem Muster:

- `kine00-01.yaml`
- `kine00-02.yaml`
- ...
- `kine20-40.yaml`

## Sichtbare Bibliotheksabhängigkeiten
Das Skript nutzt:

- `statistics`
- `matplotlib`
- `numpy`
- `pathlib`

Damit ist klar, dass die Auswertung nicht nur Standardbibliothek verwendet.

## Direkte Ableitungen
Sicher ableitbar sind:

- Das Skript ist für nachgelagerte Analyse gedacht, nicht für die eigentliche Job-Ausführung.
- Es ist auf Performance-Metriken ausgerichtet, nicht auf Energie-Daten.
- Es setzt ein konkretes Dateinamenmuster und eine konkrete Maschinenbenennung voraus.
- Es visualisiert Streuung explizit, nicht nur Mittelwerte.

## Nicht sicher belegbar allein aus dem Skript
Nicht sicher ableitbar ist:

- warum der Präfix `kine` verwendet wird,
- ob die Voreinstellungen zu einer konkreten Cluster-Serie gehören,
- ob die erzeugten Plots die finale oder nur eine explorative Auswertung darstellen.

## Kurzfazit
`handleSysbench.py` ist ein lokales Analysewerkzeug für Sysbench-Textoutputs. Es extrahiert Durchsatz- und Latenzdaten, gruppiert sie pro Maschine und erzeugt Visualisierungen mit Fehlerbalken.