# BachelorarbeitEZ

Code und Messartefakte zur Bachelorarbeit (PostgreSQL- und xz-Messungen, ML-/CP-Pipeline, Auswertung).

## Inhalt

- `postgresql-messungen/` — Feature-Modell, Config-CSVs, OLTPBench-Orchestrator/Runner, Aggregation und Retry-Merging für die PostgreSQL-Messungen
- `xz-messungen/` — Corpora, Sampling/Config-CSVs, Orchestrator/Runner, Aggregation und Retry-Merging für die xz-Messungen
- `pipeline/` — Datenimport, ML-/CP-Pipeline, Metriken und RQ-Auswertung (Notebooks + Results)
- `energy-metering-master/` — angepasste Kopie des Uni-Energy-Metering-Pakets (`swsEnergyMetering`), wie in den Cluster-Messungen genutzt
- `energy-benchmark-edison-master/` — angepasste Kopie der Uni-Energy-Benchmark-/Wrapper-Skripte (u. a. `exec_bash.py`)

## Originalquellen (Energy-Tooling)

Die beiden Energy-Ordner sind lokal angepasste Versionen der Uni-Skripte (Fixes für den Cluster-Einsatz). Originale:

- `energy-metering`: https://git.informatik.uni-leipzig.de/SWS/energy-metering
- `energy-benchmark-edison`: https://git.informatik.uni-leipzig.de/mweber/energy-benchmark-edison