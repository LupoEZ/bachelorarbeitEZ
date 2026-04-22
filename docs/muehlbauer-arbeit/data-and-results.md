# Daten & Resultate

## Überblick
Die wichtigsten, direkt nutzbaren Daten liegen unter:
- `dashboard/resources/<software_system>/`

Zusätzlich existiert:
- `data/workload_sources.csv` (Provenance/Quellenangaben der Workloads)
- `experiment_setup/` (Build-/Messsetup zur Erzeugung von Performance- und Coverage-Messungen)

## Inputs (für das Dashboard)
Das Dashboard nutzt ausschließlich die Dateien in `dashboard/resources/`.

### 1) `dashboard/resources/<system>/measurements.csv`
Observed Beispiele:
- **lrzip**: Header enthält u.a. `time`, `kernel-time`, `user-time`, Speicher-/Mem-Metriken, `config_id`, `partition`, `workload`
- **jump3r**: Header enthält `time`, `workload`, `config_id`
- **h2**: Header enthält `throughput`, `workload`, `config_id`

Semantik (aus `dashboard/lib/load.py`):
- Workloads werden aus `measurements.csv` gelesen (`workload`-Spalte).
- Performance wird pro workload gefiltert und über `config_id` ausgerichtet.

### 2) `dashboard/resources/<system>/sample.csv`
Enthält Konfigurationen/Optionen pro `config_id`.

Observed Beispiele:
- **lrzip**: binäre Optionen + numerische Optionen (z.B. `nice`, `multithreading`) und `config_id`
- **jump3r**: gemischte Feature-/Parameter-Flags (z.B. Stereo-Modi, ReplayGain, Resampling, `CBR_*`, `ABR_*`, …) + `config_id`
- **h2**: binäre DB-Optionen (z.B. `MVSTORE`, `COMPRESS`, …) + `config_id`

Semantik (aus `dashboard/lib/load.py`):
- „Options/Features“ werden als alle Spalten außer `config_id` und KPI interpretiert.

### 3) Code-„Coverage“-Derived CSVs (`dashboard/resources/<system>/code/…`)
Das Artefakt enthält bereits abgeleitete Code-Sets (nicht die Raw Coverage).

Struktur (Observed in `lrzip`, analog in anderen Systemen):
- `code/option_code/<option>.csv`:
  - Enthält die Code-Elemente, die einer Option zugeordnet sind (option-spezifisch).
- `code/workload_specific/<option>/<workload>.csv`:
  - Enthält die workload-spezifischen Code-Elemente für die Option (workload & option-spezifisch).

Verwendung (aus `dashboard/lib/load.py` + `dashboard/lib/analyses.py`):
- RQ3 lädt pro workload ein Set von Code-Elementen und vergleicht diese zwischen Workloads via **Jaccard Similarity**.

## Workloads / Provenance
`data/workload_sources.csv` listet für viele Workloads die Quellen/URLs oder Beschreibungen.

Observed Beispiele:
- `jump3r`: verschiedene Audioquellen (z.B. SoundHelix, Beethoven-Aufnahme, „Harvard Sentences“)
- `xz/lrzip/kanzi`: Canterbury/Silesia Corpora, enwik8, zufällige Daten (`uiq2-*`), etc.

Wichtig (aus Artefakt-README):
- Nicht alle Workload-Dateien sind im Paket enthalten (Lizenz-/Redistributionsgründe).

## Outputs / Resultate (Dashboard)
Das Dashboard erzeugt Visualisierungen „on demand“ im UI. Es ist keine eindeutige persistente Ergebnisablage im Artefakt dokumentiert (abseits von optionalen Cache-Dateien).

Observed im Code:
- In `dashboard/lib/analyses.py` wird ein Ordner `cache/<system>/` angelegt (z.B. für Modellplot-Caching). Das ist eine lokale Laufzeit-Artefaktablage, nicht Teil der statischen Daten.

## Bezug zu `experiment_setup/` (Erzeugung der Messdaten)
`experiment_setup/` beschreibt, wie Performance- und Coverage-Messungen ursprünglich erhoben wurden (Cluster/Slurm, projekt-spezifische Build-Skripte, Workload-Verzeichnisse).

Observed Beispiele:
- `experiment_setup/lrzip/build_binaries.sh`: baut zwei Binaries (exec vs. cov) mit Clang/LLVM und (für cov) Instrumentation.
- `experiment_setup/lrzip/generate_experiment.py`: generiert Task-Listen pro workload + submit-Skripte (Slurm-ähnlicher Kontext).
- `experiment_setup/jump3r/generate_tasks.py`: generiert Performance- und Coverage-Commands; nutzt `jacocoagent.jar` für Java-Coverage.

## Open Questions
- Welche Spalten in `code/*/*.csv` repräsentieren exakt „Code-Elemente“ (Datei:Zeile, Branch-ID, …)? Für die Jaccard-Analyse werden sie als Strings/Records behandelt.
- Ist die `partition`-Spalte in `lrzip/measurements.csv` eine reine Cluster-Partitionierung/Run-Gruppe oder steckt weitere Semantik dahinter?


