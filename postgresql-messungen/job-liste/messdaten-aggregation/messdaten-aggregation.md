---
title: "Messdaten-Aggregation: OLTPBench + Energie → eine Tabelle"
scope: "BachelorarbeitEZ / postgresql-messungen"
status: "draft"
created: 2026-05-27
---

# Messdaten-Aggregation: OLTPBench + Energie → eine Tabelle

## Ziel / Motivation
Für die spätere Machine-Learning-Pipeline (und generell für saubere Auswertungen) sollen die Messdaten **nicht** als viele einzelne Run-Ordner importiert werden müssen.

Stattdessen definieren wir einen stabilen **Output-Kontrakt**:

- **Eine Zeile pro Run** (wide format)
- Alle zentralen **Run-Infos**, **Benchmark-KPIs** und **Energie-KPIs** in einer einzigen CSV
- Optional: eine Meta-Datei (JSON) mit Schema/Version/Provenance

Damit gilt:
- Der “Result-Reader” (Aggregator) ist genau **ein** Einstiegspunkt.
- Die ML-Pipeline lädt genau **eine** Datei (CSV) und ist unabhängig vom Ordnerlayout der Rohdaten.


## Kontext / Ausgangslage
Im Setup der PostgreSQL-Messungen werden pro Slurm-Array-Task Ergebnisse in einem festen Layout abgelegt.
Ein Beispiel-Job ist z.B. `results_1866521` mit Run-Unterordnern wie `3__ycsb_sf1200_t50_time60_rate10000/`.

Für jeden Run existieren bereits:
- **OLTPBench-Ausgaben** (Performance / Latenzen / Diagnostik)
- **Energy-Messungen** (Zeitreihe der Leistung)
- **Wrapper-Metadaten** (inkl. Java-Start/End-Timestamps)

Diese Inputs reichen aus, um eine aggregierte Tabelle zu bauen.


## Was sind die Input-Daten pro Run?

### Ordnerlayout pro Run
Unterhalb eines `results_<JOBID>/` Ordners gilt pro Run:

- `<run_id>/logs/`
- `<run_id>/results/`
  - `results/` (OLTPBench-Artefakte)
  - `energy/<session_id>/` (Energy-Artefakte)
- `<run_id>/util-generated/` (z.B. generierte PostgreSQL-Konfiguration)

Die folgenden Dateien werden für die Aggregation genutzt.


### OLTPBench-Artefakte (Performance)
Im Run liegen unter `.../results/results/` typischerweise:

- `<run_id>.summary` (JSON)
  - Enthält die **zentralen Benchmark-KPIs** (Throughput + Latency Distribution) sowie Kontextinfos.
  - Beispielinhalt (YCSB):
    - `Throughput (requests/second)`
    - `Latency Distribution`: min, p25, median, avg, p75, p90, p95, p99, max (ms)
    - `Benchmark Type`, `DBMS Type`, `DBMS Version`, `isolation`, `scalefactor`, `terminals`

- `<run_id>.res` (CSV-like, Zeile pro Operation/Transaction)
  - Rohdaten pro Transaction-Type inkl. Startzeit, Latenz, Worker-ID.
  - Nützlich, falls später per-Transaction-Auswertung benötigt wird.

- `<run_id>.expconfig` (XML)
  - Die effektive Workload-Konfiguration (z.B. `time`, `rate`, `weights`, TransactionTypes).
  - Für die Aggregation nur optional nötig, da die wichtigsten Parameter meist schon in `.summary` stehen.

- `<run_id>.metrics` (JSON)
  - Zusätzliche Postgres-Statistiken (`pg_stat_*`).
  - Für ML vermutlich optional; kann für Debugging/Erklärungen helfen.

**Minimaler Ansatz:** Für eine erste, robuste Aggregation reicht für die Performance i.d.R. die `.summary`.


### Energy-Artefakte (Leistung als Zeitreihe)
Im Run liegen unter `.../results/energy/<session_id>/`:

- `energy_measurements.csv`
  - Zeitreihe mit mindestens:
    - `t`: Epoch timestamp (Sekunden, float)
    - `val`: gemessene Leistung `active_power_calculated` in **Watt**
  - Messung erfolgt ungefähr im Sekundentakt, aber die Timestamps werden zur robusten Integration verwendet.

- `parameter.txt`
  - Enthält Meta-JSON (im Text), u.a.:
    - `java_start_epoch`, `java_end_epoch`
    - `wrapper_start_epoch`, `wrapper_end_epoch`
    - Return Code (`java_rc`), Hostname, etc.

**Wichtig:** Die Energy-Session pro Run ist in den „sauberen“ Ergebnissen genau **eine**.
Falls mehrere Session-Unterordner existieren, sind das typischerweise Altlasten und sollten als Warnung behandelt werden.


## Welche Metriken aggregieren wir? (Kontrakt für die CSV)

### Grundidee
Eine Zeile repräsentiert genau einen Run.

- Identifikatoren und Kontext (IDs, Benchmark-Parameter, Versionen)
- Performance-KPIs (Throughput + Latenzperzentile)
- Energie-KPIs (Energie im Benchmark-Fenster + durchschnittliche Leistung)


### Vorschlag: Spalten-Schema (Minimal, aber ML-tauglich)

**Run-Identifikation**
- `run_id` (z.B. `3__ycsb_sf1200_t50_time60_rate10000`)
- `config_id` (links vom `__`)
- `workload_id` (rechts vom `__`)
- `benchmark` (z.B. `ycsb`, aus `.summary["Benchmark Type"]` oder aus `workload_id`)

**Benchmark-/System-Kontext (aus `.summary`)**
- `dbms_type`
- `dbms_version`
- `isolation`
- `scalefactor`
- `terminals`

**Performance-KPIs (aus `.summary`)**
- `throughput_req_s`
- `lat_min_ms`
- `lat_p25_ms`
- `lat_p50_ms`
- `lat_avg_ms`
- `lat_p75_ms`
- `lat_p90_ms`
- `lat_p95_ms`
- `lat_p99_ms`
- `lat_max_ms`

**Energie-KPIs (aus Energy-Session + parameter.txt, siehe unten)**
- `energy_window_start_epoch` (=`java_start_epoch`)
- `energy_window_end_epoch` (=`java_end_epoch`)
- `energy_n_samples_in_window`
- `energy_total_joule`
- `power_avg_watt`

**Optional (für Provenance/Debugging, nicht zwingend für ML)**
- `hostname` (aus `parameter.txt` meta_json)
- `java_rc`
- `wrapper_start_epoch`, `wrapper_end_epoch`


### Beispiel: Wie eine Zeile ungefähr aussieht
(vereinfacht, als Illustration)

- `run_id=3__ycsb_sf1200_t50_time60_rate10000`
- `config_id=3`
- `workload_id=ycsb_sf1200_t50_time60_rate10000`
- `benchmark=ycsb`
- `throughput_req_s=10000.37`
- `lat_p50_ms=0.419`
- `lat_p95_ms=1.055`
- `lat_p99_ms=52.694`
- `energy_total_joule=...`
- `power_avg_watt=...`


## Wie wird Energie aus den Energy-Samples berechnet?

### Annahmen
- `val` ist Leistung in Watt (`active_power_calculated`).
- Watt ist Joule pro Sekunde: $1\,\text{W} = 1\,\text{J}/\text{s}$.
- `energy_measurements.csv` enthält die Zeitreihe $(t_i, P_i)$ mit Epoch-Zeiten `t_i` (Sekunden, float) und Leistung `P_i` (W).


### Zeitfenster (Zuschnitt)
Der “Benchmark” ist definiert als der **gesamte Java-Prozess** von OLTPBench (create + load + execute).

Das Zeitfenster wird aus `parameter.txt` gelesen:
- `java_start_epoch`
- `java_end_epoch`

Es werden **nur** die Samples verwendet, deren Timestamp im Intervall liegt:
- $t \in [\text{java_start_epoch}, \text{java_end_epoch}]$

Wichtig: Da es leichte Abweichungen/Offsets geben kann, wird **nicht** pauschal “10s am Anfang/Ende abgeschnitten”, sondern über Timestamps gefiltert.


### Numerische Integration (Trapezregel)
Energie ist das Integral über Leistung:

$$E = \int_{t_0}^{t_1} P(t)\,dt$$

Diskret (robust gegen nicht exakt 1s Abstände) per Trapezregel:

$$E \approx \sum_{i=0}^{n-2} \frac{P_i + P_{i+1}}{2} \cdot (t_{i+1}-t_i)$$

Das Ergebnis ist in Joule (wenn `P` in Watt und `t` in Sekunden ist).

Zusätzlich kann die durchschnittliche Leistung berechnet werden als:

$$\overline{P} = \frac{E}{t_1 - t_0}$$


## Anforderungen: Was muss `aggregate_benchmark_data.py` können?

### Inputs
- Ein Pfad zu einem `results_<JOBID>/` Ordner.
- Dort: viele Run-Unterordner `<run_id>/`.

### Output
- Eine CSV-Datei (z.B. `aggregated_measurements.csv`) mit **einer Zeile pro Run**.
- Optional eine Meta-JSON (z.B. `aggregated_measurements.meta.json`) mit:
  - Erstellzeitpunkt
  - Skript-Version
  - Input-Root
  - Anzahl Runs
  - Schema/Spaltenliste

### Parsing-/Robustheitsanforderungen
- Run-Discovery: alle direkten Unterordner erkennen, die wie `<config_id>__<workload_id>` aussehen.
- Performance:
  - `.summary` lesen und die oben definierten Keys extrahieren.
  - Fehlende Keys -> klare Fehlermeldung oder NaN + Warnung (je nachdem, was als Policy definiert wird).
- Energy:
  - Genau eine Session unter `results/energy/` erwarten.
  - `parameter.txt` parsen (meta_json) und `java_start_epoch/java_end_epoch` extrahieren.
  - `energy_measurements.csv` laden, auf Zeitfenster filtern, Energie (J) integrieren.
- Fehlermodi:
  - Run ohne Energy oder ohne summary -> entweder skip + report, oder hard-fail (Policy).
  - Mehrere Energy-Sessions -> Warnung, optional “neueste nehmen” (aber default: Warnung + deterministisches Verhalten).

### CLI/Benutzung
- Skript sollte per CLI ausführbar sein, z.B.:
  - `python3 aggregate_benchmark_data.py --results-root <path> --out <path/to/csv>`
- Optional Flags:
  - `--include-metadata` (zusätzliche Spalten)
  - `--strict` (hard-fail bei fehlenden Artefakten)


## Ablageort (dieser Ordner)
Diese Dokumentation ist die “Single Source of Truth” für den Aggregations-Kontrakt.

- Implementierung soll ebenfalls hier liegen:
  - `BachelorarbeitEZ/postgresql-messungen/job-liste/messdaten-aggregation/aggregate_benchmark_data.py`

- Die zu aggregierenden Ergebnisse sollen (für lokale Tests / reproduzierbare Beispiele) hier liegen:
  - `BachelorarbeitEZ/postgresql-messungen/job-liste/messdaten-aggregation/results/`


## Implementierungskonzept (high-level)

### Algorithmus (ein Run)
Für jeden Run-Unterordner `<run_id>/`:

1. Parse `run_id` in:
   - `config_id` = Teil vor `__`
   - `workload_id` = Teil nach `__`

2. OLTPBench `.summary` laden:
   - JSON parsen
   - Throughput und Latency Distribution extrahieren

3. Energy-Session finden:
   - `results/energy/` hat genau einen Unterordner `<session_id>/`

4. `parameter.txt` lesen:
   - `meta_json` extrahieren
   - `java_start_epoch`, `java_end_epoch` extrahieren

5. `energy_measurements.csv` lesen:
   - parse `t` und `val`
   - filter `t` im Java-Zeitfenster
   - integriere Energie per Trapezregel

6. Schreibe eine Row (dict) mit allen Spalten.


### Algorithmus (gesamt)
- Runs sammeln
- pro Run Row erzeugen
- Rows in DataFrame oder CSV-Writer schreiben
- Output CSV + optional Meta-JSON schreiben


### Minimaler “Done”-Check
- Script läuft auf einem Beispielordner (z.B. `results_1866521`) und erzeugt eine CSV.
- Anzahl CSV-Zeilen = Anzahl Runs (abzüglich bewusst geskippten Runs)
- Energie-Spalten sind gesetzt und plausibel (nicht 0/NaN bei erfolgreichen Runs)


## Offene Punkte / Entscheidungen (vor Implementierung finalisieren)
- Policy bei Fehlern: `--strict` default ja/nein?
- Verhalten bei mehreren Energy-Sessions: warn+skip? warn+latest?
- Welche optionalen Metadaten sind später wirklich hilfreich (z.B. `hostname`, `java_rc`)?
